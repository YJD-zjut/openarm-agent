from screen21 import score
import sys
k=sys.argv[1]
a,b=[score(k,m) for m in ('QA','QB')]
x,y=a['first'],b['first']
if a['views'] and a['views']==b['views'] and x and y and x['before']==y['before']==10 and x['rank']!=y['rank'] and x['rank']<y['count']:
 print(x['rank'])
