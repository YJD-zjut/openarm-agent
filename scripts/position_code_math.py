"""Pure position-code arithmetic for the current +/-12.5 rad MIT profile."""
import math


def intended_position_code(position):
    if not math.isfinite(position) or not -12.5 <= position <= 12.5:
        raise ValueError("Position outside reviewed MIT range")
    scaled = (position + 12.5) / 25. * 65535
    nearest = round(scaled)
    # Preserve an already decoded integer reference despite floating roundoff.
    return nearest if abs(scaled - nearest) < 1e-9 else int(scaled)


def stable_position_command(position):
    code = intended_position_code(position)
    return min((code + .5) * 25. / 65535 - 12.5, 12.5)
