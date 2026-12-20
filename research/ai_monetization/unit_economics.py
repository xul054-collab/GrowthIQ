"""
AI 订阅产品单位经济模型（独立研究 · 模拟分析）
所有参数均为假设，不代表阶跃星辰或任何公司的真实经营数据。
推理成本以阶跃星辰开放平台公开 API 标价为参照（官方定价页，人民币/百万 tokens，查询日期 2026-12-19）。
公开标价是对外售价，不等于阶跃内部真实推理成本（未公开）；模型用“自有推理成本系数”作假设。
运行：python unit_economics.py  → 输出 outputs/*.csv 与 img/u_*.png
"""
import os, json, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
for f in ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc","/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"]:
    if os.path.exists(f): fm.fontManager.addfont(f)
plt.rcParams.update({"font.family":"Noto Sans CJK SC","font.size":9.5,"axes.spines.top":False,"axes.spines.right":False,
  "axes.edgecolor":"#8A94A6","figure.dpi":220,"axes.titlesize":10,"axes.titleweight":"bold","axes.titlelocation":"left"})
B="#1F5AA6"; D="#1F2937"; M="#8A94A6"; L="#D6DEEA"; R="#C2410C"
os.makedirs("outputs",exist_ok=True); os.makedirs("img",exist_ok=True)

# ---------- 公开价格参照（官方 API 标价，元/百万 tokens；输入:输出 = 3:1 加权） ----------
FLASH = (3*0.7 + 2.1)/4      # step-3.5-flash：输入 0.7、输出 2.1  → 1.05
FLAG  = (3*7 + 20)/4         # step-5：输入 7、输出 20（与 step-5-preview 同价） → 10.25

TIERS = {  # 假设套餐（独立研究）
  "免费版":     dict(price=0,   tokens=0.4, flag_share=0.00),
  "个人专业版": dict(price=39,  tokens=4.0, flag_share=0.15),
  "高频用户版": dict(price=129, tokens=20.0,flag_share=0.35),
}
SCEN = {  # 三情景假设
  "保守": dict(pay_rate=0.020, high_mix=0.15, churn=0.12, cost_k=1.00, token_x=1.25, channel=0.20, price_factor=0.94, cac=180),
  "基准": dict(pay_rate=0.035, high_mix=0.20, churn=0.08, cost_k=0.60, token_x=1.00, channel=0.15, price_factor=0.94, cac=120),
  "乐观": dict(pay_rate=0.060, high_mix=0.25, churn=0.05, cost_k=0.40, token_x=0.90, channel=0.12, price_factor=0.94, cac=80),
}

def cost_per_user(tier, s):
    t = TIERS[tier]; tok = t["tokens"]*s["token_x"]
    return tok*((1-t["flag_share"])*FLASH + t["flag_share"]*FLAG)*s["cost_k"]

def run(s):
    p, h = s["pay_rate"], s["high_mix"]
    mix = {"个人专业版":1-h, "高频用户版":h}
    gross = {k: TIERS[k]["price"]*s["price_factor"] for k in mix}          # 实收（含年付折扣）
    net   = {k: gross[k]*(1-s["channel"]) for k in mix}                    # 扣渠道分成
    cpaid = {k: cost_per_user(k,s) for k in mix}
    arppu = sum(mix[k]*gross[k] for k in mix)
    arpu  = p*arppu
    rev_net = p*sum(mix[k]*net[k] for k in mix)
    c_paid  = p*sum(mix[k]*cpaid[k] for k in mix)
    c_free  = (1-p)*cost_per_user("免费版",s)
    channel = arpu - rev_net
    gp = rev_net - c_paid - c_free
    contrib_payer = sum(mix[k]*(net[k]-cpaid[k]) for k in mix)             # 付费用户口径：每付费用户月贡献（不含免费用户成本）
    ltv = contrib_payer/s["churn"]
    contrib_platform = gp/p                                                # 全平台口径：每付费用户分摊免费用户推理成本后的月贡献
    ltv_p = contrib_platform/s["churn"]
    return dict(付费率=p, ARPU=arpu, ARPPU=arppu, 月流失率=s["churn"], 续费率=1-s["churn"],
                每千MAU实收=arpu*1000, 每千MAU渠道分成=channel*1000, 每千MAU付费用户推理成本=c_paid*1000,
                每千MAU免费用户推理成本=c_free*1000, 每千MAU毛利=gp*1000, 毛利率=gp/arpu,
                专业版单用户毛利率=(net["个人专业版"]-cpaid["个人专业版"])/gross["个人专业版"],
                高频版单用户毛利率=(net["高频用户版"]-cpaid["高频用户版"])/gross["高频用户版"],
                每付费用户月贡献=contrib_payer, LTV=ltv, CAC=s["cac"], LTV_CAC=ltv/s["cac"], 回收期_月=s["cac"]/contrib_payer,
                全平台每付费用户月贡献=contrib_platform, 全平台LTV=ltv_p, 全平台LTV_CAC=ltv_p/s["cac"],
                全平台回收期_月=(s["cac"]/contrib_platform if contrib_platform>0 else float("inf")))

