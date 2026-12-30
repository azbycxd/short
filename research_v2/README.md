# 追强 01

[一页结论](结论.md) · [逐项差额与可执行性](逐项差额.md) · [分项核对](分项核对.md) · [模拟操作卡](模拟操作卡.md) · [真实案例](真实案例.md) · [正反情景手算](experiments/01/main_checks/成交情景手算.md)

复核期万元主账户有两次申报，均为同价。严格情景没有成交，净增 0 元，结论为证据不足。即使同价全成也只有两笔。

- [01 至 14 登记及结果](experiments/01/main/01至14结果.csv)、[账户结果](experiments/01/main/账户汇总_元.csv)、[复核漏斗](experiments/01/main/复核漏斗.csv)、[同机会配对](experiments/01/main/同机会配对_元.csv)、[排队未知的配对](experiments/01/main_checks/排队未知的配对.csv)、[同仓退出](experiments/01/main_checks/H持有退出控制.csv)
- [实验审查](实验审查.md)、[数据范围与缺口](数据范围与缺口.md)、[冻结与修订](版本记录.md)、[复跑说明](复跑说明.md)、[如何新增形态](如何新增形态.md)、[状态记录](STATUS.md)

通用接口在 core，复用特征在 features，第一种真实形态在 strategies/rebound_reaccel，实验编排与报告在 lab。金额以分入账，中文汇总按表头换算。

仓库保留程序、测试、配置、中文报告、汇总表和校验清单。原始行情、缓存和逐笔大表只保存在本地。完整工作区可在 `experiments/01/main_checks/` 查看 `账户成交归因_元.csv` 和 `复核委托双源.csv`。
