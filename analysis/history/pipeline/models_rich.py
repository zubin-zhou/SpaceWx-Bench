"""Separate training, validation selection, and prediction to unlabelled calls."""
from common_rich import *
import time, platform, math, warnings
import lightgbm as lgb, torch
from torch import nn
import torch.nn.functional as F
torch.set_num_threads(2)
torch.set_num_interop_threads(1)
torch.use_deterministic_algorithms(True)
assert __debug__
assert sha('hourly.npz') == P('hourly.sha256').read_text(encoding='utf8')
c = clockload()
d = dict(np.load('hourly.npz'))
eq(c.n, d['nA'], 0)
tr, va, te = [c.code == j for j in range(3)]
y = c.train
v = c.valid
base = P('run')
base.mkdir(exist_ok=True)
folds = {'A': ['A', 'AQ'], 'Q': ['Q', 'Q1']}


def norm(x):
    """Standardize using training rows only and append binary missingness channels."""
    x = x.astype(float)
    center = np.nanmean(x[tr], 0)
    scale = np.nanstd(x[tr], 0)
    scale[scale < 1e-08] = 1
    assert np.isfinite(center + scale).all()
    return np.concatenate([np.clip(np.nan_to_num((x - center) / scale), -8, 8), np.isnan(x)], -1).astype('f')


def make(lab):
    """Order the 24 hourly bins from oldest to newest. Use hourly products as interaction proxies."""
    q = lab != 'A'
    n = d['n' + ('Q' if lab == 'AQ' else lab)]
    hours = (c.issue.astype('U13').astype('datetime64[h]') - d['t0']).astype(int)
    ix = hours[:, None] - np.arange(25, 1, -1) - (lab == 'Q1')
    assert ix.min() >= 0 and (ix < hours[:, None] - 1).all()
    x = d['Q' if q else 'A'][ix]
    dst, speed, density, bz, bt = x.transpose(2, 0, 1)
    bs = np.maximum(-bz, 0)
    z = np.concatenate([x, bs[..., None], (bs * speed / 1000)[..., None], (density * (speed / 400) ** 2)[..., None]], axis=2)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', RuntimeWarning)
        feat = [z[:, -1], np.nanmean(z[:, -6:], axis=1), np.nanmean(z, axis=1), np.nanmin(z, axis=1), np.nanmax(z, axis=1), np.isnan(z).mean(1)]
    return (np.c_[n, c.b, c.h], np.column_stack(feat), z)


def build(case, arm):
    tab, stat, seq = DATA[case]
    cols = [0, 1, 2] if 'S' in arm else [1, 2]
    x = tab[:, cols]
    return np.c_[x, stat] if 'R' in arm else x


class Causal(nn.Module):

    def __init__(self, rate):
        super().__init__()
        self.rate = rate
        self.conv = nn.Conv1d(16, 16, 3, dilation=rate)

    def forward(self, x):
        return x + F.gelu(self.conv(F.pad(x, (2 * self.rate, 0))))


class Network(nn.Module):

    def __init__(self):
        super().__init__()
        self.proj = nn.Sequential(nn.Linear(6, 16), nn.GELU())
        self.encode = nn.Sequential(nn.Conv1d(16, 16, 1), nn.GELU(), *[Causal(r) for r in (1, 2, 4, 8)])
        self.readout = nn.Sequential(nn.Linear(48, 16), nn.GELU(), nn.Dropout(0.1), nn.Linear(16, 1))
        nn.init.constant_(self.readout[-1].bias, math.log(y.mean() / (1 - y.mean())))

    def forward(self, x, z):
        h = self.encode(z.transpose(1, 2))
        h = torch.cat([self.proj(x), h.mean(2), h[:, :, -1]], dim=1)
        return self.readout(h).flatten()


def fit_tcn(x, z, train, valid, epochs, seed):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    x = torch.from_numpy(x)
    z = torch.from_numpy(z)
    target = torch.tensor(y, dtype=torch.float32)
    net = Network()
    opt = torch.optim.AdamW(net.parameters(), lr=0.002, weight_decay=0.01)
    saved = []
    for epoch in range(1, max(epochs) + 1):
        net.train()
        order = rng.permutation(len(target))
        train_loss = 0.0
        for i in range(0, len(order), 256):
            j = order[i:i + 256]
            opt.zero_grad(set_to_none=True)
            b = F.binary_cross_entropy_with_logits(net(x[j], z[j]), target[j])
            b.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1, error_if_nonfinite=True)
            opt.step()
            train_loss += b.item() * len(j)
        if epoch in epochs:
            net.eval()
            with torch.no_grad():
                pred = torch.cat([net(xx, zz).sigmoid() for xx, zz in zip(x.split(768), z.split(768))]).numpy().astype(float)
            saved.append((pred, {k: p.detach().clone() for k, p in net.state_dict().items()}, train_loss / len(target)))
    return saved


