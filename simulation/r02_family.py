"""Explicit isolated alternate ancestor. No changes to control or contacts."""
import hashlib
from pathlib import Path

PINS={
    'states.npy':'d3b2c2fa960fed0fff5c994bc2bd0d67e8be996163942467ae0ed66bb467cfd3',
    'source.json':'6cfcc0359c0814fda16469888187dfaefe2776e2e526c6b534ec1046037e9bdb',
    'task.bddl':'4a4e545483a3fe30cf0ef3dc05bfe5e6ad5e37c94b4376dfa73fe1b60e75b319',
    'cameras.json':'9decefb1cb26da71cf58a725b535bdd2eb1e1ecbf0a804af3a234a371cc824dc',
}

def verify(states,config,index,d46,cap):
    from r02_motion_criteria import criteria
    config=dict(config)
    if config.get("r03") is True and config.get("r02_hand") is True:
        del config["r03"],config["r02_hand"]
    if "r02_motion_criteria" in config:
        criteria(config.pop("r02_motion_criteria"))
    states=Path(states)
    if (states.name!='states.npy' or states.parent.name!='3502' or index!=0 or not d46 or cap!=375
        or config!={'fixture14':3502,'initial':0,'r02_family':'root6'}):
        raise ValueError('not isolated 3502')
    for name,h in PINS.items():
        if hashlib.sha256(states.with_name(name).read_bytes()).hexdigest()!=h:
            raise ValueError('fixture mismatch '+name)
