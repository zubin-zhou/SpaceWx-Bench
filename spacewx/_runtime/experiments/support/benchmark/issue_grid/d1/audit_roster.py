"""Rebuild D1 eligibility from frozen Wind files with Python's standard library.

Pass the released r2/public_manifest.zip and the directory of registered Wind files.
No model scores or look-ahead features are computed.
"""

import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import gzip
import io
import json
import math
from pathlib import Path
import struct
from zipfile import ZipFile

MANIFEST = '9a89c168fe7cd6ef31ffc3a527ca08c7c39bad97d5e5578e0c6259703e403577'
REFERENCE = 'ccfdecd92b49fa0e36e704bd21e864d3f214df0168d7e30c18c3a71c2a5690f4'
SCORED_KEYS = 'b87e4b8f9d196fc1eeb78be2b09d68a1e059bcfa8687027feb0be27f8c7c4eae'
SCORED_TARGETS = '1244f68bca607b19819e6b6ecbe2a6527ac8e5040bb44ad2ef44f7c3abce87a8'
CUTOFF = datetime(2026, 12, 12, 15, 28, 13, tzinfo=timezone.utc)
FIRST = datetime(2023, 1, 1)
LAST_OBSERVATION = datetime(2026, 10, 18)
H = timedelta(hours=1)
NAMES = ('plasma_speed', 'proton_density', 'bz_gsm', 'field_mag_avg')


def require(flag, detail):
    if not flag:
        raise ValueError(detail)


def iso(t):
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


def verified(path, expected):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == expected, path.name)
    return data


def load(directory, records):
    swe, mfi, files, rejected = {}, {}, {}, Counter()

    def lines(name, n):
        rec = records[name]
        require(datetime.fromisoformat(rec['retrieved_utc']) <= CUTOFF and
                parsedate_to_datetime(rec['http_last_modified']) <= CUTOFF, name)
        data = verified(directory / name, rec['sha256'])
        require(len(data) == rec['bytes'], name)
        files[name] = rec['sha256']
        for line in data.splitlines():
            fields = line.split()
            require(len(fields) == n, name)
            yield fields

    def finite(value, fill):
        return value if math.isfinite(value) and value > 0 and value != fill else None

    def magnetic(value):
        return value if math.isfinite(value) and not math.isclose(value, -1e31, rel_tol=1e-5) else None

    for year in range(2010, 2027):
        for row in lines(f'wind_merged_hr{year}.txt', 18):
            y, doy, h = map(int, row[:3])
            t = datetime(y, 1, 1, h) + timedelta(days=doy-1)
            require(y == t.year == year and t not in swe, iso(t))
            swe[t] = (finite(float(row[10]), 99999.9), finite(float(row[16]), 999.99))
        for month in range(1, 11 if year == 2026 else 13):
            name = f'{year}{month:02d}_wind_mag_1hour.asc'
            for row in lines(name, 21):
                try:
                    t = datetime(*map(int, row[:5]))
                except ValueError:
                    rejected[name] += 1
                    continue
                if t.year != year or t.month != month:
                    rejected[name] += 1
                    continue
                t = t.replace(minute=0)
                require(t not in mfi, iso(t))
                bz, mag, fine = (magnetic(float(row[k])) for k in (9, 10, 15))
                mfi[t] = ((bz, mag if mag is not None and mag >= 0 else None)
                          if fine is not None and fine > 0 else (None, None))
    return swe, mfi, files, rejected


def count(rows):
    rows = list(rows)
    return dict(n=len(rows), known=sum(r['known'] for r in rows), issued=sum(r['complete'] for r in rows),
                original=sum(r['original'] for r in rows),
                missing_input_only=sum(not r['complete'] and r['known'] for r in rows),
                missing_target_only=sum(r['complete'] and not r['known'] for r in rows),
                missing_both=sum(not r['complete'] and not r['known'] for r in rows),
                missing_t_minus_2_field=sum(not r['latest'] for r in rows),
                no_field_in_history=sum(r['field_gaps']==24 for r in rows))


