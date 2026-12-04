"""Pure calculation for the first two seconds of a reviewed 12-second path."""


def target(start, end, elapsed_sec):
    if len(start) != 7 or len(end) != 7 or not 0 <= elapsed_sec <= 2:
        raise ValueError('Only the first two seconds of a seven-joint path are allowed')
    f = elapsed_sec / 12.0
    smooth = 10 * f**3 - 15 * f**4 + 6 * f**5
    return [a + smooth * (b - a) for a, b in zip(start, end)]


def full_segment_target(start, end, elapsed_sec):
    if len(start) != 7 or len(end) != 7 or not 0 <= elapsed_sec <= 12:
        raise ValueError('Only the reviewed 12-second seven-joint segment is allowed')
    f = elapsed_sec / 12.0
    smooth = 10 * f**3 - 15 * f**4 + 6 * f**5
    return [a + smooth * (b - a) for a, b in zip(start, end)]


def second_segment_target(start, end, elapsed_sec):
    if len(start) != 7 or len(end) != 7 or not 0 <= elapsed_sec <= 14:
        raise ValueError('Only the reviewed 14-second seven-joint segment is allowed')
    f = elapsed_sec / 14.0
    smooth = 10 * f**3 - 15 * f**4 + 6 * f**5
    return [a + smooth * (b - a) for a, b in zip(start, end)]
