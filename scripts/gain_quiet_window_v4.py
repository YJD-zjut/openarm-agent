"""J3 gain-only quiet check, evaluated for every received arm feedback frame."""
from collections import deque

STEP = 25. / 65535.

class GainQuietWindow:
    def __init__(self):
        self.samples = {j: deque() for j in range(1, 8)}
        self.over_since = {}
        self.anchor = {}

    def update(self, joint, stamp, q, v):
        if abs(v) > .10:
            raise RuntimeError('Gain quiet hard reported speed exceeded')
        if abs(v) > .05:
            self.over_since.setdefault(joint, stamp)
            if stamp - self.over_since[joint] >= .03 - 1e-9:
                raise RuntimeError('Gain quiet sustained reported speed exceeded')
        else:
            self.over_since.pop(joint, None)
        history = self.samples[joint]
        history.append((stamp, q))
        while len(history) > 1 and history[1][0] < stamp - .10:
            history.popleft()
        values = [item[1] for item in history]
        if max(values) - min(values) > 2 * STEP + 1e-12:
            raise RuntimeError('Gain quiet position window exceeded')
        self.anchor.setdefault(joint, q)
        if joint != 3 and abs(q - self.anchor[joint]) > 3 * STEP + 1e-12:
            raise RuntimeError('Gain quiet anchor drift exceeded')
