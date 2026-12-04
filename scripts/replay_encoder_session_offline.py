"""Analyze captured CAN frames only; cannot open a bus or send commands."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('encoder_observer', ROOT / 'generated/mit_encoder_demux_offline_20261109/observer_demux.py')
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--reply-timeout', type=float, required=True)
    parser.add_argument('--feedback-age', type=float, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('New output required')
    session = MODULE.EncoderSession(args.reply_timeout, args.feedback_age)
    last = 0.
    for line in args.input.open():
        row = json.loads(line)
        last = float(row['t'])
        session.feed(row['id'], bytes.fromhex(row['data']), last)
    report = session.finish(last)
    report.update(offline_only=True, hardware_commands_sent=0,
                  limitation='Association only; does not certify stationarity, gains, freshness gates, physical units or accuracy.')
    with args.output.open('x') as stream:
        json.dump(report, stream, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k != 'samples'}, indent=2))


if __name__ == '__main__':
    main()
