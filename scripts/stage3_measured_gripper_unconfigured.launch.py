"""Original sealed hardware plus isolated retained JTC; no automatic activation."""
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
import yaml
from ament_index_python.packages import get_package_prefix
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    root=Path(__file__).resolve().parents[1]
    workspace=root/'generated/stage3_gripper_measured_start_v2_20261130'
    m=json.loads((workspace/'staging/manifest.json').read_text())
    assert Path(get_package_prefix('openarm_hardware')).resolve()==workspace/'install/openarm_hardware'
    assert subprocess.run(['pgrep','-f',r'^/opt/ros/[^/]+/lib/controller_manager/ros2_control_node( |$)'],capture_output=True).returncode==1
    def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    for p,h in [(m['library'],m['library_sha256']),(m['config'],m['config_sha256']),
                (m['gravity_model'],m['gravity_model_sha256'])]:
        assert sha(p)==h,p
    for r in m['source_files']:
        assert sha(workspace/r['path'])==r['sha256'],r['path']
    for bus in ('can0','can1'):
        state=json.loads(subprocess.check_output(['ip','-details','-json','link','show',bus]))[0]
        s=state['linkinfo']['info_data']
        assert state['txqlen']==32 and state['mtu']==72 and 'UP' in state['flags']
        assert 'FD' in s.get('ctrlmode',[]) and s['bittiming']['bitrate']==1000000 and s['data_bittiming']['bitrate']==5000000
    params=yaml.safe_load(Path(m['config']).read_text())['controller_manager']['ros__parameters']
    tree=ET.fromstring(params['robot_description'])
    assert set(params['hardware_components_initial_state']['unconfigured'])=={'openarm_left_hardware_interface','openarm_right_hardware_interface'}
    for h in tree.findall('ros2_control/hardware'):
        assert h.find("param[@name='return_to_zero_on_activate']").text=='false'
    return LaunchDescription([Node(package='controller_manager',executable='ros2_control_node',parameters=[m['config'],str(root/'generated/retained_jtc_repair_20261129/controller_override.yaml')],output='screen')])
