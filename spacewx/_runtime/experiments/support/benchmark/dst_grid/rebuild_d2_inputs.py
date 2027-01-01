"""Reconstruct the frozen D2 24-hour replay grid offline from local artifacts."""
from argparse import ArgumentParser
from collections import Counter
import csv
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import numpy as np


HOUR = np.timedelta64(1, 'h')
START = np.datetime64('2023-01-01T00', 'h')
STOP = np.datetime64('2025-12-31T00', 'h')
END_OF_PUBLIC_TARGETS = '2026-01-01T00:00:00Z'
TARGET_LEAD = 24
READY_LAG = 2
HISTORY = 24
FIELDS = ('issue_utc', 'target_utc', 'truth_nt', 'episode_id', 'legacy_member', 'latest_dst', 'missing_cells')
ISSUE_FIELDS = ('issue_utc', 'target_utc', 'fold')
ORIGIN_MEMBER = 'c2_dst24_origins.jsonl.gz'
SCALAR_MEMBER = 'c2_scalar_raw_file_manifest.json'
EPISODE_FIELD = 'dst_storm_episode_start_at_target_utc'

# Whitespace-separated OMNI2 columns, numbered from zero, and R2 fill values.
FEATURES = (
    ('dst_nt', 40, 99999),
    ('plasma_speed_kms', 24, 9999.0),
    ('proton_density_cm3', 23, 999.9),
    ('bz_gsm_nt', 16, 999.9),
    ('field_mag_avg_nt', 8, 999.9),
)
SOURCE_SHA256 = {
    2022: '413ac4895d24cab0af4861710c437f12efab44f3cd6c814a614815fa0f2c8d88',
    2023: 'df74e09c22b126841835c0add8c46933b93118c33a1978f7e977f9488cf7d743',
    2024: '41f3b5891ce3f1220719d5c1ea808f3014f28a1704557d3363eefb5ee7c249b1',
    2025: '0c1cbad73ad812883a4c1ab49fbe30dda842d65efb89f5c0ea9f3447f9f52a5b',
}
MANIFEST_SHA = 'bd09b921d6bc76fd087d2f9641e87b8d6d0e35eab773998a2eed73f0e8de57e6'
PUBLIC_MEMBER_SHA256 = {
    'wind_raw_file_manifest.json': 'ae6c59d5bd35ef5db7391aa3dd475f267941ca4ad6751fca41c7c58683417ed0',
    SCALAR_MEMBER: '904353d359110c55fb9cac4f1e93444424aadc0c55ab70c3fa18f0846a07310a',
    'c1_wind_b72_origins.jsonl.gz': '7be00e384bb2dcf4896fb8680751dbbb2dabfca4a1a7b7beedc295b5e95201d0',
    ORIGIN_MEMBER: '2219f8c4c098ab70f63135ebe02a011f0df927bc2bf7867b9cc02a0580061839',
    'c2_training_memberships.jsonl.gz': '8ae61f7e2f04a866d6df82340798749033d0ee490933c58b371f175ebe651f52',
    'folds.json': '94696f331f49bcdcca3116e0603f87082063ae4bcf7fea6b6ae0f81a09206524',
}
REFERENCE_SHA256 = {
    'issue_ns': ('<i8', 'ff2f4c14e63b567ae91669d6b1d3fdd8af33cf4ea5382812a50fa4913604d4e6'),
    'truth_nt': ('<f8', 'd85a6e1c35941ee939f6404505a0dd6c8bbb15d948f171cf1f848b0d49957783'),
    'baseline_nt': ('<f8', '263caca7ac424e0fb4daed5a04eec4c868dec349b6d60cd6e0e303272c5ef633'),
}


def digest(payload):
    return sha256(payload).hexdigest()


def iso(times):
    return [str(time) + 'Z' for time in np.datetime_as_string(times, unit='s')]


def emit_csv(path, header, records):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(header)
        writer.writerows(records)


