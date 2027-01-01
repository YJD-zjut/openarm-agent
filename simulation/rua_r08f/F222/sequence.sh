set -eu -o pipefail
umask 077
test "$(git rev-parse HEAD)" = "$1"
for n in {223..231};do
    id=R08OF$n
    root=runs/r08-jobs/$id
    date -Ins
    echo "$id" "$1" "$PWD"
    bash rua_r08f/openarm.sh "$id" "$1" witness submit
    systemctl --user show "evorua-$id" -p MainPID -p InvocationID -p ControlGroup
    while systemctl --user is-active -q "evorua-$id"; do sleep 1; done
    test -s "$root/exit" && test "$(cat "$root/exit")" = 0 && test -e "$root/end" || exit 2
    /usr/bin/python3 -IB - "$root" "$n" <<'PY'
import json,sys
from pathlib import Path
job=Path(sys.argv[1])
v=json.loads((job/'effects.json').read_bytes())
assert v['tag']==sys.argv[2] and not v['isolated'] and not v.get('interrupted') and v.get('status') in ('stopped','completed')
log=Path('runs')/v['run']/'runtime.jsonl'
a=json.loads(log.read_text().splitlines()[-1])
assert a['event']=='scheduler_closed' and not a['unfinished'] and not a['isolated'] and not a['terminal']
print(v['run'],v['status'],v.get('reason'),v['physical']['block0'].get('pad_contact_steps_from_vertical'),flush=True)
PY
done
echo done
