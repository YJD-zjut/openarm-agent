"""Independent in-memory replay of Monitor's portable E04 native exchanges."""
import json,sys,io,tarfile,hashlib,subprocess,csv
from pathlib import Path
from rua_r06.reconcile import check


def audit(repo,revision):
    prefix='research/r06_monitor/E04/compact/'
    def read(name):return subprocess.check_output(['git','show',revision+':'+prefix+name],cwd=repo)
    sums={n:h for h,n in (x.split('  ',1) for x in read('SHA256SUMS').decode().splitlines())}
    raw=read('raw.tar.xz');check(hashlib.sha256(raw).hexdigest()==sums['raw.tar.xz'],'archive')
    listing=read('index.tsv');check(hashlib.sha256(listing).hexdigest()==sums['index.tsv'],'index')
    manifest={r['path']:r for r in csv.DictReader(io.StringIO(listing.decode()),delimiter='\t')}
    files={}
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for m in archive:
            check(m.isfile() and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts,'member')
            name=str(Path(m.name));check(name not in files,'duplicate member')
            data=archive.extractfile(m).read();check(name in manifest,'unlisted')
            row=manifest[name]
            check(row['in_compact_archive']=='1' and len(data)==int(row['bytes']) and hashlib.sha256(data).hexdigest()==row['sha256'],'member hash')
            files[name]=data
    check(set(files)=={k for k,v in manifest.items() if v['in_compact_archive']=='1'},'coverage')
    table=json.loads(subprocess.check_output(['git','show',revision+':research/r06_monitor/I05-NX/E04.json'],cwd=repo))
    indexed={(r['turn'],r['call_id']):r for r in table['rows']}
    check(len(indexed)==len(table['rows']),'ambiguous index')
    matches=[];submitted=[];unknown=[];tokens=0
    for n in range(97):
        request=json.loads(files[f'{n}.request.json']);response=json.loads(files[f'{n}.response.json'])
        if not response.get('choices'):
            unknown.append(dict(turn=n,error=response.get('error'),request_id=response.get('client_request_id')))
            continue
        tokens+=response['usage']['total_tokens']
        if f'{n+1}.request.json' not in files:continue
        follow=json.loads(files[f'{n+1}.request.json'])
        message=response['choices'][0]['message'];calls=message.get('tool_calls') or []
        for c in calls:
            cid=c['id'];key=(n,cid);check(key in indexed,'missing indexed call')
            row=indexed[key]
            next_response=json.loads(files[f'{n+1}.response.json']) if f'{n+1}.response.json' in files else {}
            expected='paired' if next_response.get('choices') else 'unverified_next_response'
            check(row['delivery']==expected and row['tool']==c['function']['name'],'tool/delivery')
            check(row['decision'] is None and row['supervision'] is None and row['applicability'] is None,'invented decision or supervision')
            check(c['function']['name'] in {x['function']['name'] for x in request['tools']},'not offered')
            replies=[m for m in follow['messages'] if m.get('role')=='tool' and m.get('tool_call_id')==cid]
            check(len(replies)==1,'feedback identity')
            check(('files' in row)==(expected=='paired'),'source manifest scope')
            for name,h in row.get('files',{}).items():
                check(hashlib.sha256(files[name]).hexdigest()==h,'source digest')
            (matches if expected=='paired' else submitted).append(dict(turn=n,call_id=cid,tool=c['function']['name']))
    check(len(matches)==table['counts']['paired'],'paired count')
    return dict(revision=revision,members=len(files),excluded=len(manifest)-len(files),
        raw_bytes=sum(map(len,files.values())),paired_calls=len(matches),response_tokens=tokens,
        unresolved=unknown,submitted_without_confirmed_response=submitted,calls=matches,
        scope='Original compact file hashes, presented tools and next-input feedback replayed. No server journal completion, model understanding, physical truth, decision synthesis or learning qualification.')


if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1]),sys.argv[2]),indent=2,allow_nan=False))
