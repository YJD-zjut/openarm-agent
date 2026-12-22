"""Scoped unverified backend report; never state confirmation or permission."""
from copy import deepcopy


def enrich(result,report):
    if result.get('status')!='unknown' or not report or not result.get('execution'):
        return result
    if report.get('execution')!=result['execution']:return result
    keys=('execution','received_digest','verification_error','reported_status','reported_first')
    evidence={k:deepcopy(report[k]) for k in keys if k in report}
    return dict(result,unverified_backend_report=dict(
        evidence=evidence,verification='not confirmed',
        scope='Backend report failed acknowledgement verification. It may describe actual motion or contact; do not infer zero motion or treat it as current verified state.',
        stop_confirmed=None,execution_permission=False))
