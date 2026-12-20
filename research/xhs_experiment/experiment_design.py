"""小红书专项研究·广告增量实验：样本量与 MDE（全部为模拟参数，非小红书真实数据）"""
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize
import math, json
P = NormalIndPower()
base = 0.020          # 模拟：holdout（不投放）用户 14 天内转化率
rel_lift = 0.10       # 模拟：希望检测的投放相对提升（增量）
ratio = 9             # 每个策略组内 投放:holdout = 90:10
es = proportion_effectsize(base*(1+rel_lift), base)
n_hold = P.solve_power(effect_size=es, alpha=0.05, power=0.8, ratio=ratio, alternative="two-sided")
n_hold = math.ceil(n_hold); n_arm = n_hold*(1+ratio)
# 两个策略组（现行定向 A、Uplift 定向 B）各需 n_arm；比较两组的增量差异需更大样本，这里给出“各组内增量可检测”的下限
daily = 400_000       # 模拟：每天进入实验的符合条件用户
days_enrol = math.ceil(2*n_arm/daily)
# 若检测相对提升 5%
es5 = proportion_effectsize(base*1.05, base)
n_hold5 = math.ceil(P.solve_power(effect_size=es5, alpha=0.05, power=0.8, ratio=ratio))
out = dict(baseline=base, rel_lift=rel_lift, ratio=f"{ratio}:1", holdout_per_arm=n_hold, users_per_arm=n_arm,
           total_users=2*n_arm, daily_eligible=daily, enrol_days=days_enrol,
           holdout_per_arm_5pct=n_hold5, users_per_arm_5pct=n_hold5*(1+ratio))
json.dump(out, open("outputs/experiment.json","w"), ensure_ascii=False, indent=1); print(out)
