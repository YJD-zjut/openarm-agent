#!/usr/bin/env python3
"""Isolated RViz animation. Publishes preview joint states only; no CAN/actions."""
import argparse
import json
from pathlib import Path
import subprocess
import time

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState
from visualization_msgs.msg import Marker
from geometry_msgs.msg import Point

ROOT=Path(__file__).resolve().parents[1]


class Preview(Node):
    def __init__(self,data):
        super().__init__('air_preview',namespace='/top_down_air_preview')
        self.data=data
        self.start=time.monotonic()
        self.joints=self.create_publisher(JointState,'joint_states',10)
        self.markers=self.create_publisher(Marker,'markers',10)
        self.create_timer(.05,self.tick)

    def tick(self):
        duration=sum(s['duration_sec']+3 for s in self.data['segments'])
        elapsed=(time.monotonic()-self.start)%duration
        segment=self.data['segments'][-1]
        for s in self.data['segments']:
            segment=s
            if elapsed<=s['duration_sec']+3:break
            elapsed-=s['duration_sec']+3
        points=segment['points'];i=next((j for j,p in enumerate(points) if p['time_from_start_sec']>=elapsed),len(points)-1)
        msg=JointState();msg.header.stamp=self.get_clock().now().to_msg()
        msg.name=list(self.data['joint_names'])+[f'openarm_left_joint{i}' for i in range(1,8)]+['openarm_right_finger_joint1','openarm_left_finger_joint1']
        msg.position=list(points[i]['positions_rad'])+[0.]*7+[.01,0.]
        self.joints.publish(msg)
        marker=Marker();marker.header.frame_id='preview/openarm_body_link0';marker.header.stamp=msg.header.stamp
        marker.ns='air_preview';marker.id=0;marker.type=Marker.LINE_STRIP;marker.action=Marker.ADD
        marker.pose.orientation.w=1.;marker.scale.x=.004;marker.color.g=1.;marker.color.a=1.
        for s in self.data['segments']:
            for p in s['points']:
                T=p['tcp_matrix'];marker.points.append(Point(x=T[0][3],y=T[1][3],z=T[2][3]))
        self.markers.publish(marker)
        marker=Marker();marker.header.frame_id='preview/openarm_body_link0';marker.header.stamp=msg.header.stamp
        marker.ns='air_preview';marker.id=1;marker.type=Marker.TEXT_VIEW_FACING;marker.action=Marker.ADD
        marker.pose.position.z=.85;marker.pose.orientation.w=1.;marker.scale.z=.035
        marker.color.r=1.;marker.color.g=1.;marker.color.a=1.
        marker.text='SIMULATION ONLY - '+segment['name']
        self.markers.publish(marker)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('plan',type=Path);args=parser.parse_args()
    data=json.loads(args.plan.read_text())
    if data.get('artifact_type')!='kinematic_air_preview_NOT_EXECUTABLE':raise ValueError('Wrong artifact type')
    xml=Path(data['model_path']).read_text()
    children=[]
    try:
        children.append(subprocess.Popen(['ros2','run','robot_state_publisher','robot_state_publisher','--ros-args',
            '-r','__ns:=/top_down_air_preview','-p','frame_prefix:=preview/','-p','robot_description:='+xml]))
        children.append(subprocess.Popen(['rviz2','-d',str(ROOT/'config/top_down_air_preview.rviz')]))
        rclpy.init();node=Preview(data)
        try:rclpy.spin(node)
        except KeyboardInterrupt:pass
        finally:
            node.destroy_node()
            if rclpy.ok():rclpy.shutdown()
    finally:
        for child in children:
            if child.poll() is None:child.terminate()
        for child in children:
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:child.kill();child.wait()


if __name__=='__main__':main()
