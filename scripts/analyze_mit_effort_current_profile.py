"""Decode historical effort with an explicit measured range profile; no CAN I/O."""
import argparse
import hashlib
import json
from pathlib import Path
import analyze_mit_tracking_offline as analysis
from evaluate_mit_fixed_trial import encoding_profile


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture',type=Path)
    p.add_argument('--ranges',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    # The legacy entry point uses historical J3/J4 VMAX=8. Supply the verified
    # VMAX=10 profile explicitly, without changing that sealed legacy source.
    raw=a.ranges.read_bytes()
    analysis.RANGES=encoding_profile(json.loads(raw))
    r=analysis.analyze(a.capture)
    r.update(range_profile_source=str(a.ranges),range_profile_sha256=hashlib.sha256(raw).hexdigest(),
        limitations='Uncalibrated SDK effort, asynchronous latest-command pairing, no proof of physical shaft torque or internal limiting. Encoding profile is supplied evidence, not a fresh register read.')
    serialized=json.dumps(r,indent=2,allow_nan=False)
    with a.output.open('x') as f:f.write(serialized+'\n')
