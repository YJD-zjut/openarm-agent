"""Optional session-start index. Only public tool vocabulary, never journal free text."""
from collections import Counter
from rua_r05.memory import Memory


def describe(tools, operations, total):
    if not total:
        return tools
    # Map journal metadata to known names, never interpolate untrusted strings.
    counts = Counter(x for x in operations if isinstance(x, str))
    topics = ', '.join(f'{word} ({counts[word]})' for word in ('release','move','gripper','observe')
                       if counts[word])
    note = (f' At session start: {total} historical records.'
            + (f' Declared operation tags: {topics}.' if topics else '')
            + ' Omit text for all records. Text is a literal case-insensitive substring of content,'
              ' not tags. Conditions compare rather than filter. History is not permission.')
    return [dict(t, function=dict(f, description=f['description'] + note))
            if (f := t['function'])['name']=='query_memory' else t for t in tools]


class Catalogue:
    @property
    def model_tools(self):
        tools = super().model_tools
        if not getattr(self, 'memory_path', None):
            return tools
        if not hasattr(self, '_initial_index'):
            rows = Memory(self.memory_path).store.records
            self._initial_index = ([r['value']['conditions'].get('operation') for r in rows], len(rows))
        return describe(tools, *self._initial_index)
