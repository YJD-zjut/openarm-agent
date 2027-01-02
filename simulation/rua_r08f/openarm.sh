#!/bin/bash
# Single isolated simulation. Only explicitly registered GPT runs use a loopback proxy.
set -eu -o pipefail
umask 077
id=$1
revision=$2
feedback=$3
history_mode=${5:-compact}
geometry=${6:-raw}
fixture=${7:-ordinary}
clock=${8:-concurrent}
reader=${9:-low}
workspace=${10:-off}
[[ $workspace =~ ^(off|offer|request|notebook|indexed|duplex|coder|coder-sealed)$ ]]
# Matched decision controls only. No inference, no source lease or state hydration.
if [[ $feedback == drift ]]; then
    [[ $id == R08OF211 && ( $# == 4 || $4 == worker ) ]]
elif [[ $feedback == optical ]]; then
    [[ $id =~ ^R08OF(109|110|111|128|129|130|131|149|15[0-9]|16[0-2])$ && ( $# == 4 || $4 == worker ) ]]
elif [[ $feedback == witness ]]; then
    [[ $id =~ ^R08OF(10[5-8]|11[23]|179|18[0-4]|19[1-9]|200|22[2-9]|23[0179])$ && ( $# == 4 || $4 == worker ) ]]
fi
[[ $reader =~ ^(low|none)$ ]]
[[ $fixture =~ ^(ordinary|north|redirect|redirect_short|redirect_routed|flex_pair|flex_north|recover_pair|wide_pair|framed_pair|redirect_carry|notice_carry|live_carry|live_notice|crossing_short|crossing_long|area_short|area_long|record_long|record_short|preferred_long|preferred_short|aware_record|aware_long|aware_short|level_long|level_short|depth_long|depth_short|offset_long|offset_short|options_long|options_short|span_long|span_short|height_long|height_short|wait_long|wait_short|ramp_long|ramp_short|servo_long|servo_short|notice|shadow|drift|depart|bystander|reframe|fast_depart|moving_pair|still_pair|((delivery|custody|later|latest)-)?(pulse|unrelated|steady))$ ]]
[[ $clock =~ ^(concurrent|defer)$ ]]
extra=(--workspace "$workspace")
if [[ $reader == none ]]; then
    [[ $feedback == visual ]]
    extra+=(--light-visual)
fi
if [[ $clock == defer ]]; then
    [[ $feedback == visual ]]
    extra+=(--defer-visual)
fi
[[ $geometry =~ ^(raw|bound|desk|area|batch|seeded|relative|departure|clearance|inspection|observed)$ ]]
[[ $history_mode =~ ^(compact|archive|series|journal|receipts|vision_window|task_window|current_window|event_window|measured_window|rolling_window|linked_window|table_window|glance|watch|surface|cue|watch_cue)$ ]]
[[ $id =~ ^R08OF[0-9]+$ && $feedback =~ ^(drift|optical|witness|samples|visual|serial|live|off|gpt)$ ]]
network=()
if [[ $feedback == gpt ]];then
    [[ ( $id == R08OF205 && $fixture == ordinary ) ||
       ( $id == R08OF207 && $fixture == redirect ) ||
       ( $id == R08OF208 && $fixture == notice ) ||
       ( $id == R08OF210 && $fixture == redirect_short ) ||
       ( $id == R08OF213 && $fixture == shadow ) ||
       ( $id == R08OF214 && $fixture == drift ) ||
       ( $id == R08OF215 && $fixture == depart ) ||
       ( $id == R08OF216 && $fixture == bystander ) ||
       ( $id == R08OF218 && $fixture == reframe ) ||
       ( $id == R08OF219 && $fixture == fast_depart ) ||
       ( $id == R08OF233 && $fixture == moving_pair ) ||
       ( $id == R08OF234 && $fixture == still_pair ) ||
       ( $id == R08OF236 && $fixture == redirect_routed ) ||
       ( $id == R08OF242 && $fixture == flex_north ) ||
       ( $id == R08OF246 && $fixture == recover_pair ) ||
       ( $id == R08OF247 && $fixture == wide_pair ) ||
       ( $id == R08OF250 && $fixture == framed_pair ) ||
       ( $id == R08OF316 && $fixture == redirect_carry ) ||
       ( $id == R08OF381 && $fixture == span_long ) ]]
    [[ ( ( $id == R08OF316 || $id == R08OF381 ) && $geometry == observed ) ||
       ( $id != R08OF316 && $id != R08OF381 && $geometry == seeded ) ]]
    [[ $history_mode == receipts &&
       $clock == concurrent && $reader == low && $workspace == coder ]]
    [[ $HTTPS_PROXY =~ ^http://(127\.0\.0\.1|localhost):[0-9]+/?$ ]]
    network=(--setenv="HTTPS_PROXY=$HTTPS_PROXY" -p LimitCORE=0)
fi
case "$4" in
  submit)
    test ! -e "runs/r08-jobs/$id"
    test ! -e "runs/$id-launch.log"
    test "$(git rev-parse HEAD)" = "$revision"
    exec systemd-run --user "${network[@]}" --unit="evorua-$id" --working-directory="$PWD" \
         -p StandardOutput=file:"$PWD/runs/$id-launch.log" -p StandardError=inherit \
         --property=IPAddressDeny=any --property=IPAddressAllow=localhost \
         /bin/bash rua_r08f/openarm.sh "$id" "$revision" "$feedback" worker "$history_mode" "$geometry" "$fixture" "$clock" "$reader" "$workspace" ;;
  worker) ;;
  *) exit 2 ;;
esac
exec 9>>../../r02-int/simulation/runs/g2-jobs/writer.lock
flock -n 9
test "$(git rev-parse HEAD)" = "$revision"
git diff --quiet HEAD -- . ../src ../integrations ../deploy/monitor
export R04_OUTPUT="$PWD/runs/r08-jobs/$id" OPENARM_SIM_ROOT="$(realpath ../../..)"
mkdir "$R04_OUTPUT"
cd "$PWD"
echo "$revision" >"$R04_OUTPUT/code"
date -Ins >"$R04_OUTPUT/start"
export EVORUA_HUMBLE_ROOT="$(realpath runs/r08f-deps/root/opt/ros/humble)"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 MUJOCO_GL=egl OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 NO_PROXY=127.0.0.1,localhost
export PYTHONPATH="$PWD/runs/r08f-deps/mj360":.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor:"$OPENARM_SIM_ROOT/env/lib/python3.10/site-packages:$OPENARM_SIM_ROOT/v10/benchmark/lib/python3.10/site-packages"
nvidia-smi --query-gpu=timestamp,memory.used,memory.free,utilization.gpu --format=csv -l 1 9>&- > "$R04_OUTPUT/gpu.csv" &
gpu=$!
finish() {
    local rc=$?
    kill "$gpu" 2>/dev/null || :
    wait "$gpu" 2>/dev/null || :
    echo "$rc" >"$R04_OUTPUT/exit"
    date -Ins >"$R04_OUTPUT/end"
}
trap finish EXIT
if [[ $feedback == gpt ]]; then
    "$OPENARM_SIM_ROOT/env/bin/python" -Bu -m rua_r08f.simulation_gpt "$id" >"$R04_OUTPUT/log" 2>&1
    exit
fi
if [[ $feedback == drift ]]; then
    "$OPENARM_SIM_ROOT/env/bin/python" -Bu -m rua_r08f.drift_probe run >"$R04_OUTPUT/log" 2>&1
    exit
fi
if [[ $feedback == optical ]]; then
    if [[ $id =~ ^R08OF(149|15[0-9]|16[0-2])$ ]]; then
        "$OPENARM_SIM_ROOT/env/bin/python" -Bu -m rua_r08f.scope_probe run "${id#R08OF}" >"$R04_OUTPUT/log" 2>&1
        exit
    fi
    probe=optical_probe
    if [[ $id =~ ^R08OF(12[89]|13[01])$ ]]; then probe=counter_window; fi
    "$OPENARM_SIM_ROOT/env/bin/python" -Bu -m "rua_r08f.$probe" "${id#R08OF}" >"$R04_OUTPUT/log" 2>&1
    exit
fi
if [[ $feedback == witness ]]; then
    if [[ $id == R08OF237 || $id == R08OF239 ]]; then
        "$OPENARM_SIM_ROOT/env/bin/python" -Bu -m rua_r08f.angle_check >"$R04_OUTPUT/log" 2>&1
        exit
    fi
    "$OPENARM_SIM_ROOT/env/bin/python" -Bu -m rua_r08f.withdraw_check run "${id#R08OF}" >"$R04_OUTPUT/log" 2>&1
    exit
fi
"$OPENARM_SIM_ROOT/env/bin/python" -Bu -m rua_r08f openarm -- --local-basalt "$id" --feedback "$feedback" --history "$history_mode" --geometry "$geometry" --fixture "$fixture" "${extra[@]}" >"$R04_OUTPUT/log" 2>&1
