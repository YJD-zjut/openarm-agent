"""Extract only preregistered rows of known hash-pinned LIBERO files."""
from pathlib import Path
import hashlib
import numpy as np
import torch
lib=next(Path('v10/benchmark/lib').glob('python*/site-packages/libero/libero/init_files/libero_object'))
for key,index,name,digest in [
 ('P',7,'chocolate_pudding','1124189363e76609da182dd92217cd02c41be58e88c42e3949d23ba160da75a5'),
 ('J',36,'orange_juice','35b19ffab1fe08c6457ebd732c37d04b9bc0d22b7ce7de015986092ddddea151')]:
    f=lib/f'pick_up_the_{name}_and_place_it_in_the_basket.pruned_init'
    assert hashlib.sha256(f.read_bytes()).hexdigest()==digest
    np.save(key+'.npy',np.asarray(torch.load(f,weights_only=False))[index])
