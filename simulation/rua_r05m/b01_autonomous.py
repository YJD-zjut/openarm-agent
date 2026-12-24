"""Unscripted single-object trial; same user request and executable actions as A17."""
import argparse
from study import run
from rua_r05m.simple_framework import SimpleRelocate,build_client
from rua_r05m.placement_preview import PlacementPreview

class PreviewRelocate(PlacementPreview, SimpleRelocate):
    pass

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('tag')
    p.add_argument('--vlm-port',type=int,required=True)
    p.add_argument('--semantic-port',type=int,required=True)
    p.add_argument('--deployment-file',required=True)
    p.add_argument('--request-journal',required=True)
    a=p.parse_args()
    model=build_client(a.tag,a.vlm_port,a.deployment_file,a.request_journal)
    print(run(a.tag,model=model,experiment=PreviewRelocate(semantic_port=a.semantic_port),effort='low',limit=None))
