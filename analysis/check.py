"""Audit the numerical contrasts in Sections 5 and 7 with Python 3.
This verifies derived tables, without refitting or accessing observation files.
"""
import csv
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent / 'controls'
tables = {}
for entry in json.loads((root / 'index.json').read_text(encoding='utf8')):
    path = root / entry['table']
    assert hashlib.sha256(path.read_bytes()).hexdigest() == entry['sha256'], path
    with path.open(encoding='utf8', newline='') as handle:
        tables[path.stem] = list(csv.DictReader(handle))
    assert len(tables[path.stem]) == entry['n']


def get(key, **selection):
    rows = [row for row in tables[key]
            if all(row[k] == str(v) for k, v in selection.items())]
    assert len(rows) == 1, (key, selection)
    return rows[0]


def rounded(row, fields, digits):
    return tuple(round(float(row[k]), digits) for k in fields.split())


assert __debug__, 'Run with Python assertions enabled.'
if not __debug__:
    raise RuntimeError('Run without -O')
x = get('selection_d2_groups', sample='all')
assert rounded(x, 'n kept strong strong_kept', 0) == (5841, 4353, 65, 28)
assert rounded(x, 'all_gap retained_gap', 3) == (.610, .007)
assert round(float(x['all_gap']) - float(x['retained_gap']), 3) == .603
assert rounded(get('selection_d2_groups', sample='no_severe_bin'), 'shift', 3) == (.469,)
for condition, expected in [('all', (.603, .175, .943)),
                            ('native_complete', (.499, .120, .854)),
                            ('no_strong_episode', (.111, -.090, .321)),
                            ('other_no_strong', (-.035, -.172, .092))]:
    assert rounded(get('selection_d2_ci', scope=condition), 'shift lo hi', 3) == expected
assert rounded(get('selection_d2_groups', sample='native_complete'),
               'n strong all_gap', 3) == (5328, 54, .506)
print('Section 6.2  ridge minus LightGBM (nT)   all 0.610   native 0.506   external 0.007')
x = get('selection_rt_scores', inputs='wind', sample='all')
assert rounded(x, 'gap filtered shrink low high', 3) == (.612, .065, .547, .210, .836)
x = get('selection_rt_complete', inputs='wind', year='all')
assert rounded(x, 'kept strong_kept own_gap shrink', 3) == (4933, 64, .665, -.053)
x = get('selection_early_dst', filter='external')
assert rounded(x, 'n kept gap subset shrink', 3) == (8759, 7456, -.109, -.022, -.087)
print('D2 gap reduction (nT)    all 0.603    outside strong storms 0.111')
for group, n in [('hot_before_start', 8), ('hot_before_min', 17),
                 ('hot_from_min', 27), ('hot', 52), ('strong', 275)]:
    x = get('diagnostics_d2_groups', period='P0', group=group)
    assert int(x['n']) == n
    if group == 'strong':
        assert int(x['events']) == 17
for period, expected, ci, scenario in [
        ('P0', (79, 13, 17.96), (2.24, 29.88), (78, 33.04, 17.98, 12.78)),
        ('2025', (48, 5, -5.12), (-7.66, -3.95), (48, 48.08, 19.17, 16.83))]:
    x = get('diagnostics_d2_groups', period=period, group='source_post')
    assert rounded(x, 'n events gap', 2) == expected
    assert rounded(get('diagnostics_d2_interval', period=period), 'low high', 2) == ci
    y = get('diagnostics_d2_physics', period=period)
    assert rounded(y, 'available quiet_rmse driven_rmse combined_rmse', 2) == scenario
x = get('history_d2_clocks', train='clean', group='rising')
assert rounded(x, 'n gap low high', 2) == (2196, -.66, -2.28, 1.03)
for train, expected, post in [('clean', (159, 3.88, 1.69, 6.26), (112, 1698, 1.82)),
                              ('all', (159, -.11, -1.74, 1.41), (112, 1698, 4.23))]:
    x = get('history_d2_paired', train=train)
    assert rounded(x, 'storms difference low high', 2) == expected
    assert round(float(x['rising']) - float(x['nonup']), 2) == expected[1]
    x = get('history_d2_stages', train=train, group='same_post')
    assert rounded(x, 'events n gap', 2) == post