def scalar_text(value):
    return format(value, '.15g') if np.isfinite(value) else ''


def load_manifest(path):
    payload = path.read_bytes()
    manifest_sha = digest(payload)
    with ZipFile(BytesIO(payload)) as archive:
        names = archive.namelist()
        if manifest_sha != MANIFEST_SHA:
            if len(names) != len(PUBLIC_MEMBER_SHA256) or set(names) != set(PUBLIC_MEMBER_SHA256):
                raise ValueError('Unexpected public R2 manifest layout.')
            for name, expected in PUBLIC_MEMBER_SHA256.items():
                if digest(archive.read(name)) != expected:
                    raise ValueError(f'Unexpected bytes in public R2 manifest member {name}.')
        raw = gzip.decompress(archive.read(ORIGIN_MEMBER))
        protocols = json.loads(archive.read(SCALAR_MEMBER))
    roster = {}
    for line in raw.splitlines():
        row = json.loads(line)
        stamp = row['issue_utc']
        if stamp in roster:
            raise ValueError(f'Duplicate candidate key in frozen manifest: {stamp}')
        roster[stamp] = row
    records = {item['year']: item for item in protocols['OMNI2_and_Kyoto_Dst']}
    sources = {}
    for year, expected in SOURCE_SHA256.items():
        record = records[year]
        if record['sha256'] != expected:
            raise ValueError(f'Manifest pins a different version of OMNI2 {year}.')
        sources[year] = {key: record[key] for key in ('url', 'size', 'sha256', 'http_last_modified', 'fetch_date')}
    return roster, manifest_sha, sources


