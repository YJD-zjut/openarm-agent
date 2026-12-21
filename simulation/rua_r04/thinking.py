"""Adapt Qwen's explicit thinking delimiter to the existing native tool parser.
The reasoning text is archived but never parsed as robot actions.
"""
import re


class Processor:
    def __init__(self,processor):
        self.processor=processor
    def __getattr__(self,name):
        return getattr(self.processor,name)
    def apply_chat_template(self,*args,**kwargs):
        kwargs['enable_thinking']=True
        return self.processor.apply_chat_template(*args,**kwargs)
    def __call__(self,*args,**kwargs):
        return self.processor(*args,**kwargs)


def end_ids(stops):
    ids=[k for k,v in stops.items() if v in ('<|im_end|>','eos')]
    if not ids:raise ValueError('missing actual turn ending')
    return ids


def parse(raw_without_end,stop,tools,native):
    if stop not in ('<|im_end|>','eos'):
        raise ValueError('thinking turn not ended')
    if raw_without_end.count('</think>')!=1:
        raise ValueError('thinking delimiter missing or duplicated')
    reasoning,content=raw_without_end.split('</think>')
    if reasoning.startswith('<think>'):
        reasoning=reasoning[len('<think>'):]
    if '<think>' in content or '</think>' in content:
        raise ValueError('unexpected thinking delimiter')
    content=content.strip()
    message=parse_answer(content,tools,native)
    message['reasoning_content']=reasoning
    return message


def parse_answer(content,tools,native):
    if '<|im_' in content or '<tool_response>' in content:
        raise ValueError('unexpected role in answer')
    chunks=list(re.finditer(r'<tool_call>.*?</tool_call>',content,re.S))
    if content.count('<tool_call>')!=len(chunks) or content.count('</tool_call>')!=len(chunks):
        raise ValueError('incomplete or nested tool calls')
    if not chunks:
        return native.parse_turn(content+'<|im_end|>','<|im_end|>',tools)
    calls=[]
    text=[]
    cursor=0
    for chunk in chunks:
        prefix=content[cursor:chunk.start()]
        parsed=native.parse_turn(prefix+chunk.group(),'</tool_call>',tools)
        calls.extend(parsed['tool_calls'])
        text.append(parsed['content'])
        cursor=chunk.end()
    text.append(content[cursor:])
    return dict(role='assistant',content='\n'.join(t.strip() for t in text if t.strip()),tool_calls=calls)
