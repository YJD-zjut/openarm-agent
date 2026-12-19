"""Separate serial simulation profile. No grading input or retry."""
from rua_f.context import Context, infer, run


class Open(Context):
    open_cognition = True
    profile = 'openarm-g-native'
    policy_budget = 'open decisions, processor input plus remaining deployment context, see response capacity'
    writes = {'execute_robot_action', 'execute_grasp_attempt', 'place_on_support'}
    system = Context.system.replace('这是12次回复的实验（含终答），每次输出上限512 token。',
                                    '每轮可调用工具或直接终答。')

    def setup(self):
        cfg, tools, task, _ = super().setup()
        self.ids = set()
        return cfg, tools, task, None

    def call(self, s, n, a, ev):
        before = len(s.ops)
        try:
            return super().call(s, n, a, ev)
        except ValueError as error:
            if n in self.writes and not s.locked and len(s.ops)==before and str(error)=='stale_snapshot':
                return dict(dispatched=False, error=str(error))
            raise

    def failure(self, out):
        if not isinstance(out,dict):
            return 'invalid_response'
        if out.get('profile') != self.profile:
            return 'profile_mismatch'
        if out.get('error'):
            return out['error'] if out['error'] in (
                'context_limit', 'generation_truncated', 'format_error',
                'service_exception', 'configuration_error') else 'service_error'
        try:
            u = out['usage']
            p, c, n, cap = (u['prompt_tokens'], u['completion_tokens'],
                            u['total_tokens'], out['capacity'])
            if not all(type(i) is int and i > 0 for i in (p,c,n,cap)) or p+c != n or n > cap:
                return 'accounting_error'
            choice, = out['choices']
            calls = choice['message'].get('tool_calls') or []
            if choice['finish_reason'] != ('tool_calls' if calls else 'stop'):
                return 'invalid_finish'
            for call in calls:
                key = call['id']
                if not isinstance(key,str) or not key or key in self.ids:
                    return 'invalid_identity'
                self.ids.add(key)
        except (KeyError, TypeError, ValueError, AttributeError):
            return 'invalid_response'

    @staticmethod
    def unknown(result):
        return (result.get('execution_unknown') or result.get('status') in
                ('unknown','execution_unknown','in_flight'))


def execute(tag, case, goal):
    return run(tag, model=infer, experiment=Open(case, goal), limit=None)
