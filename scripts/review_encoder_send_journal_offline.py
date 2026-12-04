"""Offline request association using successful host sends and independent RX.

Never edits the sealed observer or opens CAN. Missing independent post-feedback
remains a failed measurement, even when request/reply association is recovered.
"""
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('observer', ROOT/'generated/mit_encoder_demux_offline_20261109/observer_demux.py')
observer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(observer)


def associate(received, submitted):
    events = [dict(row, evidence='independent_receive') for row in received]
    seen = set()
    for row in submitted:
        if row.get('timestamp_kind') != 'host_send_submission':
            continue
        payload = bytes.fromhex(row['data'])
        if row['id'] != 0x7ff or len(payload) != 8 or payload[2] != 0x33:
            raise ValueError('Invalid successful-send journal entry')
        key = (payload[0], payload[3])
        if key in seen:
            raise ValueError('Duplicate request journal key')
        seen.add(key)
        events.append(dict(row, evidence='host_send_submission'))
    events.sort(key=lambda r: r['t'])
    session = observer.EncoderSession(.1, .1)
    for row in events:
        # Echo is supplementary evidence, not a second request. For this
        # historical trace no echo exists; reject rather than guess ordering.
        if row['id'] == 0x7ff and row['evidence'] == 'independent_receive':
            raise ValueError('Echo correlation requires explicit handling')
        session.feed(row['id'], bytes.fromhex(row['data']), row['t'])
    report = session.finish(events[-1]['t'])
    report.update(request_time_source='successful host send submission',
                  reply_time_source='independent observer host receive',
                  physical_bus_transmit_time_available=False)
    return report


def main():
    rx_path = ROOT/'logs/encoder_static_independent_20261109_01/raw_can.jsonl'
    tx_path = ROOT/'logs/encoder_static_reads_20261109_01/raw_can.jsonl'
    rx = [json.loads(x) for x in rx_path.open()]
    tx = [json.loads(x) for x in tx_path.open()]
    result = associate(rx, tx)
    assert len(result['samples']) == 1
    assert result['fault'] == 'missing_feedback_after_reply' and not result['complete']
    assert result['samples'][0]['after'] is None
    # A missing request must still fail; do not accept unsolicited replies.
    assert associate(rx, [])['fault'] == 'unexpected_parameter_reply'
    sends = [r for r in tx if r.get('timestamp_kind') == 'host_send_submission']
    wrong = [dict(r, data='0100335100000000') for r in sends]
    assert associate(rx, wrong)['fault'] == 'unexpected_parameter_reply'
    late = [dict(r) for r in rx]
    late[-1]['t'] += .2
    assert associate(late, sends)['fault'] == 'reply_timeout'
    try:
        associate(rx, sends+sends)
    except ValueError:
        pass
    else:
        raise AssertionError('Duplicate request accepted')
    result.update(offline_only=True, hardware_commands_sent=0,
                  checks=['actual_trace', 'missing_send', 'wrong_RID', 'timeout', 'duplicate_send'],
                  source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (rx_path, tx_path)})
    output = ROOT/'results/mit_diagnosis_20261109/encoder_readiness_review/send_journal_offline_review.json'
    with output.open('x') as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('samples','source_sha256')},indent=2))


if __name__ == '__main__':
    main()
