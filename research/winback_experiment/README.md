# 独立研究：内容社区 push 唤端（沉睡用户召回）实验的样本量与功效（假设方案）

**所有参数均为模拟值**（holdout 7 日回访率 4.0%、策略 A 相对提升 10%、策略 B 比 A 多 0.2 pp 增量、每天新增 20 万沉睡用户、组内触达:holdout = 8:2 与 9:1），不是任何平台的真实数据或实验结果；与 GrowthIQ 的 GA4、Criteo 数据无关联。

内容：组内增量检验（触达 vs holdout）与策略间增量效率检验（B − A）的样本量，4,000 次蒙特卡洛功效核对，以及每千次触达增量回访差的分层 Bootstrap 置信区间示例。

```bash
pip install statsmodels scipy numpy
python winback_experiment.py   # 输出 outputs/winback_experiment.json
```
