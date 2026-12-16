"""Generate portable fingerprints from local recompiled fixtures without reset."""
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import mujoco as mj
from r01_shadow_audit import Compiled, MjSim, OffScreenRenderEnv


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inventory(scene, out):
    folder = Path('runs/cross14')/scene
    task = folder/'task.bddl'
    source = json.loads((folder/'source.json').read_text())
    assert sha(task.read_bytes())==source['bddl']
    with patch.object(MjSim,'from_xml_string',side_effect=Compiled) as factory:
        try:
            OffScreenRenderEnv(bddl_file_name=str(task.resolve()),camera_heights=384,
                               camera_widths=384,camera_depths=True)
        except Compiled:
            xml = factory.call_args.args[0]
    model = mj.MjModel.from_xml_string(xml)
    tree = ET.fromstring(xml)
    assets = {}
    for node in tree.iter():
        if 'file' in node.attrib:
            path = Path(node.attrib['file'])
            key = sha(path.read_bytes())
            assets[key] = path.name
            node.set('file',key)
    fields = ['actuator_ctrlrange','actuator_forcerange','actuator_ctrllimited',
              'actuator_forcelimited','jnt_limited','jnt_range','geom_margin','geom_gap']
    record = dict(version=mj.__version__,source=source,assets=assets,
                  state_file_sha256=sha((folder/'states.npy').read_bytes()),
                  xml_normalized_sha256=sha(ET.tostring(tree)),
                  disableflags=int(model.opt.disableflags),
                  clampctrl_disabled=bool(model.opt.disableflags & mj.mjtDisableBit.mjDSBL_CLAMPCTRL),
                  actuators=[model.actuator(i).name for i in range(model.nu)],
                  **{key:getattr(model,key).tolist() for key in fields})
    (out/(scene+'.json')).write_text(json.dumps(record,indent=2))
    print(scene,len(assets),record['actuator_ctrllimited'],record['actuator_forcelimited'],
          record['clampctrl_disabled'],record['xml_normalized_sha256'])


if __name__=='__main__':
    for scene in ('3302','3501'):
        inventory(scene,Path(sys.argv[1]))
