"""Linux passive CAN receive timestamp diagnostic. Never sends a CAN frame."""
import argparse,json,socket,struct,time,sys
from pathlib import Path
# Linux asm-generic/socket.h: new ABI uses two signed int64 timespec fields.
TIMESTAMPNS_NEW=64
RXQ_OVFL=40

def ancillary_timestamp(ancillary,flags):
    if flags & (socket.MSG_CTRUNC|socket.MSG_TRUNC):raise ValueError('Truncated CAN message or ancillary data')
    stamps=[data for level,kind,data in ancillary if level==socket.SOL_SOCKET and kind==TIMESTAMPNS_NEW]
    if len(stamps)!=1 or len(stamps[0])!=16:raise ValueError('Missing, duplicate or malformed kernel timestamp')
    sec,nsec=struct.unpack('=qq',stamps[0])
    if sec<=0 or not 0<=nsec<1_000_000_000:raise ValueError('Invalid kernel timespec')
    drops=[struct.unpack('=I',data)[0] for level,kind,data in ancillary if level==socket.SOL_SOCKET and kind==RXQ_OVFL and len(data)==4]
    return sec*1_000_000_000+nsec,max(drops,default=0)

def self_test():
    good=[(socket.SOL_SOCKET,TIMESTAMPNS_NEW,struct.pack('=qq',123,456))]
    assert ancillary_timestamp(good,0)==(123000000456,0)
    assert ancillary_timestamp(good+[(socket.SOL_SOCKET,RXQ_OVFL,struct.pack('=I',7))],0)==(123000000456,7)
    for args in [([],0),(good*2,0),(good,socket.MSG_CTRUNC),(good,socket.MSG_TRUNC),([(socket.SOL_SOCKET,TIMESTAMPNS_NEW,b'x')],0),([(socket.SOL_SOCKET,TIMESTAMPNS_NEW,struct.pack('=qq',123,10**9))],0)]:
        try:ancillary_timestamp(*args)
        except ValueError:pass
        else:raise AssertionError('Malformed ancillary data accepted')
    print('PASS: new-ABI timestamp, overflow, missing/duplicate/malformed/truncated rejection')

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--self-test',action='store_true');ap.add_argument('--bus',choices=['can0','can1'],default='can1');ap.add_argument('--duration',type=float,default=20);ap.add_argument('--output',type=Path);a=ap.parse_args()
    if a.self_test:self_test();return
    assert sys.platform.startswith('linux') and 0<a.duration<=30 and a.output and not a.output.exists()
    rows=[];error=None;start=time.monotonic();startwall=time.time_ns()
    try:
        with socket.socket(socket.PF_CAN,socket.SOCK_RAW,socket.CAN_RAW) as bus:
            bus.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1);bus.setsockopt(socket.SOL_SOCKET,TIMESTAMPNS_NEW,1);bus.setsockopt(socket.SOL_SOCKET,RXQ_OVFL,1);bus.bind((a.bus,));bus.settimeout(.1)
            while time.monotonic()-start<a.duration:
                try:packet,anc,flags,address=bus.recvmsg(72,socket.CMSG_SPACE(16)+socket.CMSG_SPACE(4))
                except socket.timeout:continue
                host=time.monotonic_ns();wall=time.time_ns();kernel,drops=ancillary_timestamp(anc,flags);ident,size=struct.unpack_from('=IB',packet);assert size<=64 and len(packet)>=8+size
                rows.append({'host_monotonic_ns':host,'host_wall_ns':wall,'kernel_realtime_ns':kernel,'rxq_drop_count':drops,'id':ident&0x1fffffff,'can_flags':ident&0xe0000000,'data':packet[8:8+size].hex()})
    except Exception as e:error=repr(e)
    end=time.monotonic();endwall=time.time_ns()
    # Write only after capture, avoiding synchronous per-frame file flush in receiver.
    with a.output.open('x') as f:
        for row in rows:f.write(json.dumps(row)+'\n')
    report={'passive_only':True,'CAN_sends':0,'bus':a.bus,'frames':len(rows),'duration_sec':end-start,'fault':error,'kernel_timestamp_source':'Linux SO_TIMESTAMPNS_NEW software RX timestamp, realtime clock; not hardware bus timestamp','start_wall_ns':startwall,'end_wall_ns':endwall,'no_motion_or_gain_changes':True,'raw_write_after_capture':True}
    a.output.with_suffix('.metadata.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
    if error or not rows:raise SystemExit(1)
if __name__=='__main__':main()
