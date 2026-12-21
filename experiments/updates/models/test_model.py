"""Offline counterfactual checks. No historical observations are required."""

import numpy as np
import torch
import train as f
import reissue as ref


def test():
    f.verify()
    rng = np.random.default_rng(748)
    a = rng.normal(size=(47, 5, 72))
    a[rng.random(a.shape) < 0.45] = np.nan
    mu = np.arange(5)
    sd = mu + 1
    sample = []
    torch.set_num_threads(1)
    for name, v in zip((*f.VIEWS, "gap"), "ODWBG"):
        obs = f.features(a, mu, sd, name)
        ok = np.zeros_like(a, dtype=bool)
        ok[:, :, 24:48] = True
        if v in "DB":
            ok[:, 0, 48:] = True
        if v in "WB":
            ok[:, 1:, 48:] = True
        if v == "G":
            ok[:, 1:, 48:66] = True
        poison = np.where(ok, a, 123456.0)
        np.testing.assert_array_equal(obs, f.features(poison, mu, sd, name))
        left = torch.from_numpy(obs)
        right = ref.encode((a[:, :, 24:].transpose(0, 2, 1) - mu) / sd, v)
        torch.testing.assert_close(left[:, :, :15], right, rtol=0, atol=0)
        sample.append(left)
    x = torch.cat(sample)
    with torch.no_grad():
        trained = {}
        for method in f.METHODS:
            torch.manual_seed(41)
            net = f.network(method).eval()
            trained[method] = net
            pred = net(x)
            torch.testing.assert_close(
                pred,
                ref.forward(method, net.state_dict(), x[:, :, :15]),
                atol=3e-6,
                rtol=3e-6,
            )
            torch.testing.assert_close(
                pred, torch.cat([net(w) for w in x.split(17)]), atol=3e-6, rtol=3e-6
            )
        dec = trained["grud"]
        carry = trained["carry"]
        for k, z in dec.state_dict().items():
            torch.testing.assert_close(z, carry.state_dict()[k])
        if (dec(x) - carry(x)).abs().max() <= 1e-6:
            raise ValueError("inactive decay")
        for p in (dec.wx, dec.bx, dec.wh.weight, dec.wh.bias):
            p.zero_()
        torch.testing.assert_close(dec(x), carry(x), atol=0, rtol=0)
    print(
        "PASS: hidden or erased inputs, batching, independent forwards, paired initialization, functional decay and exact no-decay control."
    )


if __name__ == "__main__":
    test()
