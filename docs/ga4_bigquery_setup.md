# GA4 数据获取步骤（Windows 11，零基础版）

全程使用 **BigQuery Sandbox**：不用绑信用卡，也不会产生费用。脚本每次查询前都会先“试运行”估算扫描量；超过 20 GB 会自动停止，并且 BigQuery 端也设置了扣费上限。

## 第 1 步：创建 Google Cloud 项目（浏览器，约 3 分钟）
1. 打开 https://console.cloud.google.com/bigquery ，用你的 Google 账号登录。
2. 页面顶部点“选择项目”，然后点“新建项目”，名称填 `growthiq`，点“创建”。
3. 记下**项目 ID**（例如 `growthiq-123456`），后面要用。
4. 如果提示“启用 BigQuery API”，点“启用”。如果弹出结算或升级窗口，**直接关掉，不要绑卡**。页面左上角显示 “Sandbox” 就说明没问题。

## 第 2 步：先在网页里试一条查询（可选，用来确认权限）
在 BigQuery 页面点“+ 编写新查询”，粘贴 `sql/bigquery/03_profile_counts.sql` 的内容。编辑器右上角会显示“此查询将处理 XX MB”。点“运行”，就能看到真实的事件数、用户数和会话数。

## 第 3 步：安装 Google Cloud CLI 并登录（一次性）
1. 下载安装：https://cloud.google.com/sdk/docs/install （选 Windows 安装包，一路下一步）。
2. 打开 **PowerShell**，依次输入：
   ```
   gcloud auth application-default login
   ```
   浏览器会弹出 Google 登录页，登录并点“允许”。密码只在 Google 页面输入，不要发给任何人。

## 第 4 步：安装 Python 依赖并下载数据
在 PowerShell 中进入 GrowthIQ 文件夹（例如 `cd C:\Users\你的用户名\GrowthIQ`），然后运行：
```
pip install -r requirements.txt
python scripts/03_fetch_ga4_bigquery.py --project 你的项目ID --only profile
python scripts/03_fetch_ga4_bigquery.py --project 你的项目ID --only events items
python scripts/04_clean_ga4.py
python scripts/05_build_duckdb.py
python scripts/06_make_reports.py
```
事件表有几百万行，下载可能需要 10–30 分钟，看网速。

## 替代方案：让 Claude 在云端跑
在 claude.ai 设置里给这个云端环境加上 Google 访问后，Claude 可以直接用 `bq` 命令执行查询。但登录这一步还是必须由你本人完成，Claude 不会替你输入密码。
