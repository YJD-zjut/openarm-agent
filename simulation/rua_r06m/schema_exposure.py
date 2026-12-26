"""Exercise actual study.run tools_for path without constructing any simulator."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace
from jsonschema import Draft202012Validator
from .autonomous import PreviewRelocate
from .local_regions import LocalRegions


def main():
    old=PreviewRelocate(semantic_port=19156);new=LocalRegions(semantic_port=19156)
    before=old.setup()[1];candidate=new.setup()[1];original=deepcopy(candidate)
    results=[]
    for n in (0,1,7):
        sim=SimpleNamespace(ops=[object() for _ in range(n)])
        baseline=old.tools_for(sim,before)
        exposed=new.tools_for(sim,candidate)
        again=new.tools_for(sim,exposed)
        assert exposed==again and candidate==original
        names={r['function']['name']:r for r in exposed}
        assert len(names)==len(exposed)
        assert {r['function']['name']:r for r in baseline}=={r['function']['name']:names[r['function']['name']] for r in baseline}
        assert {'segment_evidence','read_semantic_regions'}<=names.keys()
        assert not {'segment_evidence','read_semantic_regions'}&set(new.writes)
        for tool in exposed:Draft202012Validator.check_schema(tool['function']['parameters'])
        results.append(dict(synthetic_prior_operations=n,baseline=len(baseline),exposed=len(exposed),
                            prior_tools_same=True,optional_reads_present=True,repeated_projection_same=True))
    (Path(os.environ['R04_OUTPUT'])/'result.json').write_text(json.dumps(dict(cases=results,
        scope='Actual tools_for called by study.run on synthetic operation counts. No simulator, model request or model-visible delivery.'),indent=2))
    print(results)


if __name__=='__main__':main()
