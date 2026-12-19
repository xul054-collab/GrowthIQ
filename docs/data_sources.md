# 数据来源与许可证

检查日期：2026-12-18。以下内容是对公开页面的整理，**不构成法律意见**。如果要商业使用，请自行阅读原始条款。

## 1. Criteo Uplift Prediction Dataset

- 获取方式：`sklift.datasets.fetch_criteo(percent10=True)`。scikit-uplift 从它在 GitHub Releases 上的镜像下载 `criteo10.csv.gz`（32 MB），已成功。
- 规模：10% 样本 1,397,960 行。Hugging Face 页面写的全量是 13,979,592 行，与 10% 吻合。
- 备用来源：Hugging Face `criteo/criteo-uplift`（在当前云端环境的网络白名单之外）、GitHub 镜像 `jszymon/uplift_sklearn_data`（全量约 311 MB，可以访问，暂未下载）。
- **许可证：CC BY-NC-SA 4.0**（署名-非商业性使用-相同方式共享）。
  - 可以：在求职作品集、个人学习和非商业演示中使用，并公开展示分析结果。
  - 必须：注明出处，引用 Diemert, Betlei, Renaudin & Amini, “A Large Scale Benchmark for Uplift Modeling”, AdKDD & TargetAd Workshop @ KDD 2018。
  - 不可以：商业使用。如果把它的衍生数据公开分发，必须使用相同许可证。
  - 建议：GitHub 仓库**不上传数据文件**（`.gitignore` 已经排除 `data/`），只上传代码，并在 README 里注明出处和许可证。
- Hillstrom 备用数据集：这次**没有用到**，Criteo 已经成功下载。

## 2. Google Analytics 4 电商混淆样本

- 表：`bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`，时间范围 2020-11-01 ~ 2021-01-31，内容是 Google Merchandise Store 的事件数据。
- 官方说明：
  - 数据做过混淆，内部一致性“有一定限制”。
  - 部分字段是占位值（`<Other>`、NULL、`''`）。
  - 不能和 GA 官方 Demo 账号的数据对比。
- 访问：BigQuery Sandbox 或免费额度就够用，不需要绑定结算账户。
- 许可证：文档页面写明页面内容采用 CC BY 4.0，代码示例采用 Apache 2.0；页面**没有**单独写数据集本身的许可条款。它属于 Google 的 BigQuery 公共数据集计划。
  - 建议：作品集中只展示聚合后的分析结果和图表，不要公开分发原始事件数据，并注明“Source: Google Analytics 4 obfuscated sample ecommerce dataset, BigQuery Public Datasets”。
- 状态：**已获取**（2026-12-18）。在你的 BigQuery Sandbox 项目 `growthiq-518204` 里跑了 6 条查询，每条扫描约 0.2–1.2 GB，远低于每月 1 TB 的免费额度，**没有产生费用**。
  - 小表用本地 CSV 下载；会话表（54 MB）先导出到你的 Google Drive，再下载。
  - 你的 Drive 里留有一个 `bq-results-20261219-...` 文件夹，可以删除。
  - 你电脑“下载”文件夹里的 4 个 CSV 已复制进项目，也可以删除：`dianshangiq.csv`、两个 `job_*.csv`、`bq-results-*.csv`。
