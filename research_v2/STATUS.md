# 追强 01 完成状态

已完成本机可执行回放，选定结论为证据不足。正式输出在 experiments/01/main 与 main_checks，旧版在 legacy，首轮结果保存在 run_v1。复核截止 2026-12-23，扩展至 12-29。沪深 300 同刻历史、盘口与真实排队、特殊交易状态仍有缺口。详见[缺口](数据范围与缺口.md)。没有挂起的采集、定时或后台任务。

- 已复现旧版，重建事件与模型，逐一跑完可用的 143 项分支或缺失状态。主版 2 次同价申报，严格代理 0 笔。14 项对照保留。
- 11 项测试通过。主回放 64 项，补充 21 项，空目录断网复算逐文件一致。独立核账 0 分差异，旧 3,927 项未变。
- 本地用 python -B -m lab run --config experiments/01/plan.json --resume 续跑。禁网完整复算用 python -B -m lab run --offline --verify。补充用 python -B verify_final.py offline_check。完整 PowerShell 命令和断点见[复跑说明](复跑说明.md)。

## 阶段日志

初期核对原快照、补数及沪深试跑后锁定首版。首次输出归档为 run_v1。2026-12-30 16:47 起为修订和复核，改动见[版本记录](版本记录.md)。

- 2026-12-30T16:34:41+08:00 experiments\01\frozen 已冻结规则、切分、试验和初版源码。下步运行 run --stage prepare，再用 run --resume。

- 2026-12-30T16:34:51+08:00 experiments\01\main 读取冻结配置与历史名录，核对输入可用性。

- 2026-12-30T16:36:30+08:00 experiments\01\main events 完成

- 2026-12-30T16:38:59+08:00 experiments\01\main features 完成

- 2026-12-30T16:39:23+08:00 experiments\01\main 读取冻结配置与历史名录，核对输入可用性。

- 2026-12-30T16:39:51+08:00 experiments\01\main watch 完成

- 2026-12-30T16:42:15+08:00 experiments\01\main inputs 完成

- 2026-12-30T16:44:28+08:00 experiments\01\main accounts 完成

- 2026-12-30T16:45:25+08:00 experiments\01\main pairs 完成

- 2026-12-30T16:45:47+08:00 experiments\01\main audit 完成

- 2026-12-30T16:47:17+08:00 experiments\01\main 读取冻结配置与历史名录，核对输入可用性。

- 2026-12-30T16:48:29+08:00 experiments\01\offline_check 读取冻结配置与历史名录，核对输入可用性。

- 2026-12-30T16:48:54+08:00 experiments\01\main inputs 完成

- 2026-12-30T16:49:34+08:00 experiments\01\offline_check events 完成

- 2026-12-30T16:49:53+08:00 experiments\01\main accounts 完成

- 2026-12-30T16:50:24+08:00 experiments\01\main pairs 完成

- 2026-12-30T16:50:32+08:00 experiments\01\main audit 完成

- 2026-12-30T16:50:33+08:00 experiments\01\main report 完成

- 2026-12-30T16:50:38+08:00 experiments\01\offline_check features 完成

- 2026-12-30T16:51:00+08:00 experiments\01\offline_check watch 完成

- 2026-12-30T16:52:12+08:00 experiments\01\offline_check inputs 完成

- 2026-12-30T16:53:05+08:00 experiments\01\offline_check accounts 完成

- 2026-12-30T16:53:35+08:00 experiments\01\offline_check pairs 完成

- 2026-12-30T16:53:43+08:00 experiments\01\offline_check audit 完成

- 2026-12-30T16:53:44+08:00 experiments\01\offline_check report 完成

- 2026-12-30T16:53:46+08:00 experiments\01\offline_check 离线独立重跑通过，校验表数 64
