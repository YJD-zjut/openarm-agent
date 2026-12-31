"""A single read-only calibration. No physical driver or callable tools."""
from .desktop import Path,base64,enc,json,os,Desktop,ready,sha256


def main():
    out=Path(os.environ['R04_OUTPUT'])
    print(ready(),flush=True)
    rgb=Path('runs/r08f-deps/witness_E12.png').read_bytes()
    if sha256(rgb).hexdigest()!='a9a1800416cf6530b3f2453cccf87581f30e4bd76372c80a758d1cab508d16ee':
        raise ValueError('E12 photo')
    wire=dict(profile='openarm-g-native',model='qwen4',reasoning_effort='low',temperature=0,
        messages=[dict(role='user',content=[dict(type='text',text='Describe the visible shapes and colors in one sentence.'),
                  dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(rgb).decode()))])],
        tools=[])
    (out/'input.json').write_bytes(enc(wire))
    r=Desktop(out/'requests')(wire)
    (out/'answer.json').write_bytes(enc(r))
    print(str(r.get('error')),r.get('usage'),flush=True)
    if r.get('error'):raise RuntimeError('missing or mismatched service output')


if __name__=='__main__':
    main()
