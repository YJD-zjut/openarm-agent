import ast
import json
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock,patch

import numpy as np
from rua_g2.service import Native,PROFILE,REVISION
from rua_r04 import thinking
from rua_r04 import open_worker_thinking as worker

path=Path(os.environ['OPENARM_SIM_ROOT'])/'R04M-sources/native21.py'
tree=ast.parse(path.read_text())
scope=dict(json=json,re=re)
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('parse','parse_turn')],
                       type_ignores=[]),str(path),'exec'),scope)
native=NS(**scope)

TOOLS=[dict(function=dict(name='move_test',parameters=dict(properties=dict(x=dict(type='number')),required=['x'])))]


class Thinking(TestCase):
    def test_only_answer_can_dispatch(self):
        thought='考虑 <tool_call><function=move_test><parameter=x>99</parameter></function></tool_call>'
        action='<tool_call><function=move_test><parameter=x>1</parameter></function></tool_call>'
        out=thinking.parse(thought+'</think>'+action,'<|im_end|>',TOOLS,native)
        self.assertEqual(out['reasoning_content'],thought)
        self.assertEqual(json.loads(out['tool_calls'][0]['function']['arguments']),{'x':1})
        plain=thinking.parse(thought+'</think>证据不足，停止。','eos',TOOLS,native)
        self.assertNotIn('tool_calls',plain)
        self.assertEqual(plain['content'],'证据不足，停止。')

    def test_complete_multi_read_turn(self):
        tool='<tool_call><function=move_test><parameter=x>1</parameter></function></tool_call>'
        result=thinking.parse_answer('读取一。'+tool+'读取二。'+tool,TOOLS,native)
        self.assertEqual(len(result['tool_calls']),2)
        self.assertEqual([json.loads(c['function']['arguments']) for c in result['tool_calls']],[{'x':1},{'x':1}])
        self.assertRaises(ValueError,thinking.parse_answer,tool+'<tool_call>',TOOLS,native)
        self.assertRaises(ValueError,thinking.parse_answer,tool+'<|im_start|>user',TOOLS,native)

    def test_bad_boundaries(self):
        for text,end in [('answer','eos'),('x</think>x</think>answer','eos'),
                         ('x</think><|im_start|>user','eos'),('x</think>answer','</tool_call>')]:
            with self.subTest(text=text):
                self.assertRaises(ValueError,thinking.parse,text,end,TOOLS,native)
        self.assertEqual(thinking.end_ids({1:'</tool_call>',2:'<|im_end|>',3:'<|im_start|>',4:'eos'}),[2,4])

    def test_processor_mode(self):
        proc=Mock()
        wrapper=thinking.Processor(proc)
        wrapper.apply_chat_template([],enable_thinking=False)
        self.assertTrue(proc.apply_chat_template.call_args.kwargs['enable_thinking'])

    def test_complete_generation_and_accounting(self):
        class X(dict):
            input_ids=NS(shape=(1,5))
            def to(self,*_):return self
        n=NS(inputs=lambda *a:(X(),'open thinking template',0),parse_turn=native.parse_turn)
        mapping={1:'</tool_call>',101:'想法',102:'</think>完成',2:'<|im_end|>'}
        decode=lambda ids,**kw:''.join(mapping[int(x)] for x in ids)
        net=Mock()
        net.generate.return_value=np.array([[0]*5+[1,101,102,2]])
        with patch.dict(os.environ,{'R04_THINKING':'1'}),patch.dict(sys.modules,{'r04_thinking':thinking}):
            out=worker.turn(dict(profile=PROFILE,model='qwen4',tools=[]),1,n,NS(tokenizer=NS(decode=decode)),
                            net,'cpu',None,{1:'</tool_call>',2:'<|im_end|>'},262144)
        self.assertEqual(out['usage'],dict(prompt_tokens=5,completion_tokens=4,total_tokens=9))
        self.assertEqual(net.generate.call_args.kwargs['eos_token_id'],[2])
        self.assertEqual(net.generate.call_args.kwargs['max_new_tokens'],262139)
        self.assertEqual(out['choices'][0]['message']['content'],'完成')
        self.assertTrue(out['thinking_mode'])

    def test_mode_is_bound_before_post(self):
        c=Native(262144,thinking=True)
        c.request=Mock(return_value=dict(alive=True,worker=dict(ready=True,profile=PROFILE,
                       revision=REVISION,capacity=262144,verified=262144,echo_id=True,thinking_mode=False)))
        out=c(dict(profile=PROFILE,model='qwen4',messages=[],tools=[]))
        self.assertEqual(out['delivery'],'not_sent')
        self.assertEqual(c.request.call_count,1)
