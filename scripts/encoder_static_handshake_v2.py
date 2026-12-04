"""External two-process reader/observer. No driver restart; explicit --execute required.
Offline integration: --self-test uses local sockets only and never opens CAN.
"""
import argparse, hashlib, json, multiprocessing as mp, select, socket, struct, time
from pathlib import Path
from encoder_read_handshake import Handshake
from watch_encoder_static_candidate import StaticWatch, OBS


def send(sock, message):
    data=json.dumps(message).encode()
    if sock.send(data)!=len(data): raise RuntimeError('Incomplete IPC message')


def receive(sock):
    data=sock.recv(65536)
    if not data: raise RuntimeError('Peer disconnected')
    return json.loads(data)


def observer(ipc, session, directory, simulate=False, joints=tuple(range(1,8))):
    h=Handshake(session); watch=StaticWatch(); latest={}; bus=None
    raw=None; completed=False; fault=None
    try:
        if not simulate:
            raw=(directory/'observer_raw.jsonl').open('x',buffering=1)
            bus=socket.socket(socket.PF_CAN,socket.SOCK_RAW,socket.CAN_RAW)
            bus.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1)
            bus.bind(('can0',)); bus.setblocking(False)
        start=time.monotonic()
        send(ipc,{'kind':'STARTED','session_id':session})
        while time.monotonic()-start<30:
            ready,_,_=select.select([ipc]+([bus] if bus else []),[],[],.005)
            now=time.monotonic()
            if ipc in ready:
                m=receive(ipc)
                if m.get('session_id')!=session: raise RuntimeError('Wrong session')
                if m['kind']=='PREPARE':
                    if simulate: latest[m['joint']]=dict(t=now,state=1,q_code=32737)
                    else:
                        watch.check_fresh(now)
                        if watch.fault: raise RuntimeError(watch.fault)
                    ack=h.prepare(session,m['request_id'],m['joint'],m['rid'],now,latest[m['joint']]);send(ipc,ack)
                elif m['kind']=='SENT':
                    ack=h.submitted(session,m['request_id'],m['success'],m['begin'],m['end'],now)
                    if ack: send(ipc,ack)
                    if simulate:
                        p=h.pending; stamp=time.monotonic()
                        data=bytes([p['joint'],0,0x33,p['rid']])+struct.pack('<f',.25)
                        h.reply(16+p['joint'],data,stamp,stamp)
                        stamp=time.monotonic();ack=h.feedback(p['joint'],1,32737,stamp,stamp)
                        if ack:send(ipc,ack)
                elif m['kind']=='FINISH':
                    if h.pending or len(h.results)!=2*len(joints):raise RuntimeError('Incomplete pass')
                    completed=True;send(ipc,{'kind':'FINISHED','session_id':session});break
                else: raise RuntimeError('Unexpected IPC message')
            if bus and bus in ready:
                packet=bus.recv(72);ident,size=struct.unpack_from('=IB',packet);data=packet[8:8+size];now=time.monotonic()
                raw.write(json.dumps(dict(t=now,id=ident,data=data.hex()))+'\n')
                if ident & 0xe0000000:raise RuntimeError('CAN error/flags')
                watch.feed(ident,data,now)
                kind=OBS.classify_reply(ident,data);ack=None
                if ident==0x7ff:h.echo(ident,data,now)
                elif kind=='parameter':ack=h.reply(ident,data,now,now)
                elif kind=='feedback':
                    j=ident-16; latest[j]=dict(t=now,state=data[0]>>4,q_code=int.from_bytes(data[1:3],'big'))
                    ack=h.feedback(j,latest[j]['state'],latest[j]['q_code'],now,now)
                if ack:send(ipc,ack)
            h.tick(time.monotonic())
            if not simulate and time.monotonic()-start>=.1:
                watch.check_fresh(time.monotonic())
                if watch.fault:raise RuntimeError(watch.fault)
        if not completed:raise RuntimeError('Bounded session expired')
    except Exception as exc:
        fault=str(exc)
        try:send(ipc,{'kind':'FAULT','session_id':session,'fault':fault})
        except OSError:pass
    finally:
        if raw:raw.close()
        if bus:bus.close()
        (directory/'observer_outcome.json').write_text(json.dumps(dict(completed=completed,fault=fault,samples=h.results,simulation=simulate),indent=2))
        ipc.close()


