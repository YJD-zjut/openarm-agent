"""Descriptive evidence under FK and stationary hypotheses, never a grasp flag."""
from .target_track import ASSOCIATION_M


def evidence(r):
    # Only the comparable rays in the BOP18 visibility mask vote. Unknown
    # depth, the nearer occluder or missing FOV can support neither model.
    n,m=r['matched'],r['farther']
    if (not all(type(r[k]) is int and r[k]>=0 for k in
            ('matched','farther','nearer','missing','pixels','outside')) or
            n+m+r['nearer']+r['missing']!=r['pixels']):
        raise ValueError('invalid BOP visibility counts')
    if n>m and n>=80:return 'support'
    if m>n and m>=80:return 'disagree'
    return 'unresolved'


def describe(r):
    both=(evidence(r['moving']),evidence(r['fixed']))
    if r['shift_mm']<=1000*ASSOCIATION_M:return 'small_motion'
    if both==('support','disagree'):return 'follows_tcp'
    if both==('disagree','support'):return 'at_anchor'
    if both==('support','support'):return 'ambiguous'
    if both==('disagree','disagree'):return 'neither'
    if both[0]=='support':return 'only_tcp_visible'
    if both[1]=='support':return 'only_anchor_visible'
    return 'unknown'