assert rounded(get('history_d2_balance', training='mean_over_three'), 'contrast', 2) == (1.22,)
print('D2 rising minus non-rising gap (nT)    complete fits 3.88    all fits -0.11')
for setting, expected in [
        ('v5', [(4.16, -3.95), (5.53, -3.61), (2.93, -4.05)]),
        ('00', [(1.63, -.27), (1.70, -.64), (1.90, -.65)]),
        ('01', [(.81, -2.11), (2.90, -3.02), (2.01, -4.04)]),
        ('10', [(.24, .42), (.33, -.27), (-1.11, -2.11)]),
        ('11', [(.36, -.98), (2., -2.84), (-1.01, -5.70)])]:
    changes = 0
    for model, pair in zip(['DLinear', 'PatchTST', 'iTransformer'], expected):
        x = get('selection_d3_scores', setting=setting, model=model)
        assert rounded(x, 'gap complete_gap', 2) == pair
        assert round(float(x['ridge']) - float(x['network']), 2) == pair[0]
        changes += float(x['gap']) * float(x['complete_gap']) < 0
        if setting in ('01', '10'):
            assert (float(x['low']) * float(x['high']) > 0) == (setting == '01')
    print('D3 sign changes', 'reference' if setting == 'v5' else setting, changes)
for measure, expected in [('observed', 1321), ('imposed', 858), ('residual', 463)]:
    x = get('diagnostics_d3_transplant', model='PatchTST', measure=measure)
    assert rounded(x, 'n pairs mse_adv_change', 0) == (92, 4590, expected)
for target, flips in [('solo', 3), ('psp', 0), ('h2', 2)]:
    for policy in ['base', 'x3', 'x10', 'x30', 'x100', 'x300', 'x1000', 'refit_no_flag']:
        x = get('history_d3_paths', target=target, policy=policy)
        assert int(x['flips']) == flips
        assert sum(float(x[k]) * float(x[k+'_complete']) < 0
                   for k in ['DLinear', 'PatchTST', 'iTransformer']) == flips
for policy, expected in [('base', 109.97), ('inference_off', 104.92),
                         ('refit_no_flag', 108.10), ('selected', 109.27)]:
    assert rounded(get('history_d3_scores', target='solo', policy=policy), 'rmse', 2) == (expected,)
totals = {k: [0, 0] for k in ['native', 'latest', 'both']}
for year, expected, ci in [(2025, [(9, 210), (16, 492), (15, 432)], (12, -105, 90)),
                           (2026, [(2, 123), (6, 321), (6, 324)], (-3, -129, 132))]:
    setting = dict(year=year, scenario='available', cap=5)
    for name, value in zip(totals, expected):
        row = get('selection_r1_scores', model=name, **setting)
        assert rounded(row, 'hits false', 0) == value
        assert int(row['events']) == (64 if year == 2025 else 40)
        assert 48 * value[0] - value[1] == int(float(row['utility']))
        totals[name] = [a+b for a, b in zip(totals[name], value)]
    x = get('selection_r1_changes', base='latest', compare='both', **setting)
    assert rounded(x, 'u48 u48_lo u48_hi', 0) == ci
    assert 48*(expected[2][0]-expected[1][0]) - expected[2][1]+expected[1][1] == ci[0]
    print('U48', year, dict(zip(totals, [48*h-f for h, f in expected])), 'never warn 0')
    print('R1', year, 'combined minus bulletin U48 and interval', ci)
for name, change in [('native', (10, 423)), ('latest', (-1, -57))]:
    assert tuple(a-b for a,b in zip(totals['both'], totals[name])) == change
print('R1 pooled hits and false hours', totals)
print('Verified', len(tables), 'aggregate files')
