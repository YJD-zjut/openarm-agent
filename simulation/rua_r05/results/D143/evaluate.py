import json,sys
from pathlib import Path
from rua_r05.segmented_sweep import evaluate
print(json.dumps(evaluate(Path(__file__).parent,sys.argv[1]),indent=2))
