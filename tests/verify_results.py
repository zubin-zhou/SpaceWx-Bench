"""Compare local reproduction outputs against the distributed results."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile

def verify(results, extended):
    archive = Path(__file__).resolve().parents[1] / 'analysis' / 'SpaceWx-Paper-Results.zip'
    checked = 0
    with ZipFile(archive) as kit:
        manifest = kit.read('SHA256SUMS').decode().splitlines()
        if {line.split('  ', 1)[1] for line in manifest} != set(kit.namelist()) - {'SHA256SUMS'}:
            raise ValueError('Incomplete archive manifest')
        for row in manifest:
            expected, name = row.split('  ', 1)
            if hashlib.sha256(kit.read(name)).hexdigest() != expected:
                raise ValueError('Archive checksum mismatch: ' + name)
            if name in ('SOURCES.md', 'README.md'):
                continue
            path = results/name
            if name.startswith('warnings/') and not path.is_file():
                path = extended/name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError('Missing or different result: ' + str(path))
            checked += 1
    print(f'{checked} result files match the archive.')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('extended', type=Path)
    args = parser.parse_args()
    verify(args.results, args.extended)
