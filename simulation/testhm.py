from joinhm import *
import unittest
class Audit(unittest.TestCase):
 def setUp(self):
  self.v=next(json.loads(l[5:]) for l in Path('../../eval.log').read_text().splitlines() if l.startswith('MROW ') and json.loads(l[5:])['mode']=='TS')
  self.p=R/self.v['run']
  self.e=read(self.p/'events.json')['calls']
  self.log=list(map(json.loads,(self.p/(self.p.name+'.jsonl')).read_text().splitlines()))
 def reject(self,why):
  with self.assertRaisesRegex(ValueError,why):list(link(self.p,self.e,self.log,self.v,list(audit(self.v['key']))))
 def test_foreign(self):
  self.log[0]['id']='other/1';self.reject('foreign')
 def test_missing(self):
  self.log.pop();self.reject('missing receipt')
 def test_missing_preview(self):
  self.e[1]['result']['preview']['options'].clear()
  self.reject('preview')
 def test_stale(self):
  self.e[1]['args']['snapshot_id']='wrong';self.reject('stale')
 def test_receipt(self):
  self.e[2]['result']['reason']='x';self.reject('receipt mismatch')
if __name__=='__main__':unittest.main()
