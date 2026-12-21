"""Adapt Qwen's explicit thinking delimiter to the existing native tool parser.
The reasoning text is archived but never parsed as robot actions.
"""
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
    if content.endswith('</tool_call>'):
        message=native.parse_turn(content,'</tool_call>',tools)
    else:
        message=native.parse_turn(content+'<|im_end|>','<|im_end|>',tools)
    message['reasoning_content']=reasoning
    return message