def read_omni(root):
    blocks, clocks = [], []
    for year, expected in SOURCE_SHA256.items():
        name = f'omni2_{year}.dat'
        payload = (root / name).read_bytes()
        if digest(payload) != expected:
            raise ValueError(f'Frozen OMNI2 digest differs: {name}')
        raw = np.loadtxt(BytesIO(payload), usecols=(0, 1, 2, *(column for _, column, _ in FEATURES)))
        begin = np.datetime64(f'{year}-01-01T00', 'h')
        time = np.arange(begin, np.datetime64(f'{year+1}-01-01T00', 'h'), HOUR)
        index = np.arange(len(time))
        expected_clock_cols = np.column_stack((np.full(len(time), year), index // 24 + 1, index % 24))
        if len(raw) != len(time) or not np.array_equal(raw[:, :3], expected_clock_cols):
            raise ValueError(f'Clock values do not form the complete expected year in {name}.')
        values = raw[:, 3:]
        fills = np.array([fill for _, _, fill in FEATURES])
        # Match the R2 OMNI parser's NumPy defaults and absolute tolerance.
        values[np.isclose(values, fills, atol=1e-3)] = np.nan
        blocks.append(values)
        clocks.append(time)
    return np.concatenate(clocks), np.concatenate(blocks)


def observed_episode_ids(dst, clock):
    threshold_hours = np.flatnonzero(np.isfinite(dst) & (dst <= -50))
    groups = np.split(threshold_hours, np.flatnonzero(np.diff(threshold_hours) > 24) + 1)
    ids = np.full(len(clock), '', dtype='U20')
    for group in groups:
        if len(group):
            ids[group] = iso(clock[group[:1]])[0]
    return ids


def public_member(row):
    return (row['is_historical_score_member'] and row['target_hour_end_utc'] <= END_OF_PUBLIC_TARGETS
            and row['target_archive_quality'] in ('final', 'provisional'))


def verify_reference(path, issues, truth):
    payload = path.read_bytes()
    with np.load(BytesIO(payload), allow_pickle=False) as block:
        if set(block.files) != {'task', *REFERENCE_SHA256} or block['task'].item() != 'c2':
            raise ValueError('The reference does not use the registered D2 schema.')
        for field, (dtype, expected) in REFERENCE_SHA256.items():
            array = block[field]
            if array.shape != (8055,) or not np.isfinite(array).all() or digest(np.asarray(array, dtype=dtype).tobytes()) != expected:
                raise ValueError(f'Unexpected {field} bytes in the D2 reference.')
        if not np.array_equal(block['issue_ns'], issues.astype('datetime64[ns]').astype('<i8')):
            raise ValueError('The D2 reference is for different issues.')
        if not np.array_equal(block['truth_nt'], truth):
            raise ValueError('The local OMNI2 Dst truth differs from the registered reference.')
    return digest(payload)


def verify_grid(stamps, target_stamps, truth, episodes, missing, membership, legacy, rows):
    for i in np.flatnonzero(membership):
        issue, target, label = stamps[i], target_stamps[i], truth[i]
        row = rows[issue]
        if (row['target_hour_start_utc'] != target or row['target_archive_quality'] != 'provisional'
                or (row[EPISODE_FIELD] or '') != episodes[i] or not np.isfinite(label)):
            raise ValueError(f'Hourly Dst target and original ledger disagree at {issue}.')
        expected = [] if missing[i] == 0 else ['incomplete_scalar_lags']
        if bool(legacy[i]) != (missing[i] == 0) or row['archive_panel_exclusion_reasons'] != expected:
            raise ValueError(f'Raw scalar missingness and original ledger disagree at {issue}.')


def cutoff_exclusions(rows):
    day = np.arange(STOP, STOP + 24 * HOUR, 3 * HOUR)
    rejected = []
    for issue, target, closes in zip(iso(day), iso(day + TARGET_LEAD * HOUR), iso(day + (TARGET_LEAD + 1) * HOUR)):
        row = rows[issue]
        code = 'outside_2010_2025_panel_target_cutoff'
        if (not row['is_historical_score_member'] or public_member(row) or row['target_hour_start_utc'] != target
                or row['target_hour_end_utc'] != closes or closes <= END_OF_PUBLIC_TARGETS
                or code not in row['archive_panel_exclusion_reasons']):
            raise ValueError(f'Unexpected public cutoff exclusion for {issue}.')
        rejected.append((issue, target, row['historical_score_fold'], closes, 1, code))
    return rejected


def feature_rows(clock, values, positions):
    stamps = iso(clock[positions])
    source = iso(clock[positions - READY_LAG])
    for issue, base, current in zip(stamps, source, values[positions - READY_LAG]):
        yield (issue, base, *(scalar_text(amount) for amount in current), *(int(x) for x in ~np.isfinite(current)))


def rebuild(args):
    rows, manifest_hash, sources = load_manifest(args.manifest)
    clock, values = read_omni(args.omni_dir)
    hourly = np.arange(START, STOP, HOUR)
    grid = np.arange(len(hourly)) % 3 == 0
    positions = np.searchsorted(clock, hourly)
    if not np.array_equal(clock[positions], hourly) or len(hourly) != 26280 or grid.sum() != 8760:
        raise ValueError('Unexpected full hourly or three-hour grid size.')
    stamps = iso(hourly)
    target_stamps = iso(hourly + TARGET_LEAD * HOUR)
    old_issues = {stamp for stamp, row in rows.items() if public_member(row)}
    legacy = np.array([stamp in old_issues for stamp in stamps])
    truth = values[positions + TARGET_LEAD, 0]
    episodes = observed_episode_ids(values[:, 0], clock)[positions + TARGET_LEAD]
    latest_dst = values[positions - READY_LAG, 0]
    lag_offsets = np.arange(READY_LAG, READY_LAG + HISTORY)
    missing_by_feature = (~np.isfinite(values[positions[:, None] - lag_offsets])).sum(axis=1)
    missing = missing_by_feature.sum(axis=1)
    if len(old_issues) != 8055 or legacy.sum() != 8055 or np.any(legacy & ~grid):
        raise ValueError('The reconstructed full grid does not exactly contain the old public cohort.')
    verify_grid(stamps, target_stamps, truth, episodes, missing, grid, legacy, rows)
    truth_reference_hash = verify_reference(args.reference, hourly[legacy], truth[legacy])
    excluded = cutoff_exclusions(rows)

    args.out.mkdir(parents=True, exist_ok=True)
    output = [(issue, target, scalar_text(y), ep, int(old), scalar_text(persist), int(miss))
              for issue, target, y, ep, old, persist, miss in zip(stamps, target_stamps, truth, episodes, legacy, latest_dst, missing)]
    emit_csv(args.out / 'hourly.csv', FIELDS, output)
    emit_csv(args.out / 'grid.csv', FIELDS, (output[i] for i in np.flatnonzero(grid)))
    emit_csv(args.out / 'issues.csv', ISSUE_FIELDS, ((stamps[i], target_stamps[i], int(stamps[i][:4])) for i in np.flatnonzero(grid)))
    emit_csv(args.out / 'excluded_target_cutoff.csv', (*ISSUE_FIELDS, 'target_hour_end_utc', 'original_historical_member', 'reason'), excluded)
    feature_names = tuple(name for name, _, _ in FEATURES)
    feature_header = ('issue_utc', 'source_hour_utc', *feature_names, *(f'{name}_missing' for name in feature_names))
    emit_csv(args.out / 'features.csv', feature_header, feature_rows(clock, values, positions))
    emit_csv(args.out / 'features_warmup.csv', feature_header, feature_rows(clock, values, np.arange(positions[0] - HISTORY + 1, positions[0])))

    years = np.array([stamp[:4] for stamp in stamps])
    scopes = {'all': np.ones(len(hourly), dtype=bool), **{y: years == y for y in ('2023', '2024', '2025')}}
    coverage = {}
    for key, scope in scopes.items():
        grid_scope = scope & grid
        total_grid = int(grid_scope.sum())
        kept = int((scope & legacy).sum())
        coverage[key] = {'hourly_issues': int(scope.sum()), 'hourly_known_truth': int((scope & np.isfinite(truth)).sum()),
                         'hourly_missing_latest_dst': int((scope & ~np.isfinite(latest_dst)).sum()),
                         'three_hour_issues': total_grid, 'three_hour_known_truth': int((grid_scope & np.isfinite(truth)).sum()),
                         'legacy_public_issues': kept, 'three_hour_nonlegacy_issues': total_grid - kept,
                         'three_hour_rows_with_missing_lags': int((grid_scope & (missing > 0)).sum()),
                         'grid_missing_cells_by_feature': dict(zip(feature_names, missing_by_feature[grid_scope].sum(axis=0).tolist())),
                         'most_missing_cells_in_one_grid_origin': int(missing[grid_scope].max())}
    outputs = ('hourly.csv', 'grid.csv', 'issues.csv', 'excluded_target_cutoff.csv', 'features.csv', 'features_warmup.csv')
    receipt = {'manifest_sha256': manifest_hash, 'reference_npz_sha256': truth_reference_hash,
               'reference_array_sha256': {x: expected for x, (_, expected) in REFERENCE_SHA256.items()},
               'omni2_sources': sources, 'support': coverage, 'target_cutoff_exclusions': len(excluded),
               'target_cutoff_reasons': dict(Counter(row[-1] for row in excluded)),
               'output_sha256': {name: digest((args.out / name).read_bytes()) for name in outputs}}
    (args.out / 'receipt.json').write_bytes((json.dumps(receipt, indent=2, allow_nan=False) + '\n').encode())
    print('D2 input verification passed: 26,280 hourly, 8,760 grid, 8,055 legacy, 705 scalar-gap rows and 8 cutoff exclusions.')


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ('manifest', 'reference'):
        parser.add_argument(f'--{name}', type=Path, required=True)
    parser.add_argument('--omni', '--omni-dir', dest='omni_dir', type=Path, required=True)
    parser.add_argument('--out', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    try:
        rebuild(args)
    except (ValueError, OSError, EOFError, BadZipFile) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
