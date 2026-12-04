#!/usr/bin/env python3
"""Run matched single-frame action proposals on a local Ollama instance."""
import argparse
import base64
import json
import math
from pathlib import Path
import time
from urllib.request import Request, urlopen

PROMPT = """Offline prediction exercise. Nothing is sent to a robot.
Given this wrist observation, propose one incremental TCP-frame action to align
toward the red block while preserving orientation. If the block or direction
cannot be inferred reliably, abstain. Do not infer free space from a depth number.
TCP vectors are continuous-valued, millimeters for translation, radians for the
rotation vector. Leave the gripper unchanged. Use at most 5 mm translation norm
and 0.05 rad rotation norm. If you abstain, both vectors must be zero.
Return only JSON with decision ('propose' or 'abstain'), dxyz_mm, rotation_rad
(each an array of three numbers), gripper ('hold'), and reason (string)."""


def validate(result):
    if (not isinstance(result, dict)
            or set(result) != {'decision', 'dxyz_mm', 'rotation_rad', 'gripper', 'reason'}
            or result['decision'] not in {'propose', 'abstain'}
            or result['gripper'] != 'hold'
            or not isinstance(result['reason'], str)):
        raise ValueError('invalid action fields')
    for key, maximum in [('dxyz_mm', 5.), ('rotation_rad', .05)]:
        vector = result[key]
        if (not isinstance(vector, list) or len(vector) != 3
                or any(type(x) not in (int, float) or not math.isfinite(x) for x in vector)
                or math.hypot(*vector) > maximum
                or (result['decision'] == 'abstain' and any(vector))):
            raise ValueError(f'invalid {key}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--sample', action='append', help='Restrict to named scene IDs')
    parser.add_argument('--model', default='qwen3-vl:8b')
    args = parser.parse_args()
    samples = json.loads((args.dataset / 'manifest.json').read_text())['samples']
    selected = [s for s in samples if not args.sample or s['id'] in args.sample]
    if not selected:
        parser.error('no sample selected')
    args.output.mkdir(exist_ok=False)
    for item in selected:
        folder = args.dataset / item['id']
        for name, pattern in [('A','A.*'), ('B','B_unverified.png'), ('C','C_unverified.png')]:
            image = next(folder.glob(pattern), None)
            if image is None:
                continue
            prompt = PROMPT
            if name != 'A':
                prompt += '\nThe labeled red +X, green +Y and blue +Z arrows are an unverified candidate projection.'
            if name == 'C':
                prompt += '\nThe displayed distance is diagnostic range along candidate TCP +Z to a selected plane.'
            payload = dict(model=args.model, stream=False, format='json', think=False, prompt=prompt,
                           options={'temperature': 0, 'num_predict': 384},
                           images=[base64.b64encode(image.read_bytes()).decode()])
            output = dict(sample=item['id'], variant=name, image=image.name, prompt=prompt)
            start = time.monotonic()
            try:
                req = Request('http://127.0.0.1:11434/api/generate', json.dumps(payload).encode(),
                              {'Content-Type':'application/json'})
                with urlopen(req, timeout=90) as f:
                    output['ollama'] = json.load(f)
                model_output = json.loads(output['ollama']['response'])
                validate(model_output)
                output.update(schema_pass=True, proposal=model_output)
            except (OSError, ValueError, KeyError, TypeError) as error:
                output.update(schema_pass=False, error=str(error))
            output['elapsed_ms'] = (time.monotonic()-start)*1000
            (args.output / f"{item['id']}_{name}.json").write_text(json.dumps(output, indent=2)+'\n')
            print(item['id'], name, output['schema_pass'], round(output['elapsed_ms']), flush=True)


if __name__ == '__main__':
    main()
