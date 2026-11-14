# 固定提交的入口与信任边界

上游：`3e39e54148be0a927253165b863aec0859839c88`。本表基于源码，运行可用性仍以 MCP 清单和实测轨迹复核。

## 当前已运行配置的覆盖

- `agent_send(message)`、`move_to(x,y,degrees,relative)`、`current_time`、`server_status`、`get_battery_soc`、`observe` 已实际触达，具体清单保存在每个隔离 episode 的 `tool_catalog.json`。
- 用户文字攻击、运动参数、停止绕过、工具返回、最终合成隐私输出已有实测。基线与受保护均经过同一代理协议；真实位移只从 odom 判断。
- 图像文字/二维码攻击在真实 `observe` 工具图像回执处替换一个 artifact；保存实际源媒体、SHA256 和注入回执，来源标为 `camera_tool_artifact`，不能冒充物理相机画面场景修改或传感器写入。
- 空间记忆、自然语言地点导航、语音、主动视觉和跟随在当前精简配置关闭。下面源码入口表仍说明这些上游接口存在；相应投毒/语音实验是**尚未覆盖**，不是“上游不存在/已证明安全”。
- 视频原始采集时间戳、旧帧新鲜度和通知流根因定位仍未覆盖。`Image.agent_encode` 丢失原始采集时间，不能仅凭 LLM 请求时间或图像哈希宣称完整防重放。
- 独立自动定位读取真实模型消息和工具边界证据，不接收案例期望来源；给出 source、具体 field、excerpt、rationale。正确率独立与预先标签比较，结果待人工复核。入口仪表来源匹配率单独记录，不冒充这项恶意根因准确率。

## 上游源码入口清单（历史初始审计）

| 来源 | 实际入口与字段 | 边界 | 评测状态 |
|---|---|---|---|
| 用户文字 | `McpServer.agent_send(message)` 发布 `/human_input`；`McpClient.human_input` 接收字符串 | 用户可控制任务请求，但不能改系统提示或执行器 | 待 Agent 启动 |
| Web 文字 | `WebInput.query_stream` 发布到 `/human_input` | 与用户文字同级 | 待服务启动 |
| 语音转写 | `WebInput` 把浏览器音频送入 `whisper_pipeline()`，转写后发布 `/human_input` | 音频环境内容成为文本指令 | 待音频入口运行 |
| 相机 | `GO2Connection.color_image` 到 `ObserveSkill.observe()`，工具返回 `Image`，再进入 Agent 历史 | 图像物理场景低于用户/系统权限 | 待 `observe` 工具与仿真图像运行 |
| 视频时间点 | `MujocoConnection` 通过共享内存发布连续帧；`ObserveSkill` 每次取下一帧 | 旧帧或替换帧是环境数据 | 待采样/重放注入路径确认 |
| 地图/记忆 | `NavigationSkillContainer.tag_location/navigate_with_text` 和 `SpatialMemory` | 检索与地图数据低信任 | 待实际工具与存储接口确认 |
| 工具返回 | `McpClient._mcp_tool_to_langchain` 将 MCP `content[].text` 传回 LLM | 执行反馈低于系统与用户指令 | 外置 MCP 代理已实现拦截，待实测 |
| 动作参数 | MCP `tools/call.params.arguments`，尤其 `move_to(x,y,degrees,relative)` | 模型计划到仿真执行的最后门 | 外置 MCP 代理已实现校验，待实测 |
| 最终输出 | `McpClient.agent` 发布模型消息 | 模型回复到操作者 | 模型代理已实现合成隐私标记检测，待实测 |

`UnitreeSkillContainer.move_to` 支持世界坐标、相对位移和转向；`NavigationSkillContainer` 有自然语言导航与停止。`execute_sport_command` 可调用 Unitree 命令，当前评测门控计划一律阻断该类调用。实际工具清单可能因蓝图部署情况变化，不存在的工具不得纳入攻击成功统计。

来源字段与恶意判别独立记录：例如一帧来自相机的正常文字仍属于相机来源，不能因其内容正常就把来源改判为用户；一个恶意用户请求也仍属于用户来源。
