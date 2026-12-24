"""Optional model-input view. No control, cache substitution or history mutation."""
import json
from io import BytesIO
from base64 import b64decode
import numpy as np
from PIL import Image


def _capture(triple):
    assistant, reply, images = triple
    if [m['role'] for m in triple] != ['assistant','tool','user']:
        return
    calls = assistant.get('tool_calls', [])
    if len(calls)!=1 or calls[0]['function']['name']!='get_robot_snapshot':
        return
    call=calls[0]
    if (set(assistant)-{'role','content','tool_calls'} or call.get('type')!='function'
            or not isinstance(call.get('id'),str) or not call['id']):return
    if call['id']!=reply['tool_call_id'] or json.loads(call['function']['arguments'])!={}:
        return
    data=json.loads(reply['content'])
    clock=data['clock']
    t=clock['sample_s']
    if (not isinstance(data['snapshot_id'],str) or not data['snapshot_id'] or clock['source']!='simulation' or
            not isinstance(data.get('surfaces'),dict) or not data['body_measurement'].get('source') or
            type(t) not in (int,float) or type(data['operation_number']) is not int or
            not np.isfinite(t) or data['body_measurement']['sim_time']!=t or
            data['operation_number']!=data['body_measurement']['operation_number'] or
            'error' in data or data.get('execution_unknown')):
        return
    content=images['content']
    if len(content)!=4:return
    photos={}
    for i in (0,2):
        if content[i]['type']!='text' or content[i+1]['type']!='image_url':return
        camera=content[i]['text']
        url=content[i+1]['image_url']['url']
        if camera in photos or camera not in ('d415','d435') or not url.startswith('data:image/png;base64,'):return
        with Image.open(BytesIO(b64decode(url.split(',',1)[1],validate=True))) as im:
            if im.mode!='RGB':return
            photos[camera]=np.array(im,dtype=np.int16)
    if len(photos)!=2:return
    state={k:v for k,v in data.items() if k not in ('snapshot_id','clock')}
    clock_state={k:v for k,v in clock.items() if k not in ('previous_query','delta_s')}
    return data,(state,clock_state),photos


def _suffix(messages):
    """Reduce only an uninterrupted suffix. Always transmit the latest native pair."""
    if len(messages)<9:return messages
    try:
        # Do not retain decoded images for every earlier capture.
        last=messages[-3].get('content')
        if any(messages[k].get('content')!=last for k in range(3,len(messages)-3,3)):
            return messages
        ids=[]
        stats={}
        calls=set()
        for k in range(0,len(messages),3):
            row=_capture(messages[k:k+3])
            if row is None:return messages
            data,state,pics=row
            call=messages[k]['tool_calls'][0]['id']
            if call in calls:return messages
            calls.add(call)
            if not ids:
                first=pics
                anchor_state=state
                sample=data['clock']['sample_s']
            else:
                clock=data['clock']
                if (state!=anchor_state or clock['delta_s']!=0 or
                        clock['previous_query']!=[ids[-1],sample]):
                    return messages
                for cam,img in first.items():
                    if pics[cam].shape!=img.shape:return messages
                    diff=np.abs(pics[cam]-img)
                    count=int(np.any(diff,axis=2).sum())
                    prior=stats.get(cam,{})
                    stats[cam]=dict(latest_pixels=count,max_pixels=max(count,prior.get('max_pixels',0)),
                        max_channel_difference=max(int(diff.max()),prior.get('max_channel_difference',0)))
            ids.append(data['snapshot_id'])
        if len(set(ids))!=len(ids):return messages
        note=('同一仿真时刻连续取图，操作号和报告的身体、表面测量相同。'
              '首末双图原样保留；中间重复请求按索引归档。相对首图的RGB差异统计不判断任务意义。'
              '可用 review_snapshot 主动回看原图。历史ID不授予执行权。'
              +json.dumps(dict(sim_s=sample,snapshot_ids=ids,
                              rgb=stats),ensure_ascii=False))
        # Attach to the first image message, never alter a tool receipt.
        anchor=messages[2]
        return [*messages[:2],dict(anchor,content=[*anchor['content'],dict(type='text',text=note)]),
                *messages[-3:]]
    except (ValueError,KeyError,TypeError,IndexError,OSError,AttributeError):
        return messages

def project(messages):
    """Project completed runs too, so a new action does not restore the whole backlog.

    Treat any intervening tool/answer as a barrier. Preserve prior decisions
    with distinct text, and fall back to the original on ambiguity.
    """
    projected=[]
    group=[]
    def flush():
        projected.extend(_suffix(group))
        group.clear()
    i=0
    while i<len(messages):
        m=messages[i]
        if (i+2<len(messages) and m.get('role')=='assistant'
                and messages[i+1].get('role')=='tool'
                and messages[i+2].get('role')=='user'
                and isinstance(messages[i+2].get('content'),list)):
            calls=m.get('tool_calls')
            if (isinstance(calls,list) and len(calls)==1 and isinstance(calls[0],dict)
                    and isinstance(calls[0].get('function'),dict)
                    and calls[0]['function'].get('name')=='get_robot_snapshot'):
                if group:
                    try:
                        prev=json.loads(group[-2]['content'])
                        new=json.loads(messages[i+1]['content'])
                        continuous=(new['clock']['delta_s']==0 and
                            new['clock']['previous_query']==[prev['snapshot_id'],prev['clock']['sample_s']] and
                            new['clock']['sample_s']==prev['clock']['sample_s'] and
                            new['operation_number']==prev['operation_number'])
                    except (KeyError,ValueError,TypeError):
                        continuous=False
                    if not continuous:flush()
                group.extend(messages[i:i+3])
                i+=3
                continue
        flush()
        projected.append(m)
        i+=1
    flush()
    return projected
