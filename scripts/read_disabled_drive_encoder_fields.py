"""Bounded7motor 0x33 reads of SDK RO fields80/81; no enable/write/zero."""
import json,socket,struct,time
from pathlib import Path
from read_motor_encoding_parameters import require_driver_stopped,decode_parameter

def main():
    out=Path('results/mit_diagnosis_20261109/seven_joint_encoder_registers.json');assert not out.exists();require_driver_stopped();report={'read_only':True,'field_names_source':'SDK RID names only; firmware semantics require confirmation','motors':{}}
    with socket.socket(socket.AF_CAN,socket.SOCK_RAW,socket.CAN_RAW) as sock:
        sock.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1);sock.bind(('can0',));sock.settimeout(.025)
        for j in range(1,8):
            row={}
            for rid,name in [(None,'feedback_before'),(80,'p_m'),(81,'xout'),(None,'feedback_after')]:
                require_driver_stopped();data=bytes([j,0,0xcc if rid is None else 0x33,0 if rid is None else rid,0,0,0,0]);sock.send(struct.pack('=IBB2x64s',0x7ff,8,1,data));deadline=time.monotonic()+.4;record={'request_hex':data.hex(),'response_hex':None}
                while time.monotonic()<deadline:
                    try:f=sock.recv(72)
                    except socket.timeout:continue
                    if struct.unpack_from('=I',f)[0]&0x1fffffff!=16+j or f[4]!=8:continue
                    d=f[8:16]
                    if rid is None:
                        if d[0]&15!=j or d[0]>>4!=0:continue
                        record.update(response_hex=d.hex(),state=0,q_rad=int.from_bytes(d[1:3],'big')*25/65535-12.5);break
                    v=decode_parameter(d,j,rid)
                    if v is not None:record.update(response_hex=d.hex(),value=v);break
                row[name]=record
                if rid is None and record['response_hex'] is None:raise RuntimeError('Disabled feedback not verified; no further reads')
            report['motors'][str(j)]=row
            assert abs(row['feedback_after']['q_rad']-row['feedback_before']['q_rad'])<.003
            print(j,'feedback',row['feedback_after']['q_rad'],'p_m',row['p_m'].get('value'),'xout',row['xout'].get('value'))
    out.write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':main()
