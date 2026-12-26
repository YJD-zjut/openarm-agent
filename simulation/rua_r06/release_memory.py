"""Seed a fresh isolated R06 journal with non-prescriptive developer observations."""
from pathlib import Path
from rua_r05.memory import Memory


def seed(path):
    path = Path(path)
    path.touch(exist_ok=False)
    journal = Memory(path)
    for runs, conditions, observations in [
        ('S022/D012/D013', 15, 'unknown, finished, finished'),
        ('S020/D010/D011', 12, 'unknown, unknown, finished'),
    ]:
        journal.record(
            'Historical release observations from separate simulation instances. '
            'Within this series the pre-open trace matched. Open receipts for '
            'pose tracking + hand_or_table, zero_increment + hand_or_table, '
            'zero_increment + supported_open respectively: '+observations+
            '. Unknown does not establish a drop. Segment completion does not '
            'establish stability. Present applicability is unknown.',
            dict(operation='release', drive_steps=conditions, dispatch_table=True),
            dict(source='developer matched contrasts with autonomous original',
                 series=runs, authority='historical observations only'))


if __name__=='__main__':
    import sys
    seed(sys.argv[1])