def audit(manifest, raw, original, out):
    with ZipFile(io.BytesIO(verified(manifest, MANIFEST))) as z:
        ledger = [json.loads(line) for line in gzip.decompress(z.read('c1_wind_b72_origins.jsonl.gz')).splitlines()]
        records = {r['path']: r for r in json.loads(z.read('wind_raw_file_manifest.json'))}
    swe, mfi, files, rejected = load(raw, records)
    old = None
    if original:
        old = {}
        for r in csv.DictReader(io.StringIO(verified(original, REFERENCE).decode())):
            if r['split']=='test' and r['origin_utc']>=iso(FIRST):
                d = old.setdefault(r['origin_utc'], {})
                if r['target']=='omni__field_mag_avg' and r['lead_hours']=='72':
                    require('value' not in d, "Duplicate historical target")
                    d['value'] = float(r['truth'])
    start = FIRST
    require((start-datetime(1970,1,1)) % (48*H) == timedelta(0), 'Start phase')
    require(len(files) == 219, 'Need all 219 registered Wind files')
    rows, values = [], []
    keys, truth = sha256(), sha256()
    while start+72*H <= LAST_OBSERVATION:
        issue = iso(start)
        target = start+72*H
        v = ledger[len(rows)]
        history = [start-lag*H for lag in range(2,26)]
        features = [swe.get(t,(None,None)) + mfi.get(t,(None,None)) for t in history]
        counts = [sum(x[k] is None for x in features) for k in range(4)]
        absent = [name for name,n in zip(NAMES,counts) if n]
        label = mfi.get(target, (None, None))[1]
        complete, known = not absent, label is not None
        reasons = (['incomplete_native_wind_lags'] if absent else [])
        if not known:
            reasons.append('missing_native_wind_field_target')
        require(v['issue_utc']==issue and v['target_hour_start_utc']==iso(target), issue)
        require(v['wind_history_hour_start_bounds_utc']==[iso(history[-1]),iso(history[0])], issue)
        require(v['wind_missing_history_fields']==absent and v['historical_score_exclusion_reasons']==reasons, issue)
        require(v['is_legacy_joint_origin']==complete and v['is_historical_score_member']==(complete and known), issue)
        require(v['historical_score_fold']==(start.year if complete and known else None), issue)
        require((v['aia_window_id'] is not None)==complete, issue)
        if old is not None:
            require((issue in old)==complete and (not complete or old[issue].get('value')==label), issue)
        if complete and known:
            ticks = (start-datetime(1970,1,1))//H
            keys.update(struct.pack('<q',ticks*3600000000000))
            truth.update(struct.pack('<d',label))
        rows.append(dict(issue_utc=issue,target_utc=iso(target),known=int(known),complete=int(complete),
                         original=int(complete and known),latest=int(features[0][-1] is not None),
                         field_gaps=counts[-1],missing_fields='|'.join(absent),missing_cells=sum(counts),
                         aia_recorded=int(v['aia_window_id'] is not None)))
        values.append(dict(issue_utc=issue,target_utc=iso(target),truth_nt=label,latest_field_nt=features[0][-1],
                           **{f'{key}_lag_{k+2}h': x[j] for j,key in enumerate(NAMES) for k,x in enumerate(features)}))
        start += 48*H
    require(len(rows)==len(ledger) and (old is None or len(old)==sum(r['complete'] for r in rows)), 'Coverage')
    require(keys.hexdigest()==SCORED_KEYS and truth.hexdigest()==SCORED_TARGETS, 'Legacy hashes')
    result=dict(status='passed', legacy_ledger_checked=old is not None, registered_manifest_sha256=MANIFEST,
                input_file_count=len(files), last_grid_hour=iso(LAST_OBSERVATION), last_file_hour=iso(max(mfi)),
                rejected_mfi_timestamps=dict(rejected), aggregate=count(rows),
                by_year={str(y):count(r for r in rows if r['issue_utc'].startswith(str(y))) for y in range(2023,2027)},
                by_input_gap_on_verified=dict(Counter(r['missing_fields'] or 'none' for r in rows if r['known'])),
                by_gap_latest_field_on_verified=dict(Counter(str(r['latest']) for r in rows if r['known'] and not r['complete'])),
                archive_score_issue_sha256=keys.hexdigest(), archive_score_truth_sha256=truth.hexdigest())
    out.mkdir(exist_ok=False,parents=True)
    with (out/'calendar.csv').open('x',encoding='utf-8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    result['calendar_sha256']=sha256((out/'calendar.csv').read_bytes()).hexdigest()
    with (out/'values.csv').open('x',encoding='utf-8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(values[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(values)
    result['values_sha256']=sha256((out/'values.csv').read_bytes()).hexdigest()
    (out/'audit.json').write_bytes((json.dumps(result,indent=2,allow_nan=False)+'\n').encode())
    print(json.dumps(result))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path,required=True)
    parser.add_argument('--raw',type=Path,required=True)
    parser.add_argument('--original',type=Path,help='Optional archived pre-benchmark forecast ledger for checking membership')
    parser.add_argument('--out',type=Path,required=True)
    audit(**vars(parser.parse_args()))
