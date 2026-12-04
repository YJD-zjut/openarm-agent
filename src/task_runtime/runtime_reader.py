"""Read-only current process/CAN/ROS feedback provider. Never transmits CAN.

One passive receiver thread spans the session; per-stage readers do not restart
processes. This provider reports timestamps/status, it does not set motor gates.
Do not confuse a ROS controller's active state with a motor's enabled state.
"""
from copy import deepcopy
import hashlib,json,socket,struct,threading,time
from pathlib import Path


class PassiveRuntimeReader:
    def __init__(self,node,model,manifest,*,root,bus,read_timeout_s):
        import sys
        sys.path.insert(0,str(Path(root)/'scripts'))
        from analyze_mit_tracking_offline import decode_command,decode_feedback
        from sensor_msgs.msg import JointState
        self.node,self.model,self.timeout=node,model,read_timeout_s
        self.manifest=json.loads(Path(manifest).read_text())
        self.joints=None;self.actual={};self.commands={};self.lock=threading.Lock()
        self.failure=None;self.stop=threading.Event()
        from rosidl_runtime_py.convert import message_to_ordereddict
        def joint(msg):
            # Other publishers may emit finger-only/partial JointState messages.
            # They must not replace the complete right-arm planning snapshot.
            if not set(model.joint_names).issubset(msg.name):return
            with self.lock:self.joints=dict(message_to_ordereddict(msg))
        self.subscription=node.create_subscription(JointState,'/joint_states',joint,10)
        self.socket=socket.socket(socket.AF_CAN,socket.SOCK_RAW,socket.CAN_RAW)
        self.socket.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1)
        self.socket.bind((bus,));self.socket.settimeout(.05)
        def receive():
            try:
                while not self.stop.is_set():
                    try:frame=self.socket.recv(72)
                    except socket.timeout:continue
                    ident,size=struct.unpack_from('=IB',frame);ident&=0x1fffffff;data=frame[8:8+size]
                    if size!=8:continue
                    j=ident-16 if 17<=ident<=24 else ident
                    if not 1<=j<=8:continue
                    v,t=(45,54) if j<=2 else (10,28) if j<=4 else (30,10)
                    stamp=time.time_ns()
                    with self.lock:
                        if 17<=ident<=24 and data[0]&15==j:
                            self.actual[j]={'received_ns':stamp,**decode_feedback(data,v,t,j)}
                        elif 1<=ident<=8 and data[:7]!=b'\xff'*7:
                            self.commands[j]={'received_ns':stamp,**decode_command(data,v,t)}
            except Exception as exc:self.failure=str(exc)
        self.thread=threading.Thread(target=receive,daemon=True);self.thread.start()

    def _identity(self):
        lib=self.manifest['library'];matches=[]
        for maps in Path('/proc').glob('[0-9]*/maps'):
            try:
                if lib in maps.read_text():matches.append(int(maps.parent.name))
            except (FileNotFoundError,PermissionError,ProcessLookupError):continue
        if len(matches)!=1:raise RuntimeError('current_driver_identity_unresolved')
        return {'driver_pid':matches[0],'library':lib,
            'library_sha256':hashlib.sha256(Path(lib).read_bytes()).hexdigest(),
            'expected_library_sha256':self.manifest['library_sha256']}

    def __call__(self):
        import rclpy
        from controller_manager_msgs.srv import ListControllers
        end=time.monotonic()+self.timeout
        while time.monotonic()<end:
            if self.failure:raise RuntimeError(self.failure)
            with self.lock:
                ready=self.joints is not None and all(j in self.actual and j in self.commands for j in range(1,8))
            if ready:break
            rclpy.spin_once(self.node,timeout_sec=.02)
        else:raise RuntimeError('runtime_feedback_unavailable')
        with self.lock:
            joints=deepcopy(self.joints);actual=deepcopy(self.actual);commands=deepcopy(self.commands)
        actual_q=[actual[j]['q'] for j in range(1,8)]
        client=self.node.create_client(ListControllers,'/controller_manager/list_controllers')
        if not client.wait_for_service(timeout_sec=self.timeout):raise RuntimeError('controller_status_unavailable')
        future=client.call_async(ListControllers.Request());rclpy.spin_until_future_complete(self.node,future,timeout_sec=self.timeout)
        if not future.done() or future.result() is None:raise RuntimeError('controller_status_unavailable')
        controllers={c.name:c.state for c in future.result().controller};self.node.destroy_client(client)
        return {**self._identity(),'full_joint_state':joints,'actual_q':actual_q,
            'wire_q':[commands[j]['q'] for j in range(1,8)],'controllers':controllers,
            'T_base_tcp':self.model.forward(actual_q).tolist(),
            'motor_feedback':{str(k):v for k,v in actual.items()},
            'wire_feedback':{str(k):v for k,v in commands.items()},'CAN_sends':0,
            'feedback_source':'passive_CAN_plus_ROS_not_model_assumption'}

    def close(self):
        self.stop.set();self.thread.join(timeout=1);self.socket.close()
        self.node.destroy_subscription(self.subscription)
