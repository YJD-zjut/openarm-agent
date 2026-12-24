"""Unscripted single-object trial; same user request and executable actions as A17."""
import argparse
from study import run
from rua_r05m.simple_framework import SimpleRelocate,build_client
from rua_r06m.space import Space, BodySpace, RadialSpace

class PreviewRelocate(Space, SimpleRelocate):
    snapshot_context=True

class BodyRelocate(BodySpace, SimpleRelocate):
    snapshot_context=True

class RadialRelocate(RadialSpace, SimpleRelocate):
    snapshot_context=True

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('tag')
    p.add_argument('--vlm-port',type=int,required=True)
    p.add_argument('--semantic-port',type=int,required=True)
    p.add_argument('--deployment-file',required=True)
    p.add_argument('--request-journal',required=True)
    feedback=p.add_mutually_exclusive_group()
    feedback.add_argument('--radial-feedback',action='store_true')
    feedback.add_argument('--body-relative-feedback',action='store_true')
    a=p.parse_args()
    driver=BodyRelocate if a.body_relative_feedback else PreviewRelocate
    if a.radial_feedback:
        driver=RadialRelocate
    model=build_client(a.tag,a.vlm_port,a.deployment_file,a.request_journal)
    print(run(a.tag,model=model,experiment=driver(semantic_port=a.semantic_port),effort='low',limit=None))
