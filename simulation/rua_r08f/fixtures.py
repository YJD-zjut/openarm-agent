"""Explicit local simulation variants, separate from any transport credentials."""
LIVE_CARRY={'live_carry':'redirect_carry','live_notice':'notice_carry'}
CARRY_INPUTS={'redirect_carry','notice_carry',*LIVE_CARRY}
CROSSING={'crossing_short':35,'crossing_long':135}
FRAMED={'framed_pair',*CARRY_INPUTS,*CROSSING}
TRACKING={'shadow':'push65','drift':'push65','depart':'push100','bystander':'neighbor',
          'reframe':'push65','fast_depart':'push100','moving_pair':'push65','still_pair':'quiet',
          'flex_north':'quiet','recover_pair':'push100','wide_pair':'push100',**dict.fromkeys(sorted(FRAMED),'push100')}
PAIRS={'moving_pair','still_pair'}
RECENTER={'reframe','fast_depart','flex_north','recover_pair','wide_pair',*FRAMED,*PAIRS}
FLEX={'flex_pair','flex_north','recover_pair','wide_pair',*FRAMED}
PACKED={*FLEX}
PACKED_FEEDBACK=PACKED-{'flex_pair'}
RETREAT=PAIRS|FLEX
ROUTED={'redirect_routed',*FLEX}
USER_EVENTS=('redirect','redirect_short','redirect_routed','notice')
RELOCATION=('ordinary','north',*USER_EVENTS,*TRACKING,*sorted(FLEX-TRACKING.keys()))
FOLLOWUP={'ordinary','north',*PAIRS,*FLEX}