res = pd.DataFrame({k: run(v) for k,v in SCEN.items()}).T
res.to_csv("outputs/scenarios.csv", encoding="utf-8-sig")
print(res.round(3).T.to_string())

# ---------- 图 1：三情景每千 MAU 月度损益 ----------
fig,ax=plt.subplots(figsize=(6.4,2.6))
cols=["每千MAU实收","每千MAU渠道分成","每千MAU付费用户推理成本","每千MAU免费用户推理成本","每千MAU毛利"]
lab=["实收","渠道分成","付费用户推理成本","免费用户推理成本","毛利"]; colr=[D,M,"#7A99C9",L,B]
x=np.arange(3); w=0.16
for i,(c,l,cc) in enumerate(zip(cols,lab,colr)):
    v=res[c].values; ax.bar(x+(i-2)*w,v,w,color=cc,label=l)
    for xi,vi in zip(x+(i-2)*w,v): ax.text(xi,vi+40 if vi>=0 else vi-190,f"{vi:,.0f}",ha="center",fontsize=6.8)
ax.set_xticks(x); ax.set_xticklabels([f"{k}\n付费率 {res.loc[k,'付费率']*100:.1f}% · 毛利率 {res.loc[k,'毛利率']*100:.0f}%" for k in res.index],fontsize=8.5)
ax.set_ylabel("元 / 每 1,000 MAU / 月"); ax.set_ylim(-420,3900); ax.legend(fontsize=7.5,frameon=False,ncol=5,loc="upper left",bbox_to_anchor=(0,1.16))
fig.tight_layout(); fig.savefig("img/u_scenarios.png"); plt.close(fig)

# ---------- 图 2：专业版单用户毛利率 = f(价格, 月均 token) ----------
base=SCEN["基准"]; prices=np.arange(19,80,10); toks=np.array([1,2,4,6,8,12])
Z=np.zeros((len(toks),len(prices)))
for i,t in enumerate(toks):
    for j,pz in enumerate(prices):
        g=pz*base["price_factor"]; n=g*(1-base["channel"])
        c=t*((1-0.15)*FLASH+0.15*FLAG)*base["cost_k"]
        Z[i,j]=(n-c)/g
fig,ax=plt.subplots(figsize=(3.6,2.35))
im=ax.imshow(Z*100,cmap="RdBu",vmin=-60,vmax=90,aspect="auto",origin="lower")
for i in range(len(toks)):
    for j in range(len(prices)):
        v=Z[i,j]*100; ax.text(j,i,f"{v:.0f}",ha="center",va="center",fontsize=7.5,color="white" if abs(v-15)>45 else D)
ax.set_xticks(range(len(prices))); ax.set_xticklabels([f"¥{p}" for p in prices],fontsize=8)
ax.set_yticks(range(len(toks))); ax.set_yticklabels([f"{t}M" for t in toks],fontsize=8)
ax.set_xlabel("专业版月价格"); ax.set_ylabel("每用户月均 tokens")
ax.set_title("专业版单用户毛利率（%）",fontsize=9.5)
fig.tight_layout(); fig.savefig("img/u_heat.png"); plt.close(fig)

# ---------- 图 3：龙卷风图，每千 MAU 月毛利对 ±30% 的敏感性 ----------
gp0=run(base)["每千MAU毛利"]
drivers=[("付费率","pay_rate"),("月均 token 用量","token_x"),("自有推理成本系数","cost_k"),("渠道分成比例","channel"),("高频版占付费用户比例","high_mix")]
rows=[]
for name,key in drivers:
    lo=dict(base); hi=dict(base); lo[key]=base[key]*0.7; hi[key]=base[key]*1.3
    rows.append((name,run(lo)["每千MAU毛利"]-gp0,run(hi)["每千MAU毛利"]-gp0))
