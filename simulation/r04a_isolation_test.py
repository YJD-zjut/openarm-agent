"""Regression on real interrupted or unverified responses. Never issue commands."""
import unittest
import json
import gzip
from r03f_evidence import events, root
from r04a_pair_audit import review


class Closed(unittest.TestCase):
    def test_archived_delivery(self):
        for tag,unknown,reason in [('R04S101',True,'load continuity unknown'),
                                   ('R04S102',False,'unbound'),('R04S103',True,'unbound')]:
            with self.subTest(tag=tag):
                r=review(tag)
                self.assertEqual((r['end']['locked'],r['end']['unknown']),(True,unknown))
                x=events(tag)
                isolated=next(i for i,e in enumerate(x) if e['kind']=='isolated')
                self.assertFalse(any(e['kind']=='dispatch' for e in x[isolated:]))
                self.assertTrue(any(e['kind']=='answer' for e in x[isolated:]))
                audit=json.loads((root/tag/'control/audit.jsonl').read_bytes().splitlines()[-1])
                self.assertEqual(audit['receipt']['first']['reason'],reason)
                self.assertEqual(bool(audit['errors']),unknown)
                self.assertEqual(bool([e for e in x if e['kind']=='unverified_ack']),unknown)
                self.assertTrue(any(d['next_input_ack'] and d['status']==audit['receipt']['status'] for d in r['decisions']))
                self.assertTrue(any(d['next_input_ack'] and d['name']=='last_receipt' for d in r['decisions']))

    def test_101_terminal_contacts_hide_transient(self):
        a=list(map(json.loads,gzip.open(root/'R04S101/a11.jsonl.gz')))[-26:]
        self.assertFalse(a[15]['fingers'])
        self.assertIn(1,a[16]['objects']['19']['links'])
        self.assertTrue(a[-1]['fingers'])
        self.assertFalse(a[-1]['facts']['opposed_recent'])
