"""Isolated Panda. Independent previews of one existing sample, no refresh or motion."""
from r04b_pose_feedback import PoseFeedback
from r03c import protocol

class PreviewSet(PoseFeedback):
    def parse_calls(self,choice,snapshot,*,spatial):
        batch=super().parse_calls(choice,snapshot,spatial=spatial)
        if not (spatial and snapshot and len(batch)>1 and
                all(name=='invalid_batch' and args.get('error')=='unsafe concurrent actions'
                    for _,name,args in batch)):
            return batch
        # No data dependency between new previews and reads of the frozen body.
        names=[c['function']['name'] for c in choice['message']['tool_calls']]
        if 'preview_move' not in names or set(names)-{'preview_move','hand_geometry','read_body_state'}:
            return batch
        parsed=protocol(choice,snapshot,spatial=True,additional_reads=('preview_move',))
        if any(n not in names or (n!='preview_move' and a) for _,n,a in parsed):
            return batch
        return parsed
