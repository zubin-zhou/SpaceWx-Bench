"""Forecast ledgers for Kp and F10.7. Keep issues distinct from verification."""
import csv
import hashlib
import json
import math
import sys
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from shared import need, Problem, chain

HERE = Path(__file__).resolve().parent
ZIP = 'b40e35048ff7540a596c7c532d3c6279e35b4286626c51a6539240de4037f070'
SCALE = 100_000_000_000
CLOCKS = ('header', 'modified', 'wmo')
HOURS = (24, 48, 72)
PANELS = ('2025', '2026')
UTC = '%Y-%m-%dT%H:%M:%SZ'


def rows(path):
    with path.open(encoding='utf-8', newline='') as f:
        yield from csv.DictReader(f, strict=True)


def table(path, records):
    records = iter(records)
    first = next(records)
    with path.open('x', newline='', encoding='utf-8') as f:
        out = csv.DictWriter(f, fieldnames=list(first), lineterminator='\n')
        out.writeheader()
        out.writerow(first)
        for row in records:
            need(row.keys() == first.keys(), 'row schema')
            out.writerow(row)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, obj):
    with path.open('x', encoding='utf-8', newline='') as f:
        json.dump(obj, f, allow_nan=False, sort_keys=True, separators=(',', ':'))
        f.write('\n')


def load(path):
    return json.loads(path.read_bytes())


def install(zfile, folder):
    need(digest(zfile) == ZIP, 'input ZIP')
    folder.mkdir(exist_ok=False)
    with zipfile.ZipFile(zfile) as z:
        need(len(set(z.namelist())) == len(z.namelist()) and z.testzip() is None, 'ZIP')
        z.extractall(folder)
    for line in (folder/'SHA256SUMS').read_text(encoding='utf8').splitlines():
        h, k = line.split('  ', 1)
        need(digest(folder/k) == h, k)


def inventory(source):
    """Make a key per raw report within the clock, never per forecast use."""
    ncei, wire = defaultdict(list), defaultdict(list)
    for part in ('data', 'data-2026'):
        for r in rows(source/part/'updates.csv'):
            if r['kp_thirds']:
                ncei[r['target_utc']].append((r['scheduled_utc'], r['issued_utc'],
                         r['modified_utc'], r['kp_thirds'], r['file']))
    for r in rows(source/'wire.csv'):
        if r['state'] != 'chosen':
            continue
        day0 = datetime.strptime(r['scheduled_utc'][:10], '%Y-%m-%d')
        for dy in (1, 2):
            for hh in range(0, 24, 3):
                raw = r[f'day{dy}_h{hh:02d}']
                if raw:
                    target = (day0+timedelta(days=dy, hours=hh)).strftime(UTC)
                    wire[target].append((r['scheduled_utc'], r['issued_utc'],
                                         r['wmo_utc'], raw, r['member']))
    return {'header': ncei, 'modified': ncei, 'wmo': wire}


def eligible(archive, rec):
    clock, t = rec['clock'], rec['issue_utc']
    options = []
    for slot, printed, second, value, name in archive[clock][rec['target_utc']]:
        evidence = '' if clock == 'header' else second
        if not slot or not printed or max(slot, printed, evidence) > t:
            continue
        if clock != 'header' and not evidence:
            continue
        need(name and 0 <= int(value) <= 27, 'source')
        options.append((slot, printed, evidence, value, name))
    options.sort(reverse=True)
    need(len(options) == len({v[-1] for v in options}), 'duplicate option')
    chosen = options[0][:4] if options else ('',)*4
    need(chosen == tuple(rec[k] for k in ('slot_utc', 'printed_utc',
                                          'evidence_utc', 'kp_thirds')), 'clock')
    return options


def logit_model(spec, native, raw=None):
    p = min(1-1.e-6, max(1.e-6, native))
    z = spec['intercept'] + spec['coef'][0]*math.log(p/(1-p))
    if raw is not None:
        z += spec['coef'][1]*(int(raw)/3)
    return 1/(1+math.exp(-z))


def freeze(view):
    cov, norm, n = 0., 0., 0
    for r in rows(view):
        need(r['target_utc'] < '2025-01-01' and r['issue_utc'] >= '2023-01-01', 'holdout')
        if not r['kp_thirds']:
            continue
        p = float(r['native'])
        d = (int(r['kp_thirds']) >= 15)-p
        cov += d*(int(r['kp_ge_5'])-p)
        norm += d*d
        n += 1
    return (min(1., max(0., cov/norm)) if norm else 0.), n


