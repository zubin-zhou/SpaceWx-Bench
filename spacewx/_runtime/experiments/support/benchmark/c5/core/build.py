"""C5 panel builder. Reuses the locked 2026-12-01 AlphaSolar orbit and profile definitions."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json

import numpy as np
import pandas as pd
from scipy.signal import find_peaks

YEARS = {'psp': range(2018,2026), 'solo': range(2020,2026)}
AU_KM, RSUN_KM, R_SOURCE_RSUN = 149597870.7, 695700., 2.5


CUT = pd.Timestamp('2023-01-01', tz='UTC')
RADIUS_BINS = [0.04, 0.075, 0.10, 0.15, 0.20, 0.25, 0.32, 0.40, 0.50, 0.65, 0.80, 1.05]
WIDTHS = [4, 4, 3, 7, 7, 7, 9, 9, 9, 9, 8, 8, 8, 8, 8, 8, 8, 10]
COLUMNS = ['year', 'doy', 'hour', 'radius_coho', 'lat_hgi', 'lon_hgi', 'br', 'bt', 'bn',
           'b', 'vr', 'vt', 'vn', 'speed', 'vlat', 'vlon', 'density', 'temperature']


def read_input(root, role):
    receipt = json.loads((root/f'{role}_receipt.json').read_bytes())
    file = Path(receipt['file'])
    if file.name != receipt['file']:
        raise ValueError('Receipt points outside the data directory')
    payload = (root / file).read_bytes()
    if receipt['sha256'] != sha256(payload).hexdigest() or receipt['bytes'] != len(payload):
        raise ValueError(f'{role} digest or length differs from receipt')
    return payload, receipt


def hours(root, mission):
    frames = []
    for year in YEARS[mission]:
        payload, _ = read_input(root, f'{mission}_annual_{year}')
        frame = pd.read_fwf(BytesIO(payload), widths=WIDTHS, names=COLUMNS, header=None)
        if (not frame.year.eq(year).all() or not frame.hour.between(0, 23).all()
                or not frame.doy.between(1, 366).all()):
            raise ValueError(f'Invalid COHO hour fields: {mission} {year}')
        epoch = pd.Timestamp(str(year), tz='UTC') + pd.to_timedelta((frame.doy - 1) * 24 + frame.hour, unit='h')
        frame.index = pd.DatetimeIndex(epoch)
        frames.append(frame[['radius_coho', 'lat_hgi', 'br', 'bt', 'bn', 'vr', 'density']])
    rows = pd.concat(frames).sort_index()
    if rows.index.has_duplicates:
        raise ValueError(f'Duplicate hourly epochs: {mission}')
    return rows


def orbit_data(root, mission):
    payload, _ = read_input(root, f'{mission}_orbits')
    table = json.loads(payload)['result'].split('$$SOE')[1].split('$$EOE')[0].strip().splitlines()
    values = [line.split(',') for line in table]
    epoch = pd.DatetimeIndex(pd.to_datetime([(float(x[0])-2440587.5)*86400-69.184 for x in values],
                                            unit='s', utc=True)).round('min')
    xyz = np.array([[float(x) for x in row[2:5]] for row in values])
    r = np.linalg.norm(xyz, axis=1) / AU_KM
    if not (len(r) > 7_000 and np.all(np.diff(epoch.as_unit('ns').asi8) == 6 * 3600 * 10**9)):
        raise ValueError(f'Gaps or wrong cadence in JPL {mission} trajectory')
    # A local maximum in the actual heliocentric trajectory closes the orbit.
    aphelia, _ = find_peaks(r, distance=40*4 if mission == 'psp' else 75*4, prominence=0.04)
    result = []
    for left, right in zip(aphelia[:-1], aphelia[1:]):
        peri = left + int(r[left:right].argmin())
        start, end = epoch[left], epoch[right]
        role = 'train' if end <= CUT else 'test' if start >= CUT else 'crosses_cut'
        if (end - start).days < 50 or not left < peri < right:
            raise ValueError('Invalid complete orbit')
        result.append({'id': f'{mission}_{epoch[peri]:%Y%m%d}', 'start': start, 'end': end, 'peri': epoch[peri],
                       'peri_au': float(r[peri]), 'role': role})
    return epoch, r, result


def prepare(root, mission):
    rows = hours(root, mission)
    pos_epoch, radius, orbits = orbit_data(root, mission)
    rows['r'] = np.interp((rows.index + pd.Timedelta(minutes=30)).as_unit('ns').asi8,
                          pos_epoch.as_unit('ns').asi8, radius, left=np.nan, right=np.nan)
    map_ok = rows.radius_coho.between(.03, 1.15) & rows.r.notna()
    difference = np.abs(rows.loc[map_ok, 'r'] - rows.loc[map_ok, 'radius_coho'])
    if (difference > .015).mean() > .005:
        raise ValueError(f'COHO radius does not agree with JPL for {mission}')
    rows['bin'] = pd.cut(rows.r, RADIUS_BINS, right=False, labels=False)
    rows['orbit'] = ''
    rows['phase'] = ''
    rows['partition'] = ''
    for orbit in orbits:
        full = (rows.index >= orbit['start']) & (rows.index < orbit['end'])
        rows.loc[full, 'orbit'] = orbit['id']
        rows.loc[full, 'phase'] = np.where(rows.index[full] < orbit['peri'], 'in', 'out')
        rows.loc[full, 'partition'] = orbit['role']
    rows['day'] = rows.index.floor('D')
    rows['mission'] = mission
    speed_ok = rows.vr.between(125, 1000) & rows.density.between(.01, 9500)
    magnetic = rows[['br','bt','bn']].abs().lt(5000).all(axis=1)
    magnetic &= (rows.br**2 + rows.bt**2 > 0)
    rows['phi_obs'] = np.where(magnetic, np.rad2deg(np.arctan2(rows.bt, rows.br)), np.nan)
    accepted = rows.loc[speed_ok & rows.bin.notna() & rows.partition.isin(['train', 'test'])].copy()
    accepted['bin'] = accepted.bin.astype(int)
    report = {'n_input_hours': len(rows), 'n_complete_orbits': len(orbits),
              'coho_jpl_radius_p95_abs_au': float(difference.quantile(.95)),
              'n_usable_hours': {key: int(value) for key, value in accepted.partition.value_counts().items()},
              'radius_span_au': [float(accepted.r.min()), float(accepted.r.max())],
              'orbits': orbits}
    return accepted, report


def summarize(hourly, min_hours=12):
    daily_keys = ['mission', 'partition', 'orbit', 'phase', 'bin', 'day']
    days = hourly.groupby(daily_keys, observed=True).agg(vr=('vr','median'), r=('r','median'), hours=('vr','size'))
    days = days.loc[days.hours >= 4]
    collapse = {'r': ('r', 'median'), 'hours': ('hours', 'sum'), 'days': ('vr', 'size'),
                'q25': ('vr', lambda v: np.quantile(v, .25)), 'q50': ('vr', 'median'),
                'q75': ('vr', lambda v: np.quantile(v, .75))}
    cells = days.groupby(level=daily_keys[:-1]).agg(**collapse).reset_index()
    cells = cells.loc[cells.hours >= min_hours].copy()
    phases = cells.groupby(['orbit', 'phase']).bin.transform('size')
    return cells.loc[phases >= 2].reset_index(drop=True)


def profile(radius, amplitude, length):
    r = np.asarray(radius) * AU_KM / RSUN_KM
    outer = AU_KM / RSUN_KM
    q_out = np.exp(-(outer - R_SOURCE_RSUN)/length)
    q = (np.exp(-(r - R_SOURCE_RSUN)/length) - q_out) / (1 - q_out)
    return 1.0 - amplitude*q



HERE=Path(__file__).resolve().parent
LOCK='6f61e81352ff5786452a8a2639955cde86350cd6f53f0c076fff9546390b29e4'

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def make_panel(root,output):
    if not __debug__: raise RuntimeError('Checks require Python without -O')
    output.mkdir(exist_ok=True,parents=True)
    inputs={}
    blocks=[]
    flights=[]
    counts={}
    for m in YEARS:
        for part in ['orbits']+[f'annual_{y}' for y in YEARS[m]]:
            role=m+'_'+part
            inputs[role]=read_input(root,role)[1]
        panel,rep=prepare(root,m)
        blocks.append(panel)
        flights.extend(dict(mission=m,**f) for f in rep.pop('orbits'))
        counts[m]=rep
    cells=summarize(pd.concat(blocks))
    ref=root/'orbit_radial_cells.csv'
    if ref.exists():
        if digest(ref)!=LOCK:
            raise ValueError('Original reference panel changed')
        pd.testing.assert_frame_equal(cells,pd.read_csv(ref),rtol=0,atol=1e-8)
    cells.to_csv(output/'panel.csv',index=False,float_format='%.10f',lineterminator='\n')
    pd.DataFrame(flights).to_csv(output/'orbits.csv',index=False,lineterminator='\n')
    if digest(output/'panel.csv')!='5a275c5fa4273df9e8fe560b6c000b420616ab5a57c1ae3de43ce5052593db4a':
        raise ValueError('C5 canonical panel differs')
    report={'counts':counts,'panel_sha256':digest(output/'panel.csv'),'reference_sha256':LOCK,'files':inputs,
      'rows':len(cells),'checked_original_table':ref.exists(),'reference_rebuilt':True,'protocol_sha256':digest(HERE/'protocol.md')}
    (output/'receipts.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(len(cells),report['panel_sha256'])

if __name__=='__main__':
    parser=ArgumentParser()
    parser.add_argument('--data',type=Path,default=HERE/'data')
    parser.add_argument('--out',type=Path,default=HERE/'results')
    args=parser.parse_args()
    make_panel(args.data,args.out)
