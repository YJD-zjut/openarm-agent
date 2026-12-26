"""Local cross-check of e474558e against already-held original evidence.

Running the peer's checker is not a peer acceptance signature for our code.
No inference, dynamics, controller modification or restored unknown execution.
"""
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import unittest

from .release_sequence import OUT


def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def main():
    root=OUT.parents[1]/'R05M-sources/e474558e/simulation/rua_r06'
    edge=load(root/'review_release_edges.py','frozen_peer_release_edges')
    archived=json.loads((root/'review_release_edges.json').read_bytes())
    source=OUT.parents[1]/'R05M-sources'
    actual={str(n):edge.inspect(source/f'R06S{n:03d}') for n in (12,13)}
    for n,data in actual.items():assert data==archived['rua_r06/results/R06S'+n.zfill(3)]
    independent=json.loads((OUT.parent/'I01-R06HOME1/result.json').read_bytes())['releases']
    for n,data in actual.items():
        final=data[-1];own=independent[n]
        assert final['status']==own['receipt']['status']=='unknown'
        before,first,after=final['first_fault_context']
        assert first['sample']==own['first_error']['index']
        assert first['sides']==own['first_error']['finger_sides']
        assert first['table']==bool(own['first_error']['table_links'])
        assert not first['table']
        if n=='13':
            assert before['sides']==[0,1] and not before['table'] and first['sides']==[0]
            assert final['later_table_sample_untrusted']['seconds']==round(own['later_table_s'],6)
        else:
            assert before['table'] and first['sides']==[0,1]
            assert final['later_table_sample_untrusted'] is None
    tests=load(root/'test_release_edges.py','frozen_peer_release_tests')
    outcome=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromModule(tests))
    assert outcome.wasSuccessful()
    region=load(root/'review_regions_archive.py','frozen_peer_regions_review')
    region.review(str(Path.home()/'evorua-management'))
    report=dict(source='e474558e',peer_helper_vs_frozen_json=True,peer_helper_vs_monitor_original=True,
        peer_fixture_tests=outcome.testsRun,complete_peer_region_archive_check=True,edge_results=actual,
        sources_sha256={p.name:sha256(p.read_bytes()).hexdigest() for p in root.iterdir() if p.is_file()},
        limitations=['Peer tests are fixture assertions; original cross-check recorded separately.',
                     'One predecessor assertion uses not(table and bilateral), weaker than explicitly checking bilateral without table.',
                     'Local invocation of peer checker is not peer authorship or independent acceptance of Monitor changes.',
                     'No new physical stop, controller accuracy, supervision eligibility or causal model conclusion.'])
    (OUT/'result.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    print('matched raw release data, peer fixture checks and full semantic archive',flush=True)


if __name__=='__main__':main()
