"""Check hour alignment in the five short Wind leap-year COHO files.

The COHO hourly magnitude of the mean vector and the MFI mean magnitude
are related but not identical. This diagnostic tests timing only and never
replaces the native MFI targets. Compare the recorded alignment to a shift
of one day either way, before and after February 29. Only valid pairs enter.
"""
import argparse
import csv
from datetime import datetime,timedelta
from pathlib import Path

import numpy as np


def timing(folder,year):
    start = datetime(year,1,1)
    hour = timedelta(hours=1)
    n = (datetime(year+1,1,1)-start)//hour
    raw = (folder/f"wind_merged_hr{year}.txt").read_bytes().splitlines()
    if not (n==8784 and len(raw)==8760):
        raise ValueError("Unexpected leap-year archive")
    coho = np.full(n,np.nan)
    for j,line in enumerate(raw):
        x = line.split()
        if list(map(int,x[:3]))!=[year,1+j//24,j%24]:
            raise ValueError("COHO calendar mismatch")
        b = float(x[9])
        if 0<=b<9999.99:
            coho[j] = b
    mfi = np.full(n,np.nan)
    for month in range(1,13):
        for line in (folder/f"{year}{month:02}_wind_mag_1hour.asc").read_bytes().splitlines():
            x = line.split()
            try:
                d = datetime(*map(int,x[:5]))
            except ValueError:
                continue
            if d.year!=year or d.month!=month:
                continue
            mag = float(x[10])
            if float(x[15])>0 and mag>=0:
                mfi[(d-start)//hour] = mag
    k0 = (datetime(year,2,29)-start)//hour
    k1 = (datetime(year,3,1)-start)//hour
    result = []
    for tag,idx in (("Jan_Feb28",np.arange(24,k0)),("Mar_Dec30",np.arange(k1,n-24))):
        # Hold the set fixed across the three candidate shifts.
        x = np.stack([coho[idx],mfi[idx-24],mfi[idx],mfi[idx+24]],axis=1)
        x = x[np.isfinite(x).all(axis=1)]
        if len(x)<500:
            raise ValueError(f"Too few common clock pairs for {year} {tag}")
        corr = np.corrcoef(x.T)[0,1:]
        diff = np.median(np.abs(x[:,:1]-x[:,1:]),axis=0)
        if not (corr[1]>.7 and np.argmax(corr)==1 and np.argmin(diff)==1):
            raise ValueError(f"Check the year clock for {year} {tag}: {corr}, {diff}")
        result.append(dict(year=year,period=tag,compared_hours=len(x),last_recorded_day=365,
                           corr_previous=corr[0],corr_same=corr[1],corr_next=corr[2],
                           median_abs_previous=diff[0],median_abs_same=diff[1],median_abs_next=diff[2]))
    return result


def check(old,recent):
    return [r for y in (2008,2012,2016,2020,2024)
            for r in timing(old if y==2008 else recent,y)]


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("old","recent","out"):
        p.add_argument("--"+key,type=Path,required=True)
    args = p.parse_args()
    result = check(args.old,args.recent)
    with args.out.open("x",encoding="utf8",newline="") as f:
        w = csv.DictWriter(f,list(result[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(result)
    print("Ten timing comparisons passed.")
