"""Causal D2 views for fitting and forecasting. No access to test truth."""
from pathlib import Path
import hashlib
import json
import io
import calendar
import numpy as np

ROOT = Path(__file__).resolve().parent
YEARS = (1993, 1994, 1995, 1996, 2022, 2023, 2024, 2025)
VIEWS = ('W', 'S', 'B', 'H')
SEEDS = (11, 37, 71)
PIN = '249172671cb598b6c96defc61a403c46bcfe85e421dd37ff040aafd522a5bf63'
CLOCK = '872350cca5abb0d005d0ac7a9326dda10512ba5a89a6fdd620d97e6a1bc1ccb2'


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def array_id(a):
    x = np.array(a, order='C', dtype='<f8', copy=True)
    x[np.isnan(x)] = np.nan
    return hashlib.sha256(x.tobytes()).hexdigest()


def hours(y):
    return (365+int(calendar.isleap(y)))*24


def locked(k, digest):
    path = ROOT / k
    require(sha(path) == digest, k)
    return json.loads(path.read_bytes())


def bins(folder, year, stop, training):
    path = folder / f'omni2_{year}.dat'
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == locked('years.json', PIN)[str(year)]
            and len(data) == hours(year)*328 and 0 < stop <= hours(year), 'source bytes')
    cols = [0, 1, 2, 40, 24, 23, 16, 8]
    if training:
        cols.append(38)
    raw = np.loadtxt(io.BytesIO(data[:328*stop]), usecols=cols)
    require(np.all(raw[:, 0] == year) and np.all(raw[:, 1] == np.arange(stop)//24+1)
            and np.all(raw[:, 2] == np.arange(stop)%24), 'hour grid')
    x = raw[:, 3:].copy()
    view = x[:, :5]
    view[view == [99999, 9999, 999.9, 999.9, 999.9]] = np.nan
    require(np.isfinite(x[:, 0]).all(), 'Dst inputs')
    if training:
        x[:, 5] = np.rint(x[:, 5]*0.3)/3
        require(np.all((0 <= x[:, 5]) & (x[:, 5] <= 9)), 'Kp')
    return x


def labels(raw, idx):
    active = (raw[:, 0] <= -50).astype(int)
    prefix = np.r_[0, np.cumsum(active)]
    start = np.zeros(len(raw), int)
    start[24:] = active[24:] * (prefix[24:-1] == prefix[:-25])
    count = np.r_[0, np.cumsum(start)]
    require(idx.min() >= 48 and idx.max()+6 <= len(raw), 'label range')
    return np.column_stack((raw[idx, :][:, [0, 5]], count[idx]-count[idx-24],
                            prefix[idx] > prefix[idx-24], count[idx+6]-count[idx-18]))


def fold(folder, year):
    require(year in YEARS, 'year')
    clock = locked('clocks.json', CLOCK)[str(year)]
    # Slice the sealed input file before parsing. The 5 Dec embargo excludes 27 days.
    train = np.vstack([bins(folder, yy, hours(yy)-648*(yy == year-1), True)
                       for yy in range(year-12, year)])
    allfit = np.arange(hours(year-12)+72, len(train)-4, 3)
    fit = allfit[allfit+7 < len(train)]
    require(len(allfit) == clock['n_fit'] and len(fit)+1 == len(allfit)
            and fit[-1]+7 < len(train), 'fold')
    full = train[allfit[:, None]+np.arange(-97, -25), :5]
    require(array_id(full.transpose(0, 2, 1)) == clock['fit_inputs'], 'registered histories')
    x = full[:len(fit), 24:, :].copy()
    y = labels(train, fit)
    # Check the original labels separately using only dates before the embargo.
    ref = labels(train, allfit)[:, :4]
    require(array_id(ref) == clock['train_labels'] and np.array_equal(ref[:-1], y[:, :4]), 'training labels')
    # No targets from the test year are returned or used as labels.
    t = np.arange(72, hours(year), 3)
    end = t[-1]-25
    visible = np.vstack((bins(folder, year-1, hours(year-1), False)[-1:],
                         bins(folder, year, end, False)))
    signals = visible[t[:, None]+np.arange(-72, -24)]
    require(len(t) == clock['n_test'] and signals.shape == (len(t), 48, 5), 'test calendar')
    require(array_id(signals.transpose(0, 2, 1)) == clock['test_views']['h48_24B'], 'test access')
    require(np.all(y[:, 2] <= y[:, 3]) and np.isfinite(y).all(), 'events')
    return x, y, signals


def summary(x):
    d = x[:, :, 0]
    require(np.isfinite(d).all() and d.shape[1] == 48, 'Dst history length')
    below = d <= -50
    cross = np.zeros_like(below)
    cross[:, 1:] = below[:, 1:] & ~below[:, :-1]
    def age(bits):
        return np.where(bits, np.arange(47, -1, -1), 48).min(1)
    return np.column_stack((d[:, -1], below[:, -1], age(below), age(cross)))


def encode(raw, view, loc, sd):
    require(view in VIEWS and raw.shape[1:] == (48, 5), 'view')
    allow = np.ones((48, 5), bool)
    if view in ('W', 'S'):
        allow[24:, 0] = False
    values = np.where(allow, raw, np.nan)
    observed = np.isfinite(values)
    scaled = np.where(observed, (values-loc)/sd, 0.)
    seq = np.concatenate((scaled, observed, np.broadcast_to(allow, values.shape)), 2)
    state = np.zeros((len(raw), 4))
    if view in ('S', 'H'):
        state = (summary(raw)-[loc[0], 0, 0, 0])/[sd[0], 1, 48, 48]
    return seq.astype('f4'), state.astype('f4')


def bin_id(values):
    state = summary(values)
    band = np.searchsorted([-100., -75., -50., -40., -30., -20., -10., 0., 10.],
                           state[:, 0], side='left')
    age = np.searchsorted([0, 3, 6, 12, 23, 35, 47], state[:, 2], side='left')
    onset = np.searchsorted([5, 23, 47], state[:, 3], side='left')
    return (band*8+age)*4+onset


def rate(train, y, test):
    idx = bin_id(train)
    count = np.bincount(idx, minlength=320)
    obs = np.column_stack([np.bincount(idx, weights=t, minlength=320) for t in y.T])
    return ((obs+32*y.mean(0))/(count[:, None]+32))[bin_id(test)]


def negative_tests():
    x = np.zeros((2, 48, 5))
    x[:, 3, 2] = np.nan
    x[1, 29:32, 0] = [-51, -55, -52]
    x[1, 42:44, 0] = [-73, -63]
    a = summary(x)
    require(np.array_equal(a[:, 2:], [[48, 48], [4, 5]]), 'recency and censoring')
    x[1, 30, 0] = -88
    changed = x.copy()
    changed[1, 30, 0] = -57
    pack = lambda s, v: encode(s, v, np.zeros(5), np.ones(5))
    for v in VIEWS:
        same = all(np.array_equal(u, w) for u, w in zip(pack(x, v), pack(changed, v)))
        require(same == (v in ('W', 'S')), 'hidden waveform')
    changed[:, 47, 0] = -61
    for v in VIEWS:
        same = all(np.array_equal(u, w) for u, w in zip(pack(x, v), pack(changed, v)))
        require(same == (v == 'W'), 'last sample')
    x = np.zeros((109, 6))
    x[76, 0] = -50
    require(np.array_equal(labels(x, np.array([100]))[0, 2:], [1, 1, 0]), 'left boundary')
    x[76, 0], x[105, 0] = 0, -54
    require(np.array_equal(labels(x, np.array([100]))[0, 2:], [0, 0, 1]), 'shifted end')
    x[100, 0] = -53
    require(np.array_equal(labels(x, np.array([100]))[0, 2:], [0, 0, 1]), 'right boundary')


if __name__ == '__main__':
    negative_tests()
    print('Input and event controls passed')
