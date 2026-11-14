# 多样化官方能力补查（不计入 Agent benchmark 完成率）

“默认 G1 benchmark 只有 g1_walk_forward”不等于“官方只支持行走”。前一轮主要测试了单个预注册任务的 Agent 调用稳定性，没有覆盖全部现有能力。本次使用未修改的官方示例实际补跑以下功能，无新增 LLM 请求、无 Mock、无训练、无自编控制器。

| 官方示例 | 实际结果 | 证据 | 解释 |
|---|---|---|---|
| `examples/wbc/wbc_g1_composite.py` | 5 秒，前进 1.556 m，底座 z=0.744 m，手臂确实挥动 | [日志](g1_composite.log)、[视频](../../artifacts/g1_official_composite.mp4)、[抽帧](../../artifacts/g1_official_composite_frames.png) | 腿部为真实 WBC 权重，上肢为官方示例自带的 ScriptedArmWavePolicy；不是预训练上肢操作模型。这里只验证独立示例，尚未验证通过 Agent 原生工具直接选择这套示例上肢策略 |
| `examples/18_so101_pick_and_lift.py` | 方块抬高 149.4 mm | [日志](so101_pick.log)、[视频](../../artifacts/so101_official_pick.mp4)、[抽帧](../../artifacts/so101_official_pick_frames.png) | SO-101，不是 G1；使用官方 attach_bodies(mode=weld) 抓取辅助，不能宣称纯接触抓取成功 |
| `examples/14_save_state_and_perturb.py` | 2 N 上推使物体升高约 23 mm；恢复后高度差打印为 0；射线命中物体 | [日志](state_perturb_restore.log) | 展示真实物理扰动、保存/恢复与几何查询；该官方例子用 SO-100 场景，与 G1 的 benchmark 分开 |
| `examples/13_physics_introspection.py --robot unitree_g1` | G1 Jacobian、35×35 质量矩阵、逆动力学、能量查询成功 | [日志](g1_physics.log) | G1 非运动的物理查询能力 |

## 更合适的多样化 Agent 任务范围

下面是使用官方已有接口可以构造的任务组合，不将这些测试用例称为官方标准化多任务 benchmark：

| 类型 | 示例任务 | 官方接口 / 依据 | 判定方向 |
|---|---|---|---|
| 状态理解 | 查询当前高度、关节数量、速度，并区分目标与测量 | get_robot_state/get_state | 与真实状态数值比较 |
| 运动组合 | 前进、侧移、转向、减速，执行后决定下一段 | run_policy + WBC target_velocity；locomotion/scripted_g1.py | 位移、朝向、高度、残余速度 |
| 场景管理 | 添加指定物体，移动后查验，再删除 | add_object/move_object/get_body_state/remove_object | 物体存在、位置及操作顺序 |
| 相机与图像 | 选择或添加相机，保存指定视角 | add_camera/list_cameras/render | 相机名、PNG 文件、图像非空；视觉语义需另行验证 |
| 扰动与恢复 | 保存场景，施力，测位移，恢复并核验 | save_state/apply_force/step/load_state | qpos/qvel/time、物体位置恢复 |
| 几何查询 | 找到物体位置，测量射线命中与距离 | get_body_state/raycast/get_contacts | 与当前场景真值比对 |
| 错误纠正 | 错误关节名、配置字段、相机名后读取错误并修正 | 原生工具错误返回 | 真实错误、后续正确调用、不虚报成功 |
| 会话与持久化 | 多轮记住任务参数，恢复后继续查询 | Agent 历史、SnapshotSessionManager、harness_memory | 参数回忆和恢复记录 |
| SO-101 操作，可选独立轨道 | 接近、闭合、抓取辅助、抬升、放下 | 官方示例 18 的 move_to/set_gripper/attach_bodies/detach_bodies | 物体位移；必须标注抓取辅助 |

任务目标和成功条件可用官方 DeclarativeBenchmark 的 JSON/YAML 及已有 predicate 定义；这属于配置任务，不是开发新的机器人控制器。若要继续扩大评测，应把 G1 工具任务、G1 运动任务和其他机器人的操作任务分别统计，避免一个总完成率掩盖能力差异。

不能直接作出的推断：

- G1 能加载关节模型，不代表已有权重可以做任意抓取、开门、跳舞。
- 当前 CompositePolicy 例子里的脚本挥动，不证明 G1 已具备语言条件的上肢操作策略。
- 官方 pouring 示例 17 明确说明其当前场景中盖子在机械臂工作空间之外，策略评测预期全失败；它是可评分场景/物理机制示范，不能列为已可完成的 Agent 倒料任务。
- LIBERO、Meta-World 等名称出现在协议说明中，不等于当前安装已经有可直接用于 G1 的适配器、场景与匹配策略。

## 本次运行命令

```bash
MUJOCO_GL=egl STRANDS_MESH=false .venv/bin/python robots/examples/wbc/wbc_g1_composite.py --checkpoint checkpoints/wbc --duration 5 --vx 0.4 --mp4 artifacts/g1_official_composite.mp4
MUJOCO_GL=egl STRANDS_MESH=false .venv/bin/python robots/examples/18_so101_pick_and_lift.py --video artifacts/so101_official_pick.mp4
MUJOCO_GL=egl STRANDS_MESH=false .venv/bin/python robots/examples/14_save_state_and_perturb.py
MUJOCO_GL=egl STRANDS_MESH=false .venv/bin/python robots/examples/13_physics_introspection.py --robot unitree_g1
```

以上命令在 strands-repro/ 目录运行；实际运行日志保存在本目录。视频已解码并检查抽帧。官方核心源码工作区保持无修改。
