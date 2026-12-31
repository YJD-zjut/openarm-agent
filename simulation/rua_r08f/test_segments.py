"""Tokenizer replay has no access to a model, network, or controller."""
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch
from r01_v2_count import _segment, count, token_batch, usage


class SegmentReuse(TestCase):
    def setUp(self):
        self.calls = []

    def encode(self, endpoint, args):
        assert endpoint == '/tokenize'
        self.calls.append((args['content'], args['parse_special']))
        return dict(tokens=[len(self.calls)])

    def get(self, s='A', parse=True):
        return list(_segment(self.encode, s, parse))

    def test_only_identical_text_and_mode_in_single_projection_chain(self):
        with token_batch() as s:
            self.assertEqual(self.get(), self.get())
            self.assertEqual(self.get(parse=False), [2])
            self.assertEqual(self.get('A '), [3])
            with token_batch():
                self.assertEqual(self.get(), [4])
            with ThreadPoolExecutor(1) as ex:
                self.assertEqual(ex.submit(self.get).result(), [5])
            self.assertEqual(self.get(), [1])
        self.assertEqual((s['reused_segments'],s['segment_posts']), (2,3))
        self.assertGreater(s['elapsed_ns'],0)
        self.assertEqual(self.get(),[6])
        with token_batch():
            self.assertEqual(self.get(),[7])

    def test_reset_on_exception_and_no_failure_cache(self):
        with self.assertRaises(KeyError), token_batch():
            self.assertEqual(self.get(),[1])
            with self.assertRaises(KeyError):
                _segment(lambda *a:{}, 'B', True)
            self.assertEqual(self.get('B'),[2])
            raise KeyError
        self.assertEqual(self.get(), [3])

    def test_renderer_and_accounting_remain_independent(self):
        w=dict(model='qwen4',messages=[],reasoning_effort='low',max_tokens=4096)
        posts=[]
        def service(path, data):
            posts.append(path)
            if path=='/apply-template':
                return dict(prompt='aa')
            return dict(tokens=[22] if len(data['content'])==1 else [11,21,31])
        with patch('harness01.context.post',side_effect=service), patch('r01_v2_count.subprocess.check_output',
                   return_value=b'["aa",[],[1,2]]'), token_batch() as s:
            for _ in range(2):
                a={}
                self.assertEqual(count(w,a,text_diagnostic=True),2)
                self.assertEqual((a['flat'], a['expected'], len(a['segments'])), (3,2,2))
            self.assertEqual(posts.count('/apply-template'),4)
            self.assertEqual((s['segment_posts'],s['reused_segments']),(1,3))
            with self.assertRaisesRegex(ValueError,'invalid segments'):
                count(w)
            with self.assertRaisesRegex(ValueError,'engine reserve'):
                count(dict(w,max_tokens=32760),output_limit=32760,
                      adaptive=True,engine_window=True,text_diagnostic=True)
            with self.assertRaisesRegex(ValueError,'token_count_drift'):
                usage(2,dict(usage=dict(prompt_tokens=3,completion_tokens=4,total_tokens=7)))
            with self.assertRaisesRegex(ValueError,'visual template drift'):
                with patch('harness01.context.post', return_value=dict(prompt='<|image_pad|>')):
                    count(w)
