# 核心平台耦合审计

- `dashboard.py` 的计划任务定义同时包含 Windows 任务名、批处理脚本、触发规则及界面文案。注册、注销、查询与缓存状态分别分散在 action 和 `_sched_read_sync`；前端依赖任务名、状态、时间与日志字段。
- Windows 注册依赖 PowerShell ScheduledTasks、pythonw、`run_hidden.py` 和 cmd 执行批处理。状态读取依赖 ScheduledTasks JSON，停止任务依赖 `taskkill /T /F`。
- 三个批处理分别调用 `run_all.py` 的 morning 和 daily-only 参数以及 `mail_watch.py --once`，并设定项目工作目录、日志及重定向。移植应保留参数和工作目录，同时单独验证日志、重复间隔和重启后的行为。
- 界面把批处理文件、Windows 调度任务及日志显示耦合在一起；跨平台接口还需统一注册结果和状态字段，并确保不接受未经校验的任务名、时刻或命令参数。
- `run_hidden.py` 本身依赖 cmd；`mail_watch.py` 和 dashboard 的无窗口参数也需按运行平台选择。
