"""Fit the registered state controls without reading test labels. See CONTROLS.md."""
from pathlib import Path
import argparse
import ctypes
import json
import os
import time
import platform
import numpy as np
from storm import YEARS, VIEWS, SEEDS, ROOT, sha, fold, encode, rate, require, negative_tests, array_id

WIDTH = 32


def neural(device, bus):
    import torch
    from torch import nn
    from torch.nn import functional as F

    if bus:
        buf = ctypes.create_string_buffer(32)
        require(device == 'cuda' and torch.cuda.device_count() == 1
                and ctypes.CDLL('libamdhip64.so').hipDeviceGetPCIBusId(buf, 32, 0) == 0
                and buf.value.decode().lower() == bus.lower(), 'physical GPU')
        print('checked', bus, torch.cuda.mem_get_info(), flush=True)
    torch.set_num_threads(1)

    class Block(nn.Module):
        def __init__(self, dilation):
            super().__init__()
            self.lag = dilation
            self.norm = nn.LayerNorm(WIDTH)
            self.map = nn.Linear(3*WIDTH, WIDTH)

        def forward(self, x):
            z = self.norm(x)
            earlier = [F.pad(z[:, :-k], (0, 0, k, 0)) for k in (2*self.lag, self.lag)]
            return x + F.gelu(self.map(torch.cat(earlier + [z], -1)))

    class TCN(nn.Module):
        def __init__(self):
            super().__init__()
            self.embed = nn.Linear(15, WIDTH)
            self.blocks = nn.Sequential(*(Block(k) for k in (1, 2, 4, 8, 16, 32)))
            self.norm = nn.LayerNorm(WIDTH)
            self.head = nn.Linear(WIDTH+4, 5)

        def forward(self, seq, state):
            val = self.blocks(self.embed(F.pad(seq, (0, 0, 24, 0))))[:, -1]
            return self.head(torch.cat((self.norm(val), state), 1))

    def fit(train, y, test, seed):
        rng = np.random.default_rng(seed)
        torch.manual_seed(seed)
        net = TCN().to(device)
        batch = 1024
        x, s = [torch.as_tensor(v, device=device) for v in train]
        labels = torch.as_tensor(y, device=device, dtype=torch.float32)
        tx, ts = [torch.as_tensor(v, device=device) for v in test]
        optimizer = torch.optim.AdamW(net.parameters(), lr=.001, weight_decay=.01, foreach=True)
        sched = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, 11, eta_min=.00005)
        stats, orders = [], []
        for epoch in range(12):
            net.train()
            order = rng.permutation(len(labels))
            orders.append(array_id(order))
            total = labels.new_zeros(())
            for idx in torch.as_tensor(order, device=device).split(batch):
                optimizer.zero_grad(set_to_none=True)
                output = net(x[idx], s[idx])
                truth = labels[idx]
                loss = F.mse_loss(output[:, :2], truth[:, :2])
                loss = loss + F.binary_cross_entropy_with_logits(output[:, 2:], truth[:, 2:])
                loss.backward()
                nn.utils.clip_grad_norm_(net.parameters(), 1., error_if_nonfinite=True)
                optimizer.step()
                total += loss.detach()*len(idx)
            stats.append(float(total/len(labels)))
            require(np.isfinite(stats[-1]), 'loss')
            if epoch < 11:
                sched.step()
        net.eval()
        with torch.no_grad():
            preds = torch.cat([net(a, b)[:, 2:].sigmoid()
                               for a, b in zip(tx.split(batch), ts.split(batch))])
            arr = preds.cpu().numpy().astype('f8')
            state = {k: v.detach().cpu().numpy() for k, v in net.state_dict().items()}
        return arr, state, dict(torch=str(torch.__version__), hip=torch.version.hip,
                                parameters=sum(z.numel() for z in net.parameters()),
                                device=device, bus=bus, losses=stats, orders=orders,
                                steps=12*((len(y)+batch-1)//batch))
    return fit


def tabular(train, y, test, seed):
    import sklearn
    from sklearn.ensemble import HistGradientBoostingClassifier
    def flat(pair):
        x, state = pair
        return np.column_stack((x.reshape(len(x), -1), state))
    x, tx = flat(train), flat(test)
    outputs = []
    for yy in y[:, 2:].T:
        est = HistGradientBoostingClassifier(max_iter=100, learning_rate=.08, max_leaf_nodes=15,
                 l2_regularization=1., early_stopping=False, random_state=seed)
        est.fit(x, yy)
        outputs.append(est.predict_proba(tx)[:, 1])
    return np.column_stack(outputs), {}, dict(sklearn=sklearn.__version__, steps=300)


def write(path, values):
    with path.open('xb') as stream:
        np.savez(stream, **values)


def main(args):
    negative_tests()
    fit = neural(args.device, args.hip_bus) if args.model == 'tcn' else tabular
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    identity = {k: sha(ROOT/k) for k in ('fit.py', 'storm.py', 'DESIGN.md', 'CONTROLS.md',
                                        'years.json', 'clocks.json')}
    for year in args.years:
        raw, y, test = fold(args.cache, year)
        mu, sd = np.nanmean(raw, (0, 1)), np.nanstd(raw, (0, 1))
        loc, scale = y[:, :2].mean(0), y[:, :2].std(0)
        require((scale > 0).all() and (sd > 0).all(), 'scales')
        y[:, :2] = (y[:, :2]-loc)/scale
        if args.model == 'tree':
            empirical = rate(raw, y[:, 2:], test)
            path = out / f'{year}_P.npz'
            if not path.exists():
                write(path, dict(p=empirical))
            require(np.array_equal(np.load(path)['p'], empirical), 'state reference')
        for v in VIEWS:
            x = encode(raw, v, mu, sd)
            tx = encode(test, v, mu, sd)
            for seed in (SEEDS if args.model == 'tcn' else (11,)):
                key = out/f'{year}_{args.model}_{v}_{seed}'
                record = key.with_suffix('.json')
                if record.exists():
                    receipt = json.loads(record.read_bytes())
                    require(receipt['code'] == identity and
                            receipt['bundle'] == sha(key.with_suffix('.npz')), 'resume')
                    continue
                start = time.perf_counter()
                pred, state, stats = fit(x, y, tx, seed)
                require(np.isfinite(pred).all() and np.all((0 <= pred) & (pred <= 1))
                        and pred.shape == (len(test), 3), 'predictions')
                file = key.with_suffix('.npz')
                write(file, dict(p=pred, **state))
                stats.update(year=year, model=args.model, seed=seed, view=v, code=identity,
                             train=len(raw), test=len(test), python=platform.python_version(),
                             numpy=np.__version__, predictions=array_id(pred), bundle=sha(file),
                             mu=mu.tolist(), sd=sd.tolist(), elapsed=time.perf_counter()-start)
                record.open('x').write(json.dumps(stats, sort_keys=True, allow_nan=False)+'\n')
                print(key.name, len(y), pred.shape, stats['steps'], round(stats['elapsed'], 2),
                      stats['predictions'], flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('cache', type=Path)
    ap.add_argument('out', type=Path)
    ap.add_argument('model', choices=['tree', 'tcn'])
    ap.add_argument('years', type=int, choices=YEARS, nargs='+')
    ap.add_argument('--device', default='cpu', choices=['cpu', 'cuda'])
    ap.add_argument('--hip-bus')
    main(ap.parse_args())
