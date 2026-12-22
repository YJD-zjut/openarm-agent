import unittest
from unittest.mock import patch
from r01_v2_count import count

class ExplicitProfiles(unittest.TestCase):
    def test_default_old_contract_rejects_none_and_unknown(self):
        with patch('harness01.context.count')as raw:
            for profile,allow in [('none',False),('high',True),('other',True)]:
                with self.assertRaisesRegex(ValueError,'outside V2 contract'):
                    count(dict(reasoning_effort=profile,max_tokens=4096),allow_none=allow)
            raw.assert_not_called()
    def test_no_truthy_accidental_opt_in(self):
        with self.assertRaisesRegex(ValueError,'explicit boolean'):
            count(dict(reasoning_effort='none',max_tokens=4096),allow_none='yes')
    def test_non_engine_request_cannot_silently_change_profile(self):
        from r02_live import request
        with self.assertRaisesRegex(ValueError,'explicit engine-window'):
            request(None,{},None,1,0,allow_none=True)
