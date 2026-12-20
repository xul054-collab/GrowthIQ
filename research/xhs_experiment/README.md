# 独立研究：内容平台广告增量实验的样本量计算（假设方案）

本目录只包含一个假设性实验设计的样本量 / MDE 计算。**所有参数（基线转化率 2.0%、相对提升 10%、每日 40 万符合条件用户、投放:holdout = 9:1）均为模拟值**，不是任何平台的真实数据或实验结果；与 GrowthIQ 的 GA4、Criteo 数据无关联。

```bash
pip install statsmodels
python experiment_design.py   # 输出 outputs/experiment.json
```

方法：两比例检验，Cohen's h 效应量，`statsmodels.stats.power.NormalIndPower`，α = 0.05 双侧，功效 80%。
