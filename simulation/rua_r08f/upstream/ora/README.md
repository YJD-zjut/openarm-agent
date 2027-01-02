# Fast-RUA / ORA

Unmodified files from [ORA ccd1801e](https://github.com/fast-rua/ORA/tree/ccd1801ebec262ad5764af163519c14260c943a4). Original authors and terms in LICENSE and NOTICE. CAPX_LICENSE.txt retained for the upstream planner attribution. No third-party simulator, robot model, training data, service or benchmark is bundled.

- [ora/environment/controllers](https://github.com/fast-rua/ORA/tree/ccd1801ebec262ad5764af163519c14260c943a4/ora/environment/controllers) provides depth_world.py, depth_world_inputs.py, depth_load.py, depth_esdf.py, libero_osc.py and osc_transit.py.
- [ora/environment/planners/curobo_v2/path_clearance.py](https://github.com/fast-rua/ORA/blob/ccd1801ebec262ad5764af163519c14260c943a4/ora/environment/planners/curobo_v2/path_clearance.py) provides sampled sphere clearance independent of the CUDA solver.
- [ora/agent/toolkit/lib/motion_plan](https://github.com/fast-rua/ORA/tree/ccd1801ebec262ad5764af163519c14260c943a4/ora/agent/toolkit/lib/motion_plan) provides paths.py and route.py.
- [The original Franka v4 profile](https://github.com/fast-rua/ORA/blob/ccd1801ebec262ad5764af163519c14260c943a4/ora/policy/embodiments/franka-panda/motion-profile-v4.json) accompanies the controller reference. Its numerical limits are source evidence only, never an authorization to change the local simulation controller.

The source files were grouped in this folder with their original relative imports intact. [F255](../../F255/report.json) tested the pinned upstream tree in its original layout. The local integration and its evidence are separate. The dependency here is NumPy. Licensing of standalone platform installations remains external.
