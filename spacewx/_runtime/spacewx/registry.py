"""Boundary adapter only. Never relabel inputs passed to the frozen kernel."""
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
import json


@dataclass(frozen=True)
class Task:
    key: str
    legacy: str
    physical: str
    parent: str = ''

    def id(self, scheme):
        if scheme not in ('legacy', 'physical'):
            raise ValueError('Specify legacy or physical')
        return getattr(self, scheme)

    def stamp(self, scheme):
        return dict(scheme=scheme, task=self.id(scheme), key=self.key,
                    source_scheme='legacy', source_id=self.legacy)

    def cache_key(self, scheme):
        return scheme + '/' + self.id(scheme) + '/' + self.key


def _build():
    rows = json.loads(Path(__file__).with_name('tasks.json').read_text())
    items = []
    for row in rows:
        replay = row.pop('replay')
        t = Task(**row)
        items.append(t)
        if replay:
            items.append(Task(t.key + '_replay', replay, t.physical + '-R', t.key))
    if len(items) != 10 or len({t.key for t in items}) != 10:
        raise ValueError('Expected ten distinct tasks and replays')
    ds = {f'D{i}' for i in range(1, 8)}
    for ns, suffix in [('legacy', {'R1','R2','R3'}), ('physical', {'D1-R','D2-R','D7-R'})]:
        if {t.id(ns) for t in items if not t.parent} != ds or {
                t.id(ns) for t in items if t.parent} != suffix:
            raise ValueError('Broken task registry')
    return MappingProxyType({t.key: t for t in items})


TASKS = _build()


def resolve(code, *, scheme, key=None, kind=None):
    for t in TASKS.values():
        if t.id(scheme) == code:
            if key is not None and key != t.key:
                raise ValueError('Semantic key disagrees with scheme or ID')
            if kind is not None and kind != ('replay' if t.parent else 'forecast'):
                raise ValueError('Wrong task kind')
            return t
    raise ValueError(f'Unknown {scheme} ID: {code}')


def convert(code, *, source, target):
    return resolve(code, scheme=source).id(target)


def check_stamp(meta):
    if not isinstance(meta, dict) or not {'scheme','task','key'} <= meta.keys():
        raise ValueError('Missing provenance. Use the explicit legacy reader for old data.')
    task = resolve(meta['task'], scheme=meta['scheme'], key=meta['key'])
    if any(meta.get(k) != v for k,v in task.stamp(meta['scheme']).items()):
        raise ValueError('Mismatched source identity')
    return task


def translate_config(name, *, source, target):
    # HF has 13 named configurations. Dst is built locally, never via Parquet.
    for t in TASKS.values():
        suffixes = {'wind_field': ('-2023','-2024','-2025','-2026'),
                    'wind_speed': ('-psp-to-solo-grid','-solo-to-psp-grid'),
                    'dst': ()}.get(t.key, ('',))
        for suffix in suffixes:
            if name == t.id(source) + suffix:
                return t.id(target) + suffix
    raise ValueError('Not an HF configuration')
