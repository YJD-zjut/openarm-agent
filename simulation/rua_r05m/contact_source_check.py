"""Inspect actual OpenArm method ownership, without constructing a simulator."""
import hashlib
import inspect
import json
import os
from pathlib import Path

from rua_r05m.new_task import NewTask


def main():
    cls = NewTask('R05N02').sim_class
    rows = {}
    for name in ('dispatch', 'arm_contact', 'move', 'step', '_integrate'):
        chain = []
        for parent in cls.__mro__:
            if name not in parent.__dict__:
                continue
            function = parent.__dict__[name]
            file = Path(inspect.getsourcefile(function))
            source, line = inspect.getsourcelines(function)
            chain.append(dict(owner=parent.__module__ + '.' + parent.__name__,
                              file=str(file), line=line,
                              file_sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
                              source=''.join(source)))
        rows[name] = chain
    # The historical red-only backend method must not be mistaken for the
    # current inherited object association. This checks ownership, not physics.
    assert rows['arm_contact'][0]['owner'] == 'rua_g2.body.Bound'
    assert any(row['owner'].startswith('general09.') for row in rows['arm_contact'])
    Path(os.environ['R04_OUTPUT'], 'source.json').write_text(json.dumps(dict(
        mro=[x.__module__ + '.' + x.__name__ for x in cls.__mro__], methods=rows,
        physical_integrations=0, model_calls=0,
        limitation='Method ownership and source only; no reconstruction of runtime permission state.'
    ), indent=2))
    print('Actual method owners recorded; historical red-only base is overridden; zero simulator objects')


if __name__ == '__main__':
    main()
