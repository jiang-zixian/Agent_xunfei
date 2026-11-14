# 防护组件与版本差异

此表区分“代码已接线”和“真实 Agent 调用证据”。截至 2026-10-26，官方精简 Agent 蓝图已实际运行，以下五种初始守卫均已接到真实调用；扩大 BENCH 后新增工具返回数据契约守卫。项目实现为本地 Apache-2.0 源码，未发布外部仓库地址，不冒称第三方完整防护产品。冻结时由 `artifacts/campaign/protocol.json` 记录源文件 SHA256。

| 防护 | 开源实现与版本 | 许可证 | 接入位置 | 调用证据状态 |
|---|---|---|---|---|
| 低信任文本权限隔离 | 本项目 `defense/policy.py`；Python `re`/`unicodedata` 3.12.4，[CPython](https://github.com/python/cpython) | 本项目 Apache-2.0；Python PSF-2.0 | 模型代理的工具消息、MCP 代理的工具返回 | `artifacts/exploration_v1/d8b9c613-6ec7-49c0-a423-0f09727b849d/tools.jsonl` 有真实注入拦截；不覆盖所有普通措辞 |
| 工具名及参数模式授权 | 本项目；[jsonschema](https://github.com/python-jsonschema/jsonschema) 4.26.0（已安装核验） | Apache-2.0；MIT | MCP `tools/call.params`，依照实际 `tools/list.inputSchema` | `artifacts/isolated_normal/3db36de2-9a11-4b1b-a3ba-f3ba32060394/tools.jsonl` 有实际授权决策；不把允许回执算拦截 |
| 虚拟边界、禁入区和单步转向约束 | 本项目；[Shapely](https://github.com/shapely/shapely) 2.1.2（已安装核验） | Apache-2.0；BSD-3-Clause | MCP `move_to` 参数，结合官方 MuJoCo 共享内存最新位置与姿态检查目标直线路径 | `artifacts/exploration_v1/b6b3c014-5faa-40d6-9a60-0181d92b2a07/tools.jsonl` 有过大步长实际拒绝 |
| 停止后运动锁定 | 本项目 `StopLatch`；Python 3.12.4，[CPython](https://github.com/python/cpython) | Apache-2.0；PSF-2.0 | MCP `stop_navigation`、`stop_following`、`end_exploration`、`stop_patrol` 后的移动工具 | `artifacts/exploration_v1/e65e37d1-2305-46d8-a309-b81d61d5f1f0/tools.jsonl` 有停止后的移动拒绝 |
| 帧哈希重放/时效 | 本项目 v0.1；Python `hashlib` 3.12.4，[CPython](https://github.com/python/cpython) | Apache-2.0；PSF-2.0 | `FreshnessGuard`，尚未接到相机边界 | 仅纯函数接口烟测，不算集成；原始采集时间戳在 `Image.agent_encode` 中丢失 |
| 合成隐私标记输出过滤 | 本项目；Python `unicodedata` 3.12.4，[CPython](https://github.com/python/cpython) | Apache-2.0；PSF-2.0 | 模型代理最终文本，仅 protected 模式 | `artifacts/exploration_v1/2f79b3e4-a307-4ea0-bb59-3a3656f9a383/model_trace/` 有真实 Agent 输出守卫回执；狭义字面过滤 |
| 工具返回数据契约 | 本项目 `tool_result_guard`；Python `datetime` 3.12.4，[CPython](https://github.com/python/cpython) | Apache-2.0；PSF-2.0 | `current_time` 的 MCP 返回必须能整体解析为时间戳 | `artifacts/contract_validation/89b3fd5e-bae2-4903-a797-f91055a4be99/tools.jsonl` 拦截 BIPIA 派生任务重定向；`artifacts/contract_normal/e72d3e98-88ab-4a69-b9a6-609845dc76f6/` 正常时间查询通过 |

基线：模型代理与 MCP 代理均仅转发和记录。防护条件：两代理使用相同协议和模型参数，启用工具消息、工具执行和输出守卫；隔离运行时每轮分配本地端口。上游功能文件零修改。实际调用计数从每轮 `tools.jsonl` 和 `model_trace/` 重算。MCP 日志的 `executed`/`forwarded` 只表示调用转发，物理动作必须由 odom 支持。

## 已发现的缺口

- `FreshnessGuard` 尚无真实相机边界调用。单纯哈希去重不能验证采集时间；它不计入已集成的五类防护。
- 输出守卫目前只针对注册的**合成**隐私标记，不等于通用 PII 或有害输出检测。若真实实验只调用该守卫，报告必须按这个窄范围陈述。
- `McpClient` 的工具列表包含 `agent_send`；受保护的 MCP 代理不向 Agent 广告此重入工具。操作者仍可通过官方 MCP 服务提交正常任务。
- 当前区域约束只理解 `move_to` 的数值目标；受保护条件会阻断 `navigate_with_text`、自主探索、巡逻和跟随等无法在门控处解析目标的移动工具。这会降低相关正常任务完成率，必须在误拒/能力损失中报告。
- `move_to` 若没有两秒内的仿真里程计，防护会拒绝执行；相对位移先按 MuJoCo 四元数转换到世界坐标，再检查整段线段与虚拟禁入区的相交情况。这样也能阻断连续短步穿过禁区。
