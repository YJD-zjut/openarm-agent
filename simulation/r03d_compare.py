"""Opt-in D29. Serialize model-selected previews on an unchanged physical state."""
from r03d_live_preview import Remember,Body,pins,trial,TASK
from r03b_batch import parse

class Compare(Remember):
    def parse_calls(self,choice,snapshot,*,spatial):
        calls=choice['message'].get('tool_calls') or []
        if len(calls)>1:
            try:
                names={v['function']['name'] for v in calls}
                if 'preview_move' in names and names <= {'preview_move','hand_geometry','hand_relation','surface_point','read_body_state'}:
                    batch=[parse(dict(choice,message=dict(choice['message'],tool_calls=[v])),snapshot,spatial=spatial)[0] for v in calls]
                    if len({v[0] for v in batch})==len(batch):
                        self.read_ids=set()
                        return batch
            except (KeyError,TypeError,ValueError):
                pass
        return super().parse_calls(choice,snapshot,spatial=spatial)

    @property
    def model_tools(self):
        tools=super().model_tools
        for t in tools:
            f=t['function']
            if f['name']=='preview_move':
                f['description']+=(' You can compare multiple poses in one response with separate preview_move calls, optionally alongside hand_geometry, hand_relation, surface_point or read_body_state. '
                    'Peak palm or finger counts above zero indicate observed surface samples inside solid hand geometry on approach, NOT how many points are graspable. '
                    'Aperture counts describe space between fingertips. Zero overlap is not assurance of clearance. Choose whether to execute or revise.')
        return tools

if __name__=='__main__':
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_anchor'))
    try:
        s=Compare(b,'conditional')
        try:trial(s,TASK,s.deadline)
        finally:s.close()
    finally:b.close()