def fallback(lab):
    """Fit one fallback per lead on the shared training calls, with no new fit under AQ or Q1."""
    sys.path.insert(0, str(rep / 'experiments/choice/src'))
    from train import logistic, log_odds
    n = d['n' + ('Q' if lab == 'AQ' else lab)]
    xx = log_odds(n)[:, None]
    src = 'A' if lab == 'AQ' else 'Q' if lab == 'Q1' else lab
    fit = log_odds(d['n' + src])[:, None]
    p = np.empty(len(n))
    for h in [24, 48]:
        pick = (c.h == h) & (c.target >= '2023-01-03') & tr
        assert pick.sum() == 2904
        use = c.h == h
        p[use] = logistic(fit[pick], y[pick[tr]], xx[use])[0]
    return p


def runner(source, family, arm):
    """Select one of three candidates by the two-lead validation loss, then seal forecasts."""
    tag = source + '_' + family + '_' + arm
    f = base / (tag + '.npz')
    if f.exists():
        assert f.with_suffix('.json').exists()
        return
    tick = time.time()
    switch = folds[source][1]
    X = build(source, arm)
    xx = build(switch, arm)
    mat = np.vstack([X, xx[te]])
    opts = []
    detail = []
    seed_set = []
    if family == 'Ridge':
        grid = [0.001, 0.1, 1.0]
        for a in grid:
            fn = ridge(Obj(x=X[tr], mask=np.isfinite(X[tr]), weight=np.full(tr.sum(), 1 / tr.sum()), y=y), a, True)
            opts.append(fn(Obj(x=mat)))
    elif family == 'LightGBM':
        grid = [20, 50, 100]
        args = dict(objective='binary', num_leaves=7, learning_rate=0.05, max_bin=63, min_data_in_leaf=64, lambda_l2=2.0, device_type='cpu', num_threads=2, verbosity=-1, seed=17, deterministic=True, force_col_wise=True)
        tree = lgb.train(args, lgb.Dataset(X[tr], label=y), num_boost_round=max(grid))
        for steps in grid:
            opts.append(tree.predict(mat, num_iteration=steps, num_threads=2))
    else:
        grid = [4, 8, 16]
        a, b, z = DATA[source]
        aa, bb, zz = DATA[switch]
        x = norm(np.concatenate([a[tr], a[va], a[te]]))
        altered = a.copy()
        altered[te] = aa[te]
        x = np.concatenate((x, norm(altered)[te]))
        if 'S' not in arm:
            x[:, [0, 3]] = 0
        alt = z.copy()
        alt[te] = zz[te]
        seq = np.concatenate((norm(z), norm(alt)[te]))
        if 'R' not in arm:
            seq[:] = 0
        seed_set = [fit_tcn(x, seq, tr, va, grid, s) for s in seeds]
        for j in range(len(grid)):
            opts.append(np.mean([s[j][0] for s in seed_set], axis=0))
            detail.append([s[j][2] for s in seed_set])
    assert np.all(np.isfinite(opts)) and np.min(opts) >= 0 and (np.max(opts) <= 1)
    val = [np.mean((z[:len(tr)][va] - v) ** 2) for z in opts]
    chosen = int(np.argmin(val))
    p = opts[chosen]
    if family == 'Ridge' and source == 'A' and (arm in ['B', 'S']):
        eq(min(val), 0.03436665475548223 if arm == 'B' else 0.034378642024701214)
    if family == 'LightGBM':
        tree.save_model(str(f.with_suffix('.txt')), num_iteration=grid[chosen])
    if family == 'TCN':
        torch.save([s[chosen][1] for s in seed_set], f.with_suffix('.pt'))
    info = dict(source=source, family=family, arm=arm, grid=grid, valid=val, choice=grid[chosen], seconds=round(time.time() - tick, 3), bce_by_epoch_and_seed=detail)
    writing(f.with_suffix('.json'), info)
    np.savez_compressed(f, valid=p[:len(tr)][va], test=p[:len(tr)][te], shift=p[len(tr):], seedtest=np.asarray([s[chosen][0][:len(tr)][te] for s in seed_set]))
    print(tag, info['choice'], min(val), info['seconds'], flush=True)
if __name__ == '__main__':
    import platform
    print('pid', os.getpid(), flush=True)
    assert np.all(c.code == np.sort(c.code))
    writing(base / 'env.json', dict(platform=platform.platform(), python=sys.version, torch=torch.__version__, numpy=np.__version__, lightgbm=lgb.__version__, device='CPU', threads=2, code=sha(P(__file__))))
    DATA = {lab: make(lab) for lab in ['A', 'Q', 'AQ', 'Q1']}
    fb = {lab: fallback(lab) for lab in DATA}
    assert all((np.isfinite(p).all() for p in fb.values()))
    np.savez_compressed(base / 'fallback.npz', **fb)
    for m in ('Ridge', 'LightGBM', 'TCN'):
        for product in ['A', 'Q']:
            for arm in ['B', 'S', 'R', 'SR']:
                runner(product, m, arm)
    for m in ('Ridge', 'LightGBM', 'TCN'):
        a = np.load(base / ('A_' + m + '_B.npz'))
        b = np.load(base / ('Q_' + m + '_B.npz'))
        for k in a.files:
            eq(a[k], b[k], 1e-12)
    print('sealed', flush=True)
