"""Pitch contrasts from real measured same-mask bounds on the R04-A layout."""
import sys
from rua_g2.witness import witness
if __name__=='__main__':
    witness('footprint',tilt_rad=float(sys.argv[1]),neighbor=bool(int(sys.argv[2])))
