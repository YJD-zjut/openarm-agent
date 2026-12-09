"""Isolated ROS dry run of the actual C++ terminal gate. Never publishes commands.

Run in a sourced ROS environment. Both processes use a private Domain ID;
the controller is explicitly execute=false and only synthetic joints are sent.
"""
import json,os,subprocess,tempfile,time
from pathlib import Path


def main():
    os.environ['ROS_DOMAIN_ID']='176';os.environ['ROS_LOCALHOST_ONLY']='1'
    import rclpy
    from sensor_msgs.msg import JointState
    root=Path(__file__).resolve().parents[1]
    q=[-.15,.38,-.50,1.84,.23,-.67,-.55]
    rclpy.init();node=rclpy.create_node('offline_terminal_feedback')
    pub=node.create_publisher(JointState,'/joint_states',10)
    results=[]
    try:
        with tempfile.TemporaryDirectory(prefix='pose6d_terminal_') as temporary:
            for scenario in ("stable","disturbed","feedback_gap"):
                disturbed=scenario=="disturbed"
                folder=Path(temporary)/scenario;folder.mkdir()
                ref=folder/'reference.csv'
                ref.write_text('time_s,q1,q2,q3,q4,q5,q6,q7\n'+''.join(
                    str(t)+','+','.join(map(str,q))+'\n' for t in (0.,.1,1.2)))
                log=folder/'motion.csv'
                argv=[str(root/'generated/pose6d_runtime/build/cartesian_outer_loop'),'--ros-args']
                parameters={'execute':'false','mode':'closed','task_space':'pose6d','reference_csv':str(ref),
                    'correction_limiter':'uniform_headroom',
                    'log':str(log),'urdf':str(root/'generated/v10_bimanual_stock_gravity.urdf'),
                    'hold_seconds':'0.0','terminal_settle_after_s':'0.1'}
                for key,value in parameters.items():argv+=['-p',key+':='+value]
                with (folder/'process.log').open('w') as stream:
                    process=subprocess.Popen(argv,cwd=root,stdout=stream,stderr=subprocess.STDOUT)
                    deadline=time.monotonic()+10;stream_started=None
                    while process.poll() is None and time.monotonic()<deadline:
                        if log.exists() and stream_started is None:stream_started=time.monotonic()
                        if scenario=="feedback_gap" and stream_started and time.monotonic()-stream_started>.35:
                            rclpy.spin_once(node,timeout_sec=.01);continue
                        msg=JointState();msg.header.stamp=node.get_clock().now().to_msg()
                        msg.name=[f'openarm_right_joint{i}' for i in range(1,8)]
                        msg.position=list(q)
                        if disturbed:msg.position[0]+=.05
                        msg.velocity=[0.]*7;pub.publish(msg)
                        rclpy.spin_once(node,timeout_sec=.01)
                    if process.poll() is None:
                        process.terminate();process.wait(timeout=5);raise AssertionError('Dry run did not finish')
                marker=Path(str(log)+'.completion.json')
                result={'scenario':scenario,'synthetic_feedback_disturbed':disturbed,'exit_code':process.returncode,
                    'completion':json.loads(marker.read_text()) if marker.exists() else None,
                    'execute':False,'ros_domain_id':176,'robot_commands':0}
                if scenario=='feedback_gap':
                    diagnostic=Path(str(log)+'.failure.json')
                    result['failure']=json.loads(diagnostic.read_text())
                    assert process.returncode!=0 and result['failure']['failure_type']=='feedback_stale'
                    assert result['failure']['feedback_age_s']>.1
                elif disturbed:assert process.returncode!=0 and not marker.exists(),(result,(folder/'process.log').read_text())
                else:assert process.returncode==0 and result['completion']['settled'] is True,(result,(folder/'process.log').read_text())
                results.append(result)
    finally:node.destroy_node();rclpy.shutdown()
    print(json.dumps(results,indent=2))


if __name__=='__main__':main()
