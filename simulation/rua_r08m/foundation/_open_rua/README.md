# Open-RUA execution scheduler

The scheduler and MIT LICENSE are unmodified upstream files from [Open-RUA/uni-robot-agent](https://github.com/Open-RUA/uni-robot-agent/tree/4736d8848c5f2b6ee12eaac4bd69ffd69044ada8). The upstream paths are uni_robot_agent/execution/scheduler.py (git blob 32583f1eb2435a62ae5d17918bbe21c8f906cfcb) and LICENSE (1c501172645f9ce7b9e835bc78afffaa1fbec1f5). Python standard library only. Local adapter code lives one directory above. Only read-side proposals enter this worker. Simulator and physical dispatch remain on the owning thread.
