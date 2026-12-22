"""Task assets. Persisted values are historical data, never execution permission."""
from copy import deepcopy
import json
import fcntl
import os
from pathlib import Path


class Assets:
    def __init__(self, path):
        self.path = Path(path)
        self.records = []
        self.refresh()

    def decode(self, text):
        rows=[]
        if text and not text.endswith('\n'):
            raise ValueError('incomplete asset journal')
        for line in text.splitlines():
            row=json.loads(line)
            if row['revision']!=len(rows)+1:
                raise ValueError('asset journal sequence')
            rows.append(row)
        return rows

    def refresh(self):
        if not self.path.exists():
            self.records=[]
            return
        with self.path.open('r') as f:
            fcntl.flock(f,fcntl.LOCK_SH)
            self.records=self.decode(f.read())

    def put(self, key, value, provenance):
        if not isinstance(key, str) or not key:
            raise ValueError('nonempty key required')
        # Validate user values before opening or changing the journal.
        row=dict(key=key,value=deepcopy(value),provenance=deepcopy(provenance),
                 authority='historical data only')
        json.dumps(row,allow_nan=False)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.path.open('a+') as f:
            fcntl.flock(f,fcntl.LOCK_EX)
            f.seek(0)
            records=self.decode(f.read())
            row=dict(revision=len(records)+1,**row)
            f.write(json.dumps(row,allow_nan=False)+'\n')
            f.flush()
            os.fsync(f.fileno())
            self.records=records+[row]
        return deepcopy(row)

    def read(self, key=None):
        self.refresh()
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
