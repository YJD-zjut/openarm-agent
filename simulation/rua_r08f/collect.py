"""Use the actual local Basalt collector and its dependencies outside the simulation venv."""
import json, sys
from pathlib import Path

if __name__ == '__main__':
    sys.path.insert(0,str(Path.home()/'openarm_agent/openarm-rua-local/runtime/basalt'))
    from serve.api.openai import openai_collect
    json.dump(openai_collect(json.load(sys.stdin)),sys.stdout,allow_nan=False)