def issue(folder, out):
    # Only timestamped inputs and the original training labels enter here.
    sys.path.insert(0, str(folder/'experiments/replication'))
    import task
    views = out/'views'
    task.build(folder/'reference', views)
    info = load(folder/'reference/forecasts/exceedance/seal.json')
    need(info['cutoff'] == task.CUT, 'coefficient cutoff')
    specs = {(a['clock'], a['lead']): a['models'] for a in info['parameters']}
    archive = inventory(folder/'experiments/kp')
    weights = []
    for clock in CLOCKS:
        for lead in HOURS:
            train = views/clock/str(lead)/'train.csv'
            a, n = freeze(train)
            weights.append(dict(clock=clock, lead=lead, n=n, weight=f'{a:.15f}',
                                train_sha256=digest(train)))
    table(out/'weights.csv', weights)
    n = 0
    hashes = {'weights.csv': digest(out/'weights.csv')}
    for w in rows(out/'weights.csv'):
        clock, lead = w['clock'], int(w['lead'])
        spec = specs[clock, lead]
        items = []
        for r in rows(views/clock/str(lead)/'test.csv'):
            need(tuple(r) == task.PUBLIC and r['issue_utc'] >= task.CUT, 'test input')
            need(datetime.strptime(r['target_utc'], UTC)-datetime.strptime(r['issue_utc'], UTC)
                 == timedelta(hours=lead), 'lead')
            choices = eligible(archive, r)
            p = float(r['native'])
            cal = logit_model(spec['cal_native'], p)
            matched = logit_model(spec['matched'], p) if choices else cal
            forecasts = [(name, slot, logit_model(spec['joint'], p, raw))
                         for slot, _, _, raw, name in choices]
            gap = (int(r['kp_thirds']) >= 15)-p if choices else 0.
            items.append(dict(issue=r['issue_utc'], target=r['target_utc'], native=p,
                              half=p+.5*gap, fifth=p+.2*gap, tuned=p+float(w['weight'])*gap,
                              matched=matched, cal=cal, options=forecasts))
        name = f'{clock}-{lead}.json'
        save(out/name, items)
        hashes[name] = digest(out/name)
        n += len(items)
    need(n == 43416, 'participant calendar')
    save(out/'seal.json', dict(input_zip=ZIP, issued=n, files=hashes))


def ledger(folder, out):
    """Only after the forecast hashes are fixed, join to public Kp labels."""
    seal = load(out/'seal.json')
    need(seal['input_zip'] == ZIP, 'wrong input archive')
    for name, h in seal['files'].items():
        need(digest(out/name) == h, 'changed forecast')
    truth = {}
    for part in ('data', 'data-2026'):
        for r in rows(folder/'experiments/kp'/part/'observations.csv'):
            need(r['target_utc'] not in truth, 'duplicate label')
            truth[r['target_utc']] = int(r['kp_thirds']) >= 15
    by = defaultdict(list)
    for clock in CLOCKS:
        for lead in HOURS:
            for item in load(out/f'{clock}-{lead}.json'):
                item['truth'] = truth[item['target']]
                by[(item['issue'][:4], clock, lead)].append(item)
    return by


def kp(groups, route, control):
    """Construct per-horizon changes. Weights are applied after compilation."""
    need(route in ('direct', 'chain') and control in ('matched', 'constant'), 'policy')
    dates = {}
    for group in groups:
        for item in group:
            for name, date, _ in item['options']:
                need(dates.setdefault(name, date) == date, 'unstable ID')
    reports = tuple(sorted(dates, key=lambda k: (dates[k], k)))
    index = {r: i for i, r in enumerate(reports)}
    parts = []
    for group in groups:
        uses = []
        for item in group:
            obs = item['truth']
            available = item['options']
            current = available if route == 'chain' else available[:1]
            ref = item['matched'] if control == 'matched' else item['cal']
            ids = [index[k] for k, _, _ in current]
            # If no bulletin survives, both fall back to the same calibrated forecast.
            gains = [round(SCALE*((ref-obs)**2-(p-obs)**2)) for _, _, p in current]
            uses.append((ids, gains, 0))
        parts.append(chain(reports, uses))
    return parts, tuple(map(len, groups))


def radio_inputs(folder):
    sys.path.insert(0, str(folder/'horizon'))
    import radio
    return radio.all_panels()


def solar(panel, scope, recovery):
    """Compile a two-input dependency (current, historic) into signed terms."""
    need(recovery in ('next', 'never') and scope in ('triples', 'calendar'), 'policy')
    days = panel.keys(scope)
    index = {day: i for i, day in enumerate(days)}
    scores = []
    for lead in range(3):
        gain = 0
        d = defaultdict(int)
        for i, day in enumerate(days):
            if lead not in panel.groups.get(day, {}):
                continue
            now, missing, prior = panel.groups[day][lead]
            g = now['x']-now['direction']
            gain += g
            d[(i,)] += g
            if recovery == 'never' and prior in index:
                j = index[prior]
                need(j < i, 'future history')
                price = g-(missing['x']-missing['direction'])
                d[(j,)] += price
                d[j, i] -= price
        scores.append(Problem(days, gain, d))
    return scores, tuple(panel.counts) if scope == 'calendar' else (len(days),)*3
