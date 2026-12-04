#!/usr/bin/env python3
"""Read-only DM parameter queries; refuses to coexist with a hardware driver."""
import argparse
import json
import math
from pathlib import Path
import socket
import struct
import subprocess
import time

PARAMETERS = {10: ("CTRL_MODE", 1), 21: ("PMAX", 12.5),
              22: ("VMAX", None), 23: ("TMAX", None)}
# SDK register names only; unverified units are not operating-limit diagnoses.
J6_DIAGNOSTICS = {
    15: ("SN", None), 20: ("Gr", None), 30: ("GREF", None),
    1: ("KT_Value", None), 3: ("OC_Value", None),
    6: ("MAX_SPD", None), 9: ("TIMEOUT", None),
    13: ("hw_ver", None), 14: ("sw_ver", None),
    24: ("I_BW", None), 25: ("KP_ASR", None), 26: ("KI_ASR", None),
    27: ("KP_APR", None), 28: ("KI_APR", None),
    33: ("IQ_c1", None), 36: ("sub_ver", None),
}
# Mirrors the current SDK/hardware type table, not identified physical models.
EXPECTED = {1: (45.,54.), 2: (45.,54.), 3: (10.,28.), 4: (10.,28.),
            5: (30.,10.), 6: (30.,10.), 7: (30.,10.), 8: (30.,10.)}


def parameter_query(motor, rid, *, j6_diagnostics=False):
    allowed = rid in PARAMETERS or (j6_diagnostics and rid in J6_DIAGNOSTICS)
    if motor not in EXPECTED or not allowed:
        raise ValueError("Only allowlisted motor parameter reads are permitted")
    return bytes((motor,0,0x33,rid,0,0,0,0))


def decode_parameter(data,motor,rid):
    if (len(data)!=8 or int.from_bytes(data[:2],"little")!=motor
            or data[2]!=0x33 or data[3]!=rid):
        return None
    integer = 7 <= rid <= 10 or 13 <= rid <= 16 or 35 <= rid <= 36
    value=struct.unpack("<I" if integer else "<f",data[4:])[0]
    if not math.isfinite(value):
        raise ValueError("Nonfinite motor parameter")
    return value


def require_driver_stopped():
    result=subprocess.run(["pgrep","-f",r"^/opt/ros/[^/]+/lib/controller_manager/ros2_control_node( |$)"],
                          capture_output=True)
    if result.returncode!=1:
        raise RuntimeError("Hardware driver must be stopped for raw parameter reads")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interface",choices=("can0","can1"),default="can0")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--all-joint-diagnostics", dest="j6_diagnostics", action="store_true",
                        help="Read seven known arm motors, allowlisted registers only; no writes")
    args=parser.parse_args()
    if args.output.exists():parser.error("Choose a new output path")
    require_driver_stopped()
    report={"mode":"parameter_queries_only","interface":args.interface,
            "expected_source":"current v10 SDK motor-type constants; not physical motor identification",
            "motors":{},"all_match":False}
    parameters = dict(PARAMETERS)
    motors = range(1,8)
    if args.j6_diagnostics:
        parameters.update(J6_DIAGNOSTICS)
        report['diagnostic_note'] = 'Seven-joint read-only audit. Register values are not physical model identity or verified output limits; no motor writes/enable/zero/save commands.'
    with socket.socket(socket.AF_CAN,socket.SOCK_RAW,socket.CAN_RAW) as sock:
        sock.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1)
        sock.bind((args.interface,))
        sock.settimeout(.03)
        for motor in motors:
            records={}
            for rid,(name,expected) in parameters.items():
                if rid==22:expected=EXPECTED[motor][0]
                if rid==23:expected=EXPECTED[motor][1]
                request=parameter_query(motor,rid,j6_diagnostics=args.j6_diagnostics)
                record={"expected":expected,"query_hex":request.hex(),"value":None,
                        "response_hex":None,"match":False}
                for attempt in range(2):
                    require_driver_stopped()
                    # Only one 0x33 parameter-read request, never a motor command.
                    sock.send(struct.pack("=IBB2x64s",0x7ff,8,1,request))
                    deadline=time.monotonic()+.3
                    while time.monotonic()<deadline:
                        try:frame=sock.recv(72)
                        except socket.timeout:continue
                        can_id=struct.unpack_from("=I",frame)[0]&0x1fffffff
                        if can_id!=motor+0x10 or frame[4]!=8:continue
                        data=frame[8:16]
                        value=decode_parameter(data,motor,rid)
                        if value is None:continue
                        record.update(value=value,response_hex=data.hex(),attempt=attempt+1,
                                      host_monotonic=time.monotonic(),
                                      match=(math.isclose(value,expected,rel_tol=1e-5,abs_tol=1e-5)
                                             if expected is not None else None))
                        break
                    if record["value"] is not None:break
                records[name]=record
            report["motors"][str(motor)]=records
            print(f"motor{motor}: "+", ".join(f"{name}={value['value']} expected={value['expected']}"
                  for name,value in records.items()),flush=True)
    report['all_replied'] = all(record['value'] is not None for motor in report['motors'].values() for record in motor.values())
    report["diagnostic_semantics_verified"]=False
    report["all_match"]=all(record["match"] for motor in report["motors"].values() for record in motor.values()
                             if record['expected'] is not None) and report['all_replied']
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("x") as file:json.dump(report,file,indent=2)
    print("ALL_ENCODING_PARAMETERS_MATCH" if report["all_match"] else "MISMATCH_OR_MISSING_REPLY; no settings changed",flush=True)
    return 0 if report["all_match"] else 2


if __name__=="__main__":
    raise SystemExit(main())
