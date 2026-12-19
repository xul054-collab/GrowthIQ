# 验收数值：不加任何筛选时，Power BI 里应该看到的值

已用 pandas 对导出的 CSV 重新计算核对（行数、主键唯一、外键全部匹配，下列数值逐项一致）。来源：同一份数据在 BigQuery 中的计算结果（`reports/` 和 `reports/analysis/`）。Power BI 里显示的数和下表对不上，就说明字段类型、关系或 DAX 有问题。

## 1. 总体（不加任何筛选）
| 度量值 | 期望值 |
|---|---|
| Sessions | 360,129 |
| Users | 270,154 |
| New Users | 270,154 |
| Orders | 4,466 |
| Revenue | $308,830 |
| Buyers | 3,713 |
| AOV | $69.15 |
| Session Conversion Rate | 1.35%（4,848 / 360,129） |
| View Rate | 21.39% |
| Add to Cart Rate | 4.22% |
| Repeat Buyers / Repeat Rate | 440 / 11.85% |
| Next-day Repeat Buyers / Rate | 187 / 5.04%（BigQuery 中为 186 / 5.01%。差 1 人是因为有一笔订单间隔为 0.9996 天，导出 CSV 时四舍五入成了 1.000，所以在 Power BI 里被算作“隔天及以后”） |
| Product Revenue | $308,751（比 Revenue 少 $79，这是正常的） |
| RFM Buyers | 3,713 |

## 2. 按设备（第 2 页表格）
| 设备 | Session Conversion Rate |
|---|---|
| Desktop | 1.32% |
| Mobile | 1.39% |
| Tablet | 1.30% |

## 3. 按渠道（第 4 页表格）
| channel_group | Sessions | CVR | CI Low | CI High | Revenue |
|---|---|---|---|---|---|
| Self-referral | 56,491 | 2.53% | 2.40% | 2.66% | $99,005 |
| Organic Search | 103,039 | 1.61% | 1.54% | 1.69% | $98,377 |
| Referral | 27,290 | 3.89% | 3.66% | 4.12% | $67,324 |
| Direct | 37,786 | 0.81% | 0.72% | 0.91% | $20,440 |
| Obfuscated | 31,772 | 1.00% | 0.90% | 1.12% | $18,886 |
| Paid Search | 7,672 | 0.61% | 0.46% | 0.81% | $2,960 |
| Email | 197 | 11.68% | 7.91% | 16.91% | $1,659 |
| Affiliates | 1,329 | 0.15% | 0.04% | 0.55% | $167 |
| Not recorded | 94,553 | 0.00% | 0.00% | 0.01% | $12 |

## 4. RFM（第 3 页）
| rfm_segment | RFM Buyers | RFM Revenue Share |
|---|---|---|
| At risk, high value | 695 | 32.55% |
| New, high value | 441 | 18.34% |
| Hibernating | 1,293 | 14.95% |
| Loyal, lapsing | 241 | 13.96% |
| Champions | 199 | 10.85% |
| New, low value | 844 | 9.35% |

## 5. 留存抽查（第 3 页矩阵）
| cohort_week | week_offset = 1 | week_offset = 4 |
|---|---|---|
| 2020-11-02 | 6.29% | 2.28% |
| 2020-12-07 | 3.32% | 1.04% |
| 2021-01-04 | 3.18% | （无数据：观察期不够，属于右删失） |

## 6. 商品（第 4 页）
- Product Revenue 排名第 1：Google Canteen Bottle Black，$4,930
- 品类第 1：Apparel，占 Product Revenue 的 47.43%
- 帕累托：Cumulative Revenue Share 达到 80% 时，大约是第 265 个商品
