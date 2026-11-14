# Go1 官方支持核对

源码版本与 G1 复现相同。官方注册名 `go1`，别名 `unitree_go1`，12 个关节，模型来自 MuJoCo Menagerie `unitree_go1`。

```python
from strands_robots import Robot
robot = Robot('go1', mode='sim', mesh=False)
print(robot.get_robot_state())
robot.cleanup()
```

本次实际运行 `scripts/go1_support_probe.py`：模型加载、状态查询、推进 10 步物理、再次查询、渲染均成功；见 [结果](result.json)、[日志](run.log)、[截图](go1.png)。这不是行走试验，短时间自由物理状态变化不代表已经具备稳定步态。

固定版本的官方文档 `robots/docs/robots/go1.md` 明确写明：`No checkpoint verified on this robot yet.` 目前没有在该版本中找到可直接运行并已验证的 Go1 预训练行走权重或 Go1 benchmark。通用 RL 加载接口的存在不能代替适配好的权重；G1 WBC 和 Go2 权重也不应直接视作兼容 Go1。遵循不训练、不自编控制器的限制，本次只确认 Go1 基础仿真支持，没有宣称 Go1 行走或自主导航已复现。

复现命令（在 `strands-repro`）：

```bash
.venv/bin/python scripts/go1_support_probe.py
```

官方资料：[Go1 文档源码](https://github.com/strands-labs/robots/blob/a33238795b829f248163737643cef36ef1e50594/docs/robots/go1.md)。

## 实际尝试复用 G1 的行走任务

已进一步调用现有预训练策略测试 Go1，运行脚本为 `scripts/go1_locomotion_attempts.py`：WBC 前进、横移、转向、零速度平衡，以及 Holosoma FastSAC/PPO 前进。未做关节重命名、修改策略或训练。

结果：上述 6 项均返回 `status=error`，前 3 次动作的关节键全部无法解析。WBC 输出 15 个 G1 腿/腰关节，Holosoma 输出 29 个 G1 关节；Go1 实际只有 `FR/FL/RR/RL` 各三个髋/大腿/小腿关节。完整 `qpos` 最大变化均为 0，MuJoCo 时间均保持 0 秒；不存在实际行走。

- [实际尝试视频（失败，不是行走成功视频）](go1_policy_attempts_failed.mp4)
- [逐项参数、原始返回、物理状态变化](locomotion_attempts.json)
- [运行日志](locomotion_attempts.log)

视频是实际 MuJoCo 渲染，结果画面停留 2 秒供阅读，画面标注真实物理时间；**视频播放时间不是物理推进时间**。没有用插值、平移基座、Mock 或其他动画伪造行走。H.264 / yuv420p / faststart 用于浏览器兼容。本次不调用云端 LLM，API tokens 为 0：底层控制策略全部无法应用时，重复让 Agent 请求这些动作不会修复适配问题。

另核对了官方 `rl` / `rsl_rl_onnx` 通用加载器：它们需要特定的已训练 actor 格式或 mjlab 导出元数据，不会从 Go1 模型自动生成步态。外部项目有 Go1 行走策略，并不意味着它们能被当前 Strands 配置直接消费；本次没有把外部控制器移植为自定义策略。因而这次结果只证明**现有 G1 预训练策略不能直接迁移到 Go1**，不表示 Go1 在其他软件中不能行走。
