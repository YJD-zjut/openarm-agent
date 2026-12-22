"""Opt-in cross-task experience queries. Conditions are claims, not permissions."""
from copy import deepcopy
from uuid import uuid4
from rua_r05.assets import Assets


class Memory:
    def __init__(self, path):
        self.store = Assets(path)

    def record(self, content, conditions, provenance):
        if not isinstance(conditions,dict):
            raise ValueError('conditions must be an object')
        return self.store.put(uuid4().hex,dict(content=content,conditions=conditions,
            kind='raw experience',verification='unverified'),provenance)

    def query(self, text='', conditions=None):
        if not isinstance(text,str) or conditions is not None and not isinstance(conditions,dict):
            raise ValueError('query text/object required')
        self.store.refresh()
        results=[]
        for row in self.store.records:
            v=row['value']
            if text.casefold() not in str(v['content']).casefold():
                continue
            known=v['conditions']
            comparison={k:('unknown' if k not in known else 'equal' if known[k]==x else 'different')
                        for k,x in (conditions or {}).items()}
            results.append(dict(record=deepcopy(row),condition_comparison=comparison,
                applicability='not established',learning_eligibility='not established'))
        return dict(results=results,authority='historical experience only')
