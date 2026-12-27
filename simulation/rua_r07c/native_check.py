"""Only count a diagnostic image appended to archived wire. Never send to generation."""
import sys,json,base64,io
from PIL import Image
from pathlib import Path
from rua_r07cm.gallery import frames
from harness01.context import count
from r01_v2_count import count as strict

def test(root):
    wire=json.loads((root/'5.wire').read_bytes())
    for native in (False,True):
        grid,src,png=frames(root,{'overview':'agentview'},native=native)
        msg=dict(role='user',content=[dict(type='text',text='Historical thumbnail diagnostic'),
            dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(png).decode()))])
        w=dict(wire,messages=wire['messages']+[msg])
        print(native,Image.open(io.BytesIO(png)).size,grid)
        if not native:
            try:count(w)
            except ValueError as ex:assert str(ex)=='unsupported image size'
            else:raise AssertionError('missing rejection')
        else:
            assert Image.open(io.BytesIO(png)).size==(384,384)
            try:strict(w,adaptive=True,engine_window=True,output_limit=w["max_tokens"])
            except ValueError as ex:assert str(ex)=="engine reserve exceeded"
            else:raise AssertionError("archived output room was not recomputed")
            w["max_tokens"]=1  # count-only probe; no generation
            w["max_tokens"]=32768-8-strict(w,adaptive=True,engine_window=True,output_limit=1)
            print(strict(w,adaptive=True,engine_window=True,output_limit=w['max_tokens']))
if __name__=='__main__':test(Path(sys.argv[1]))
