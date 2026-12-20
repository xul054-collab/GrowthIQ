# 独立研究：内容平台广告增量实验的样本量计算（假设方案）

本目录只包含一个假设性实验设计的计算：组内增量检验与策略间增量效率检验的样本量 / MDE、蒙特卡洛功效核对，以及每千元增量转化差的分层 Bootstrap 置信区间示例。**所有参数（基线转化率 2.0%、相对提升 10%、每日 40 万符合条件用户、策略组内投放:holdout = 8:2 与 9:1 两种方案、B 比 A 多 0.1 pp 增量）均为模拟值**，不是任何平台的真实数据或实验结果；与 GrowthIQ 的 GA4、Criteo 数据无关联。

```bash
pip install statsmodels scipy numpy
python experiment_design.py   # 输出 outputs/experiment.json
```

方法：组内检验用两比例检验（Cohen's h，`statsmodels` NormalIndPower）；策略间检验用四个格子方差相加的正态近似，并用 4,000 次蒙特卡洛模拟核对功效。α = 0.05 双侧，功效 80%。
