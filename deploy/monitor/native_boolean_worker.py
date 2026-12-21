"""Adapter around unchanged frozen worker. No model, template or policy modification."""
import importlib.util,os,sys
from pathlib import Path
from native_boolean import normalize
path=Path(os.environ['RUA_FROZEN_NATIVE_WORKER']);sys.path.insert(0,str(path.parent))
spec=importlib.util.spec_from_file_location('frozen_native',path);native=importlib.util.module_from_spec(spec);spec.loader.exec_module(native)
original=native.parse
if os.environ.get('RUA_ARGUMENT_FEEDBACK') == '1':
    from native_feedback import parse_for_feedback
    native.parse=lambda text,tools:parse_for_feedback(original,normalize(text,tools),tools)
else:
    native.parse=lambda text,tools:original(normalize(text,tools),tools)
if __name__=='__main__':native.main(Path(sys.argv[1]),sys.argv[2])
