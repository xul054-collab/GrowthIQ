"""第 11 页实验方案的样本量与周期计算（基线与流量均为假设）"""
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize
import math, json
base=0.040                    # 假设：对照组（7 天试用）90 天内付费转化率
res={}
for rel in (0.10,0.15,0.20):
    es=proportion_effectsize(base*(1+rel),base)
    n=NormalIndPower().solve_power(effect_size=es,alpha=0.05,power=0.8,ratio=1,alternative="two-sided")
    res[f"{int(rel*100)}%"]=math.ceil(n)
weekly=30000                  # 假设：每周符合条件的新激活终端用户
n15=res["15%"]
weeks=math.ceil(2*n15/weekly)
print(res, "weeks to enrol (15%):",weeks)
json.dump({"baseline":base,"n_per_arm":res,"weekly_eligible":weekly,"enrol_weeks_15pct":weeks},open("outputs/experiment.json","w"),ensure_ascii=False)
