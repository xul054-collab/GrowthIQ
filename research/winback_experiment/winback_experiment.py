"""独立研究·内容平台沉睡用户召回实验：样本量、MDE、策略间功效与 Bootstrap 置信区间示例。
所有参数均为模拟值，不是任何平台的真实数据或实验结果。"""
import json, math
import numpy as np
from scipy.stats import norm
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize

ALPHA, POWER = 0.05, 0.80
Z = norm.ppf(1 - ALPHA / 2) + norm.ppf(POWER)
P_HOLD = 0.040            # 模拟：沉睡用户（30 天未打开）holdout 的 7 日回访率
P_TREAT_A = 0.044         # 模拟：策略 A（规则召回）触达组 7 日回访率（相对 +10%）
DELTA_BA = 0.002          # 模拟：B（Uplift 召回）比 A 多 0.2 pp 增量（B 增量为 A 的 1.5 倍）
DAILY = 200_000           # 模拟：每天新进入实验的沉睡用户

def within_n(holdout_share):
    """检验一：策略组内 投放 vs holdout，增量是否 > 0（两比例检验，Cohen's h）"""
    ratio = (1 - holdout_share) / holdout_share
    es = proportion_effectsize(P_TREAT_A, P_HOLD)
    n_h = math.ceil(NormalIndPower().solve_power(effect_size=es, alpha=ALPHA, power=POWER, ratio=ratio))
    return n_h, math.ceil(n_h * (1 + ratio))

def between_n(holdout_share):
    """检验二：策略间 增量差 (pB_t - pB_h) - (pA_t - pA_h)，四个格子方差相加（正态近似）"""
    pBt = P_TREAT_A + DELTA_BA
    v = (P_TREAT_A * (1 - P_TREAT_A) + pBt * (1 - pBt)) / (1 - holdout_share) \
        + 2 * P_HOLD * (1 - P_HOLD) / holdout_share
    return math.ceil(Z ** 2 * v / DELTA_BA ** 2)   # 每个策略组的用户数

def sim_power(n, h, reps=4000, seed=1):
    """蒙特卡洛核对检验二的功效"""
    rng = np.random.default_rng(seed); nt, nh = round(n * (1 - h)), round(n * h)
    pBt = P_TREAT_A + DELTA_BA
    ca, ha = rng.binomial(nt, P_TREAT_A, reps) / nt, rng.binomial(nh, P_HOLD, reps) / nh
    cb, hb = rng.binomial(nt, pBt, reps) / nt, rng.binomial(nh, P_HOLD, reps) / nh
    d = (cb - hb) - (ca - ha)
    se = np.sqrt(ca*(1-ca)/nt + ha*(1-ha)/nh + cb*(1-cb)/nt + hb*(1-hb)/nh)
    return float(np.mean(np.abs(d / se) > norm.ppf(1 - ALPHA / 2)))

def bootstrap_demo(n, h, spend=1_000_000, B=2000, seed=7):
    """Bootstrap 示例：在一份模拟实验结果上，按 4 个格子分别有放回重抽用户
    （二元结果下等价于 Binomial(n, p̂) 抽样），计算每千次触达增量回访差的 95% 百分位区间。
    两组花费相同（spend 为各组实际花费，视为已知常数）。"""
    rng = np.random.default_rng(seed); nt, nh = round(n * (1 - h)), round(n * h)
    obs = {k: rng.binomial(m, p) for k, m, p in
           [("At", nt, P_TREAT_A), ("Ah", nh, P_HOLD), ("Bt", nt, P_TREAT_A + DELTA_BA), ("Bh", nh, P_HOLD)]}
    def per_k(ct, ch): return (ct / nt - ch / nh) * 1000   # 每千次触达的增量回访人数（两组触达人数相同）
    point = per_k(obs["Bt"], obs["Bh"]) - per_k(obs["At"], obs["Ah"])
    bs = per_k(rng.binomial(nt, obs["Bt"]/nt, B), rng.binomial(nh, obs["Bh"]/nh, B)) \
       - per_k(rng.binomial(nt, obs["At"]/nt, B), rng.binomial(nh, obs["Ah"]/nh, B))
    lo, hi = np.percentile(bs, [2.5, 97.5])
    return round(float(point), 3), [round(float(lo), 3), round(float(hi), 3)]

out = {"params(simulated)": dict(p_holdout=P_HOLD, p_treat_A=P_TREAT_A, delta_B_minus_A_pp=DELTA_BA*100,
                                 alpha=ALPHA, power=POWER, daily_eligible=DAILY)}
for h in (0.10, 0.20):
    nh, nw = within_n(h); nb = between_n(h)
    out[f"holdout_{int(h*100)}pct"] = dict(
        within_holdout=nh, within_users_per_strategy=nw,
        between_users_per_strategy=nb, between_total=2 * nb,
        enrol_days=math.ceil(2 * nb / DAILY), simulated_power=sim_power(nb, h))
out["bootstrap_demo_holdout20"] = dict(zip(["point_per_1000_touches", "ci95"], bootstrap_demo(between_n(0.20), 0.20)))
json.dump(out, open("outputs/winback_experiment.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
