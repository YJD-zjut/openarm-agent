"""Reuse the existing hand-eye/common-board chain; no new calibration claim."""
import json
from pathlib import Path
import numpy as np
import yaml
from controllers.serial_chain_kinematics import SerialChainKinematics


class ExistingCameraGeometry:
    def __init__(self,urdf,handeye_file,common_board_file,*,board_row):
        self.model=SerialChainKinematics.from_urdf_file(urdf,'right')
        hand=SerialChainKinematics.from_urdf_file(urdf,'right',tip_link='openarm_right_hand')
        zeros=np.zeros(7)
        tcp_hand=np.linalg.inv(self.model.forward(zeros))@hand.forward(zeros)
        handeye=yaml.safe_load(Path(handeye_file).read_text())
        hand_camera=np.array(handeye['calibration']['T_ee_camera']['matrix'])
        self.tcp_camera=tcp_hand@hand_camera
        row=json.loads(Path(common_board_file).read_text())['rows'][board_row]
        self.base_d415=np.array(row['T_base_tcp'])@self.tcp_camera@np.linalg.inv(np.array(row['T_d415_d435_measured']))
        self.source={'handeye_file':str(handeye_file),'common_board_file':str(common_board_file),'board_row':board_row}

    def __call__(self,snapshot):
        if snapshot.camera_id=='d415':base=self.base_d415
        elif snapshot.camera_id=='d435':
            base=self.model.forward(snapshot.robot_state['joint_state']['position'])@self.tcp_camera
        else:raise ValueError('unknown_camera')
        return {'T_base_camera':base.tolist(),'verified':False,
            'source':json.dumps(self.source),'limitations':'historical calibrated chain, not independent current absolute metric validation'}
