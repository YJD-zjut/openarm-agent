"""Compare offline reference outputs only after an independent pass."""
from .suffix_review import compare,out,pack
import json
for tag in ('R06S001','R06S002'):
    independent=json.loads((out.parent/'I01-R06TAIL12'/(tag+'.json')).read_bytes())
    compare(tag,pack/tag/independent['run'])
