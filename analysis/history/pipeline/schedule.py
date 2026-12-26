"""Export the original D7 training and validation records without any test labels."""
from pathlib import Path as P
import sys, os, json, hashlib, numpy as np
R = P(os.environ['REP'])
sys.path[:0] = [str(R), str(R / 'experiments/controls')]
from controlled import Controlled
s = Controlled('KP').split
g = [s.train, s.val, s.test]
assert s.test.y is None and [len(a) for a in g] == [5816, 5312, 9664]
x = np.concatenate([a.x for a in g])
target, issue = [np.concatenate([getattr(a, k) for a in g]) for k in ('target', 'issue')]
assert np.all((target.astype('U13').astype('datetime64[h]') - issue.astype('U13').astype('datetime64[h]')).astype(int) == x[:, 2])
code = np.repeat(np.arange(3), [len(a) for a in g])
# This auxiliary study checks annual reissues, not the Frozen primary fit.
from spacewx.paired.models import pack
historical = {(date, target): risk for date, target, lead, risk, options in pack("header")["cases"]}
for j in np.flatnonzero(code == 2):
    x[j, 0] = historical[issue[j], target[j]]
np.savez_compressed('clock.npz', issue=issue, target=target, code=code, n=x[:, 0], b=x[:, 1], h=x[:, 2], train=s.train.y, valid=s.val.y)


def verify_clock(file):
    """Check the calendar and training inputs independently of ZIP compression."""
    with np.load(file) as z:
        data = b''.join((z[key].tobytes() for key in sorted(z.files)))
    if hashlib.sha256(data).hexdigest() != 'a4e40526c62002a33d25e884dc62758bc8b5ede8907c9b01150cf0f79602ae93':
        raise ValueError('Mismatched D7 calendar, inputs or split. Check the SpaceWx-Bench edition.')
verify_clock('clock.npz')
