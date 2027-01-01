"""Score the AlphaSolar-Bench v1 archive, using separately supplied frozen source files."""
from argparse import ArgumentParser
from calendar import monthrange
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
import pandas as pd

from statistics_paired import historical_scores


ROOT = Path(__file__).resolve().parent
MANIFEST_SHA = 'bd09b921d6bc76fd087d2f9641e87b8d6d0e35eab773998a2eed73f0e8de57e6'
TASKS = {'c1_wind_b72': (72, ('ridge96', 'ridge160_zero', 'ridge160_real')),
         'c2_dst24': (24, ('tree', 'scalar_residual', 'zero_aia_residual', 'real_aia_residual'))}
HOUR = 3_600_000_000_000
YEARS = (2023, 2024, 2025, 2026)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def file_hash(path):
    with path.open('rb') as f:
        digest = sha256()
        for block in iter(lambda: f.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def array_hash(array, dtype):
    return sha256(np.ascontiguousarray(array, dtype=dtype).tobytes()).hexdigest()


def record_rows(bundle, name):
    with gzip.GzipFile(fileobj=bundle.open(name)) as stream:
        return [json.loads(line) for line in stream]


def clocks(values):
    return np.asarray([v.removesuffix('Z') for v in values], dtype='datetime64[ns]').astype('<i8')


def year_of(ns):
    return ns.astype('datetime64[ns]').astype('datetime64[Y]').astype(int) + 1970


def year_doy_hour(source):
    return pd.DatetimeIndex(pd.to_datetime(source[0].astype(str), format='%Y')
                            + pd.to_timedelta(source[1] - 1, unit='D')
                            + pd.to_timedelta(source[2], unit='h'), name='time')


def load_mfi(path):
    source = pd.read_csv(path, sep=r'\s+', header=None)
    require(source.shape[1] == 21, f'Invalid Wind MFI layout: {path.name}')
    yr, month = int(path.name[:4]), int(path.name[4:6])
    valid_time = ((source[0] == yr) & (source[1] == month)
                  & source[2].between(1, monthrange(yr, month)[1])
                  & source[3].between(0, 23) & source[4].between(0, 59))
    source = source.loc[valid_time]
    date = source[[0, 1, 2, 3]].set_axis(['year', 'month', 'day', 'hour'], axis=1)
    frame = source[[10, 9]].set_axis(['field', 'bz'], axis=1).astype(float)
    frame.index = pd.DatetimeIndex(pd.to_datetime(date), name='time')
    support = source[15].to_numpy() > 0
    frame = frame.where(np.isfinite(frame) & ~np.isclose(frame, -1e31))
    frame['field'] = frame['field'].where(support & (frame['field'] >= 0))
    frame['bz'] = frame['bz'].where(support)
    return frame


def load_coho(path):
    source = pd.read_csv(path, sep=r'\s+', header=None)
    year = int(path.stem[-4:])
    require(source.shape[1] == 18 and (source[0] == year).all()
            and source[2].between(0, 23).all(), f'Invalid Wind COHO layout: {path.name}')
    part = source[[10, 16]].set_axis(['speed', 'density'], axis=1).astype(float)
    part.index = year_doy_hour(source)
    return part.where(np.isfinite(part) & (part > 0) & (part != [99999.9, 999.99]))


def load_dst(path):
    # Field 41 (one-based) is Dst in OMNI2; first 3 are UTC year, DOY and hour.
    source = pd.read_csv(path, sep=r'\s+', header=None, usecols=[0, 1, 2, 40])
    series = pd.Series(source[40].to_numpy(dtype=float), index=year_doy_hour(source))
    return series.where(~np.isclose(series, 99999., atol=1e-3))


def combine(paths, parser):
    return pd.concat([parser(path) for path in paths], verify_integrity=True).sort_index()


def values(series, ns):
    data = series.reindex(pd.DatetimeIndex(ns.astype('datetime64[ns]'))).to_numpy()
    require(np.isfinite(data).all(), 'Missing observations on the registered input clock')
    return data


def inventory(bundle, task, targets, profile):
    if task == 'c1_wind_b72':
        months = set(np.datetime_as_string(targets.astype('datetime64[ns]'), unit='M'))
        sources = json.loads(bundle.read('wind_raw_file_manifest.json'))
        mag = {s['path']: s for s in sources if re.fullmatch(r'\d{6}_wind_mag_1hour\.asc', s['path'])}
        if profile == 'score':
            selected = {month.replace('-', '') + '_wind_mag_1hour.asc' for month in months}
            return {'wind/' + name: mag[name] for name in sorted(selected)}
        coho = {s['path']: s for s in sources if re.fullmatch(r'wind_merged_hr\d{4}\.txt', s['path'])}
        return {'wind/' + name: rec for name, rec in sorted({**mag, **coho}.items())}
    sources = json.loads(bundle.read('c2_scalar_raw_file_manifest.json'))
    years = set(year_of(targets))
    files = {f"omni/omni2_{r['year']}.dat": r for r in sources['OMNI2_and_Kyoto_Dst']
             if profile == 'refit' or r['year'] in years}
    if profile == 'refit':
        gfz = sources['GFZ_Kp_and_F107']
        files['kp_f107/' + gfz['url'].rsplit('/', 1)[-1]] = gfz
    return files


def inspect_files(base, sources):
    report = {}
    for name, source in sources.items():
        path = base / name
        observed = file_hash(path) if path.is_file() else None
        status = 'exact' if observed == source['sha256'] else 'missing' if observed is None else 'hash_mismatch'
        report[name] = {'status': status, 'expected_sha256': source['sha256'],
                        'found_sha256': observed, 'provider_url': source['url']}
    return report


def coverage(records, locked):
    counts = {key: sum(r[key] for r in records) for key in locked['counts']}
    require(len(records) == locked['candidates'] and counts == locked['counts'], 'Coverage differs from manifest')
    tallies, episodes = defaultdict(Counter), defaultdict(set)
    for row in records:
        present = ('candidates', *(key for key in counts if row[key]))
        groups = {'year': row['issue_utc'][:4], 'carrington': row['carrington_rotation'],
                  'issue_speed_km_s': row['issue_speed_bin_km_s']}
        episode = row['dst_storm_episode_start_at_target_utc']
        for name, value in groups.items():
            group = (name, 'unknown' if value is None else str(value))
            tallies[group].update(present)
            if episode:
                for key in present:
                    episodes[group, key].add(episode)
    strata = defaultdict(dict)
    for group, tally in sorted(tallies.items()):
        name, value = group
        keys = ('candidates', *counts)
        strata[name][value] = {**{key: tally[key] for key in keys},
                               'distinct_dst_episodes_at_target': {key: len(episodes[group, key]) for key in keys}}
    require(strata == locked['strata'], 'Stratified coverage differs from manifest')
    return {'candidates': len(records), **counts, 'strata': dict(strata)}


def execute(task, mode, base, bundle, reference):
    candidate_rows = record_rows(bundle, task + '_origins.jsonl.gz')
    counts = coverage(candidate_rows, json.loads(bundle.read('coverage.json'))[task])
    fold = json.loads(bundle.read('folds.json'))[task]
    rows = [r for r in candidate_rows if r['is_historical_score_member']]
    lead, arms = TASKS[task]
    clock = clocks(r['issue_utc'] for r in rows)
    targets = clocks(r['target_hour_start_utc'] for r in rows)
    ref = reference[task]
    require(np.all(np.diff(clock) > 0) and np.array_equal(targets, clock + lead * HOUR)
            and array_hash(clock, '<i8') == ref['locked_case_sha256'], 'Invalid registered issue/target clock')
    files = inspect_files(base, inventory(bundle, task, targets, mode))
    result = {'coverage': counts, 'files': files,
              'input_status_counts': dict(Counter(f['status'] for f in files.values()))}
    if any(f['status'] != 'exact' for f in files.values()):
        return False, result

    with np.load(ROOT / 'predictions' / (task + '_predictions.npz'), allow_pickle=False) as packet:
        estimates = packet['predictions']
        require(tuple(packet['arms']) == arms and np.array_equal(clock, packet['t0_ns'])
                and estimates.shape == (len(clock), len(arms)) and np.isfinite(estimates).all(),
                'Forecast table differs from its registered schema')
    if task == 'c1_wind_b72':
        raw = combine([base / name for name in files if name.endswith('.asc')], load_mfi)
        truth = values(raw['field'], targets)
    else:
        raw = combine([base / name for name in files if name.startswith('omni/')], load_dst)
        truth = values(raw, targets)
    truth_hash = array_hash(truth, '<f8')
    require(truth_hash == ref['locked_truth_sha256'], 'Rebuilt labels differ from the registered bytes')
    quality = np.asarray([r.get('target_archive_quality') for r in rows])
    result.update(label_sha256=truth_hash, issue_sha256=ref['locked_case_sha256'],
                  scores=historical_scores(task, clock, truth, estimates, arms, quality, ref['scores']))
    if mode == 'refit':
        from refit import c1_refit, c2_refit
        if task == 'c1_wind_b72':
            renewed, details = c1_refit(base, files, raw, clock, fold, ref)
        else:
            renewed, details = c2_refit(base, bundle, clock, truth, fold)
        maximum = float(np.max(np.abs(renewed - estimates[:, 0])))
        tolerance = ref['tolerance_nt'] if task == 'c1_wind_b72' else ref['baseline_tolerance_nt']
        passed = maximum <= tolerance
        result['refit'] = {'arm': arms[0], 'max_absolute_difference_nt': maximum,
                           'tolerance_nt': tolerance, 'pass': passed, 'folds': details}
        return passed, result
    return True, result


def verify_package():
    for line in (ROOT / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        want, name = line.split('  ', 1)
        part = Path(name)
        require(not part.is_absolute() and '..' not in part.parts, 'Invalid checksum path')
        require(file_hash(ROOT / part) == want, f'Package member differs: {part}')


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=('inventory', 'score', 'refit'))
    p.add_argument('--task', choices=('c1', 'c2', 'both'), default='both')
    p.add_argument('--profile', choices=('score', 'refit'), default='score', help='For inventory only')
    p.add_argument('--data', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    verify_package()
    path = ROOT / 'review_manifest.zip'
    lock = json.loads((ROOT / 'manifest_lock.json').read_bytes())
    require(lock['original_manifest_sha256'] == MANIFEST_SHA, 'Frozen manifest identity changed')
    reference = json.loads((ROOT / 'score_lock.json').read_bytes())
    require(reference['manifest_sha256'] == MANIFEST_SHA, 'Forecast/manifest identity mismatch')
    results, all_ok = {}, True
    with ZipFile(path) as bundle:
        require(set(bundle.namelist()) == set(lock['original_members_sha256']), 'Manifest files differ from lock')
        for name, digest in lock['original_members_sha256'].items():
            require(sha256(bundle.read(name)).hexdigest() == digest, f'Original manifest member changed: {name}')
        for task in TASKS:
            if args.task not in ('both', task[:2]):
                continue
            if args.mode == 'inventory':
                rows = record_rows(bundle, task + '_origins.jsonl.gz')
                targets = clocks(r['target_hour_start_utc'] for r in rows if r['is_historical_score_member'])
                files = inspect_files(args.data, inventory(bundle, task, targets, args.profile))
                okay = all(f['status'] == 'exact' for f in files.values())
                results[task] = {'files': files, 'input_status_counts': dict(Counter(f['status'] for f in files.values()))}
            else:
                okay, results[task] = execute(task, args.mode, args.data, bundle, reference)
            all_ok &= okay
    report = {'mode': args.mode, 'pass': all_ok, 'frozen_manifest_sha256': MANIFEST_SHA, 'tasks': results}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    for task, result in results.items():
        print(f"{task}: {result['input_status_counts']}, "
              f"label_sha256={result.get('label_sha256', '-')}, refit={result.get('refit', {}).get('pass', '-')}")
    return 0 if all_ok else 2


if __name__ == '__main__':
    raise SystemExit(main())