# 价格（两档同时 ±30%）
def run_price(f):
    old={k:TIERS[k]["price"] for k in TIERS}
    for k in TIERS: TIERS[k]["price"]=old[k]*f
    r=run(base)["每千MAU毛利"]
    for k in TIERS: TIERS[k]["price"]=old[k]
    return r
rows.append(("套餐价格（两档同时）",run_price(0.7)-gp0,run_price(1.3)-gp0))
rows.sort(key=lambda r:max(abs(r[1]),abs(r[2])))
pd.DataFrame(rows,columns=["驱动因素","-30%时变化","+30%时变化"]).to_csv("outputs/tornado.csv",index=False,encoding="utf-8-sig")
fig,ax=plt.subplots(figsize=(3.7,2.35))
for i,(n,a,b) in enumerate(rows):
    ax.barh(i,a,color=M,height=.55); ax.barh(i,b,color=B,height=.55)
    ax.text(min(a,b)-15,i,f"{min(a,b):+.0f}",va="center",ha="right",fontsize=7)
    ax.text(max(a,b)+15,i,f"{max(a,b):+.0f}",va="center",ha="left",fontsize=7)
ax.axvline(0,color=D,lw=.8); ax.set_yticks(range(len(rows))); ax.set_yticklabels([r[0] for r in rows],fontsize=8)
ax.set_xlim(-720,720); ax.set_xlabel(f"每千 MAU 月毛利变化（元，基准 {gp0:,.0f}）",fontsize=8)
ax.set_title("单因素 ±30%：灰 −30%，蓝 +30%",fontsize=9.5)
fig.tight_layout(); fig.savefig("img/u_tornado.png"); plt.close(fig)

# ---------- 图 4：付费意愿模拟（Van Westendorp 前的需求曲线示意） ----------
rng=np.random.default_rng(7)
seg={"轻度用户":(0.60,8,0.9),"效率型用户":(0.30,35,0.6),"重度用户":(0.10,120,0.6)}   # 占比、WTP 中位数（元/月）、对数标准差
wtp=np.concatenate([rng.lognormal(np.log(m),s,int(10000*w)) for w,m,s in seg.values()])
grid=np.arange(9,100,1); take=np.array([(wtp>=p).mean() for p in grid]); revenue=grid*take
best=int(grid[revenue.argmax()])
pd.DataFrame({"价格":grid,"愿付比例":take,"每用户收入":revenue}).to_csv("outputs/wtp_sim.csv",index=False,encoding="utf-8-sig")
fig,ax=plt.subplots(figsize=(6.4,2.5))
ax.plot(grid,take*100,color=D,lw=1.6,label="愿意以该价格购买的用户比例（左轴）")
ax2=ax.twinx(); ax2.plot(grid,revenue,color=B,lw=1.8,label="每位用户的期望收入（右轴）"); ax2.spines["top"].set_visible(False)
ax2.axvline(best,color=B,ls="--",lw=.9); ax2.set_ylim(revenue.min()*0.95,revenue.max()*1.10); ax2.text(best+1.5,revenue.max()*1.045,f"模拟收入最高点 ¥{best}",color=B,fontsize=8)
ax.set_xlabel("单一付费档月价格（元）"); ax.set_ylabel("愿付比例（%）"); ax2.set_ylabel("元 / 用户")
h1,l1=ax.get_legend_handles_labels(); h2,l2=ax2.get_legend_handles_labels(); ax.legend(h1+h2,l1+l2,fontsize=7.5,frameon=False,loc="upper center",bbox_to_anchor=(0.5,1.22),ncol=2)
fig.tight_layout(); fig.savefig("img/u_wtp.png"); plt.close(fig)
json.dump({"FLASH_blended":FLASH,"FLAG_blended":FLAG,"wtp_best_price":best,"cost_per_user_base":{k:cost_per_user(k,base) for k in TIERS}},open("outputs/params.json","w"),ensure_ascii=False,indent=1)
print("best",best, {k:round(cost_per_user(k,base),2) for k in TIERS})
