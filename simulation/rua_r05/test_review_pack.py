import gzip,hashlib,io,json,tarfile,tempfile,unittest
from pathlib import Path
from rua_r05.check_review_pack import check


class ReviewPack(unittest.TestCase):
    def pack(self,entries):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        p=Path(d.name)/'pack.tar.xz'
        with tarfile.open(p,'w:xz') as t:
            for name,value in entries:
                info=tarfile.TarInfo(name)
                if value is None:info.type=tarfile.DIRTYPE;t.addfile(info)
                else:info.size=len(value);t.addfile(info,io.BytesIO(value))
        return p
    def test_wrapper_shared_images_compressed_originals_and_missing(self):
        image=b'AA=='
        key=hashlib.sha256(image).hexdigest()
        wire=b'{"image":"data:image/png;base64,AA=="}'
        physical=b'{"actual":"physical record"}\n'
        h=lambda b:hashlib.sha256(b).hexdigest()
        entries=[('wrapper/',None),('wrapper/'+key+'.b64',image)]
        for run in ('run1','run2'):
            prefix='wrapper/'+run+'/'
            index={'1.wire':h(wire),'evaluation/a11.jsonl':h(physical),'0.npz':h(b'omitted')}
            entries.extend([(prefix+'files.json',json.dumps(index).encode()),
                (prefix+'1.wire.refs',wire.replace(image,('@R02PNG'+key+'@').encode())),
                (prefix+'evaluation/a11.jsonl.gz',gzip.compress(physical))])
        r=check(self.pack(entries))
        self.assertEqual(r['matched_files'],4)
        self.assertEqual(r['unavailable'],['wrapper/run1/0.npz','wrapper/run2/0.npz'])
    def test_legacy_tags_not_assumed_and_digest_mismatch_rejected(self):
        h=hashlib.sha256(b'original').hexdigest()
        for content in (b'original',b'changed'):
            p=self.pack([('S001/files.json',json.dumps({'1.response':h}).encode()),('S001/1.response',content)])
            if content==b'original':self.assertEqual(check(p)['matched_files'],1)
            else:
                with self.assertRaisesRegex(ValueError,'hash mismatch'):check(p)
    def test_unsafe_names_and_duplicate_rejected_without_extraction(self):
        for entries in ([('../bad',b'x')],[('/bad',b'x')],[('dup',b'x'),('dup',b'x')]):
            with self.assertRaises(ValueError):check(self.pack(entries))
        p=self.pack([('run/files.json',json.dumps({'../escape':'0'*64}).encode())])
        with self.assertRaises(ValueError):check(p)
