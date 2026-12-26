"""Use an explicitly selected resident professional backend in the developer probe."""
import os
from pathlib import Path
import sys
from .clip_local_service import Resident
from .professional_pipeline import main

if __name__=='__main__':
    output=Path(os.environ['R04_OUTPUT'])
    with Resident(output/'professional-service',output.name,'cpu') as client:
        main(Path(sys.argv[1]),predictor=client.predict)
