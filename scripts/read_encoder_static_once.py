"""One 14-read stationary pass on the sealed demux candidate. No retry/motion.

Separate passive watcher must already be running. Local send timestamps are
host submissions; independent raw capture supplies observed request times.
"""
import argparse
import hashlib
import json
from pathlib import Path
import socket
import struct
import time

from watch_encoder_static_candidate import StaticWatch, OBS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--driver-pid', type=int, required=True)
    parser.add_argument('--watcher-pid', type=int, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    assert manifest['purpose']=='encoder_demux_static_candidate'
    assert manifest['library'] in Path(f'/proc/{args.driver_pid}/maps').read_text()
    for item in manifest['sealed_files']:
        assert hashlib.sha256(Path(item['path']).read_bytes()).hexdigest()==item['sha256']
    watcher_cmd = Path(f'/proc/{args.watcher_pid}/cmdline').read_bytes().decode().replace('\0',' ')
    assert 'watch_encoder_static_candidate.py' in watcher_cmd
    args.output_dir.mkdir(exist_ok=False)
    watch = StaticWatch()
    session = OBS.EncoderSession(.1,.1)
    result = dict(completed=False, parameter_reads_sent=0, automatic_retry=False,
                  gain_change=False, motion_trajectory_sent=False,
                  reply_timeout_sec=.1, minimum_request_interval_sec=.5)
    try:
        with (args.output_dir/'raw_can.jsonl').open('x') as raw, socket.socket(socket.PF_CAN,socket.SOCK_RAW,socket.CAN_RAW) as bus:
            bus.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1)
            bus.bind(('can0',)); bus.settimeout(.01)
            def pump():
                try: packet=bus.recv(72)
                except socket.timeout: packet=None
                now=time.monotonic()
                if packet:
                    ident,size=struct.unpack_from('=IB',packet)
                    data=packet[8:8+size]
                    raw.write(json.dumps(dict(t=now,id=ident & 0x1fffffff,data=data.hex(),can_flags=ident & 0xe0000000))+'\n')
                    if ident & 0xe0000000: raise RuntimeError('Unexpected CAN flags/error')
                    watch.feed(ident,data,now); session.feed(ident,data,now)
                session.check_time(now)
                if watch.fault or session.fault: raise RuntimeError(watch.fault or session.fault)
                return now
            began=time.monotonic()
            while time.monotonic()-began<1: pump()
            watch.check_fresh(time.monotonic())
            if watch.fault: raise RuntimeError(watch.fault)
            last_send=0.
            for joint in range(1,8):
                for rid in (80,81):
                    while time.monotonic()-last_send<.5: pump()
                    watch.check_fresh(time.monotonic())
                    if watch.fault: raise RuntimeError(watch.fault)
                    assert Path(f'/proc/{args.watcher_pid}/cmdline').read_bytes().decode().replace('\0',' ')==watcher_cmd
                    request=bytes([joint,0,0x33,rid,0,0,0,0])
                    now=time.monotonic(); session.feed(0x7ff,request,now)
                    if session.fault: raise RuntimeError(session.fault)
                    packet=struct.pack('=IBB2x64s',0x7ff,8,1,request)
                    assert bus.send(packet)==len(packet)
                    last_send=time.monotonic();result['parameter_reads_sent']+=1
                    raw.write(json.dumps(dict(t=last_send,id=0x7ff,data=request.hex(),timestamp_kind='host_send_submission'))+'\n')
                    while session.pending or session.samples[-1]['after'] is None:
                        pump()
            end=time.monotonic()+1
            while time.monotonic()<end: pump()
            watch.check_fresh(time.monotonic())
            if watch.fault: raise RuntimeError(watch.fault)
            result['completed']=session.finish(time.monotonic())['complete']
    except Exception as exc:
        result['fault']=str(exc)
    finally:
        result['association_host_submission']=session.finish(time.monotonic())
        result['stationary_extrema_codes']=watch.extrema
        (args.output_dir/'outcome.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps({k:v for k,v in result.items() if k!='association_host_submission'},indent=2))
    return 0 if result['completed'] else 1


if __name__=='__main__':
    raise SystemExit(main())
