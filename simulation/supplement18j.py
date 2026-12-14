from decide18j import pair,read,Path
out=Path('../../v18j/decisions')
for i,(k,g) in enumerate([('J4','JB'),('J4','JC'),('J5','JC'),('J5','JB')]):
    p=read(Path('runs')/(g+'18f')/k/'run.json')['run']
    if any(x['tool']=='place_on_support' and x['result'].get('status')=='motion_completed' for x in read(Path('runs')/p/'events.json')['calls']):
        pair(p,i,out)
