from pathlib import Path
import zipfile,hashlib,os,json,sys,subprocess as sp
def sha(x):return hashlib.sha256(x.read_bytes()).hexdigest()
out=Path(os.environ['DEST']);out.mkdir(exist_ok=True,parents=True)
kit=Path(os.environ['REP'])/'kits/SpaceWx-Bench-Compare.zip'
bundle=out/'SpaceWx-Bench-Start.zip'
log=json.loads(Path('community.json').read_bytes())
assert sha(kit)==log['totals']['kit'] and sha(Path('start.py'))==log['totals']['launcher']
with zipfile.ZipFile(kit) as z,zipfile.ZipFile(bundle,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as to:
 for name in z.namelist():to.writestr(name,z.read(name))
 to.write('start.py');to.write('START-HERE.md');to.writestr('example.py',z.read('experiments/value/entry.py'))
folder=Path('bundle-check')
assert not folder.exists()
with zipfile.ZipFile(bundle) as z:
 assert z.testzip() is None and len(set(z.namelist()))==len(z.namelist())
 z.extractall(folder)
for line in (folder/'SHA256SUMS').read_text().splitlines():
 h,f=line.split(maxsplit=1);assert sha(folder/f)==h
sp.run([sys.executable,'-B','start.py','--out','first'],cwd=folder,check=True)
assert sha(folder/'first/scores.csv')==sha(Path('starter/quick/scores.csv'))
print(sha(bundle))
