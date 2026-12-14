"""Capture only. Label files are for offline audit."""
from capture14 import scene
from pathlib import Path
import random
def schedule():
    rng=random.Random(1731)
    for j in range(8):
        swaps=[0,1]
        rng.shuffle(swaps)
        for k,s in enumerate(swaps):
            yield 1700+2*j+k, 1720+j, s, 10 if j<4 else 33
if __name__=="__main__":
    for i,seed,s,o in schedule():
        f=Path('runs/cross14')/str(i)
        assert not f.exists()
        scene(f,seed,s,offset=o)
        print(i,flush=True)
