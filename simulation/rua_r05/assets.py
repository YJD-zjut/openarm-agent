"""Task assets. Persisted values are historical data, never execution permission."""
from copy import deepcopy
import json
from pathlib import Path


class Assets:
    def __init__(self, path):
        self.path = Path(path)
        self.records = []
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                row = json.loads(line)
                if row['revision'] != len(self.records) + 1:
                    raise ValueError('asset journal sequence')
                self.records.append(row)

    def put(self, key, value, provenance):
        if not isinstance(key, str) or not key:
            raise ValueError('nonempty key required')
        row = dict(revision=len(self.records) + 1, key=key, value=deepcopy(value),
                   provenance=deepcopy(provenance), authority='historical data only')
        wire = json.dumps(row, allow_nan=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open('a') as f:
            f.write(wire + '\n')
            f.flush()
        self.records.append(json.loads(wire))
        return deepcopy(self.records[-1])

    def read(self, key=None):
        if key is None:
            latest = {}
            for row in self.records:
                latest[row['key']] = row['revision']
            return dict(keys=latest, authority='historical data only')
        rows = [deepcopy(r) for r in self.records if r['key'] == key]
        if not rows:
            raise ValueError('unknown asset key')
        return dict(current=rows[-1], revisions=[r['revision'] for r in rows],
                    authority='historical data only')
