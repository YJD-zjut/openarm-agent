"""ROS-independent recording finalizer. Persist evidence before ROS cleanup."""
import json


def save_recording(output, watch, fault, side):
    with (output / 'raw_can.jsonl').open('x') as stream:
        for row in watch.rows:
            stream.write(json.dumps(row) + '\n')
    (output / 'outcome.json').write_text(json.dumps({
        'fault': fault, 'frames': watch.count, 'CAN_sends': 0,
        'side': side, 'review_events': watch.events,
    }, indent=2) + '\n')


def finish_guard(output, watch, fault, side, bus, publish_stop, cleanup):
    # A ROS context may already be invalid after SIGINT. It must never prevent
    # the independent raw recording from being persisted.
    try:
        save_recording(output, watch, fault, side)
    finally:
        bus.close()
    errors = []
    for action in (publish_stop, cleanup):
        try:
            action()
        except Exception as error:
            errors.append(repr(error))
    (output / 'cleanup.json').write_text(json.dumps({'errors': errors}, indent=2) + '\n')