def run(directory,simulate=False,joints=tuple(range(1,8))):
    if not joints or len(set(joints))!=len(joints) or any(j not in range(1,8) for j in joints):
        raise ValueError('Invalid joint selection')
    directory.mkdir(exist_ok=False)
    parent,child=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
    session=directory.name+'-'+str(time.monotonic_ns())
    process=mp.get_context("spawn").Process(target=observer,args=(child,session,directory,simulate,joints));process.start();child.close()
    bus=None;sent=0;fault=None;completed=False
    def wait(kind,request=None):
        if not select.select([parent],[],[],.15)[0]:raise RuntimeError('Independent observer acknowledgement timeout')
        m=receive(parent)
        if m.get('session_id')!=session or m['kind']!=kind or request is not None and m.get('request_id')!=request:
            raise RuntimeError(str(m))
        return m
    try:
        wait('STARTED')
        if not simulate:
            bus=socket.socket(socket.PF_CAN,socket.SOCK_RAW,socket.CAN_RAW)
            bus.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1);bus.bind(('can0',))
            time.sleep(1)
        with (directory/'send_journal.jsonl').open('x',buffering=1) as journal:
            for j in joints:
                for rid in (80,81):
                    request=f'{j}:{rid}'
                    send(parent,dict(kind='PREPARE',session_id=session,request_id=request,joint=j,rid=rid))
                    wait('READY',request)
                    payload=bytes([j,0,0x33,rid,0,0,0,0]);begin=time.monotonic();ok=False
                    try:
                        if bus:
                            packet=struct.pack('=IBB2x64s',0x7ff,8,1,payload)
                            ok=bus.send(packet)==len(packet)
                        else:ok=True
                    finally:
                        end=time.monotonic();m=dict(kind='SENT',session_id=session,request_id=request,success=ok,begin=begin,end=end)
                        journal.write(json.dumps(dict(m,payload=payload.hex(),time_source='host_send_call'))+'\n');send(parent,m)
                    sent+=1;wait('DONE',request)
                    if not simulate:time.sleep(.5)
            send(parent,dict(kind='FINISH',session_id=session));wait('FINISHED');completed=True
    except Exception as exc:fault=str(exc)
    finally:
        parent.close()
        if bus:bus.close()
        process.join(1)
        if process.is_alive():process.terminate();process.join()
        outcome=dict(completed=completed,fault=fault,requests=sent,simulation=simulate,hardware_commands_sent=0 if simulate else sent)
        (directory/'reader_outcome.json').write_text(json.dumps(outcome,indent=2));print(json.dumps(outcome))
    return completed


def main():
    p=argparse.ArgumentParser();p.add_argument('--output-dir',type=Path,required=True);p.add_argument('--self-test',action='store_true');p.add_argument('--execute',action='store_true');p.add_argument('--manifest',type=Path);p.add_argument('--pid',type=int)
    p.add_argument('--joint',type=int,choices=range(1,8),help='Read only this joint; default reads all seven')
    a=p.parse_args()
    if a.self_test==a.execute:p.error('Choose exactly one of --self-test or --execute')
    if a.execute:
        if not a.manifest or not a.pid:p.error('Sealed manifest and live PID required')
        m=json.loads(a.manifest.read_text());assert m['purpose']=='encoder_demux_static_candidate'
        assert m['library'] in Path(f'/proc/{a.pid}/maps').read_text()
        for f in m['sealed_files']:assert hashlib.sha256(Path(f['path']).read_bytes()).hexdigest()==f['sha256']
    raise SystemExit(0 if run(a.output_dir,a.self_test,(a.joint,) if a.joint else tuple(range(1,8))) else 1)
if __name__=='__main__':main()
