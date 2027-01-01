"""Explicit local simulation variants, separate from any transport credentials."""
TRACKING={'shadow':'push65','drift':'push65','depart':'push100','bystander':'neighbor',
          'reframe':'push65','fast_depart':'push100','moving_pair':'push65','still_pair':'quiet'}
PAIRS={'moving_pair','still_pair'}
RECENTER={'reframe','fast_depart',*PAIRS}
FLEX={'flex_pair'}
PACKED={*FLEX}
RETREAT=PAIRS|FLEX
ROUTED={'redirect_routed',*FLEX}
USER_EVENTS=('redirect','redirect_short','redirect_routed','notice')
RELOCATION=('ordinary','north',*USER_EVENTS,*TRACKING,*FLEX)
FOLLOWUP={'ordinary','north',*PAIRS,*FLEX}
