"""Optional serial composition of sensor history with existing text reads."""
from r03c import protocol


class ReadJoin:
    def parse_calls(self, choice, snapshot, *, spatial):
        prior = super().parse_calls(choice, snapshot, spatial=spatial)
        if not (spatial and len(prior) > 1 and all(
                n == 'invalid_batch' and a.get('error') == 'unsafe concurrent actions'
                for _, n, a in prior)):
            return prior
        if self.unknown or self.readonly or self.diagnostic or self.log.inflight:
            return prior
        names = {c['function']['name'] for c in choice['message']['tool_calls']}
        if 'sensor_history' not in names or names - {
                'sensor_history', 'experience', 'query_memory', 'read_body_state'}:
            return prior
        if 'query_memory' in names and not self.memory_path:
            return prior
        parsed = protocol(choice, snapshot, spatial=spatial,
                          additional_reads=('experience', 'query_memory', 'sensor_history'))
        if any(cid in self.seen or name not in names or
               (name == 'read_body_state' and args) for cid,name,args in parsed):
            return prior
        return parsed
