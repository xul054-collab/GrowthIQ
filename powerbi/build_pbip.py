"""Generate the GrowthIQ Power BI project (PBIP: TMDL semantic model + PBIR report) from text.

Run:  python powerbi/build_pbip.py <output folder> <Windows data folder>
The output folder gets GrowthIQ.pbip, GrowthIQ.SemanticModel/, GrowthIQ.Report/ and data/*.csv.gz.
Power BI Desktop opens GrowthIQ.pbip, refreshes the data from <data folder> and shows four report pages.
"""
import gzip
import json
import shutil
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1])
DATA_DIR_WIN = sys.argv[2]            # e.g. C:\Users\me\Documents\GrowthIQ\powerbi\data\
THEME = HERE / "pbip_assets" / "CY24SU10.json"
rid = lambda: uuid.uuid4().hex[:20]
lt = lambda: str(uuid.uuid4())

# ----------------------------------------------------------------------------------------- tables
# column -> (TMDL dataType, M type, formatString or None)
T, I, D, DT, B, C = ("string", "type text", None), ("int64", "Int64.Type", "#,0"), ("double", "type number", None), \
    ("dateTime", "type date", "yyyy-mm-dd"), ("boolean", "type logical", None), ("decimal", "Currency.Type", "\\$#,0.00")
KEY_INT = ("int64", "Int64.Type", "0")
TABLES = {
    "pbi_fct_sessions": dict(session_key=T, user_key=T, date_key=KEY_INT, channel_key=T, device_key=T, geo_key=T,
        ga_session_number=I, is_first_session=I, duration_sec=D, n_events=I, n_page_views=I, has_view_item=I,
        has_add_to_cart=I, has_begin_checkout=I, has_add_payment_info=I, has_purchase=I, n_orders=I, revenue_usd=C),
    "pbi_fct_orders": dict(order_key=T, user_key=T, session_key=T, date_key=KEY_INT, channel_key=T, device_key=T, geo_key=T,
        revenue_usd=C, total_item_quantity=I, order_no=I, days_since_prev_order=D),
    "pbi_fct_order_items": dict(order_item_key=T, order_key=T, product_key=T, user_key=T, date_key=KEY_INT, channel_key=T,
        device_key=T, geo_key=T, quantity=I, item_revenue_usd=C),
    "pbi_fct_product_funnel": dict(month_date_key=KEY_INT, product_key=T, funnel_step=T, funnel_step_order=I,
        n_event_items=I, n_users=I, quantity=I, item_revenue_usd=C),
    "pbi_dim_user": dict(user_key=T, first_seen_date_key=KEY_INT, cohort_week=DT, cohort_month=DT, first_device=T,
        first_country=T, first_user_channel_group=T, n_sessions=I, n_orders=I, lifetime_revenue_usd=C, is_buyer=I,
        recency_days=D, r_score=I, f_score=I, m_score=I, rfm_segment=T),
    "pbi_dim_date": dict(date_key=KEY_INT, date=DT, year=KEY_INT, month_num=KEY_INT, year_month=T, month_name=T,
        week_start=DT, iso_week=KEY_INT, day_of_week=KEY_INT, day_name=T, is_weekend=I, retail_event=T),
    "pbi_dim_channel": dict(channel_key=T, source_raw=T, medium_raw=T, source=T, medium=T, channel_group=T, is_obfuscated=B),
    "pbi_dim_product": dict(product_key=T, item_name=T, item_category=T, item_brand=T, avg_price_usd=C),
    "pbi_dim_device": dict(device_key=T, device_category=T),
    "pbi_dim_geo": dict(geo_key=T, country=T),
    "funnel_steps": dict(step_order=KEY_INT, step=T, step_label=T),
    "agg_cohort_retention": dict(cohort_week=DT, week_offset=KEY_INT, activity_week=DT, active_users=I, cohort_size=I,
        retention=D, is_partial_cohort=B),
}
RELS = [  # (from many-side, to one-side, active)
    *[(f"{f}.date_key", "pbi_dim_date.date_key", True) for f in ("pbi_fct_sessions", "pbi_fct_orders", "pbi_fct_order_items")],
    ("pbi_fct_product_funnel.month_date_key", "pbi_dim_date.date_key", True),
    *[(f"{f}.user_key", "pbi_dim_user.user_key", True) for f in ("pbi_fct_sessions", "pbi_fct_orders", "pbi_fct_order_items")],
    *[(f"{f}.{k}_key", f"pbi_dim_{k}.{k}_key", True) for f in ("pbi_fct_sessions", "pbi_fct_orders", "pbi_fct_order_items")
      for k in ("channel", "device", "geo")],
    ("pbi_fct_order_items.product_key", "pbi_dim_product.product_key", True),
    ("pbi_fct_product_funnel.product_key", "pbi_dim_product.product_key", True),
    ("pbi_dim_user.first_seen_date_key", "pbi_dim_date.date_key", False),
]

# ----------------------------------------------------------------------------------------- measures
PCT, INT, USD0, USD2, DEC1 = "0.00%", "#,0", "\\$#,0", "\\$#,0.00", "#,0.0"
MEASURES = [  # (folder, name, DAX, format)
    ("1 Traffic", "Sessions", "COUNTROWS ( pbi_fct_sessions )", INT),
    ("1 Traffic", "Users", "DISTINCTCOUNT ( pbi_fct_sessions[user_key] )", INT),
    ("1 Traffic", "New Users", "CALCULATE ( COUNTROWS ( pbi_dim_user ), USERELATIONSHIP ( pbi_dim_user[first_seen_date_key], pbi_dim_date[date_key] ) )", INT),
    ("1 Traffic", "First Session Share", "DIVIDE ( CALCULATE ( [Sessions], pbi_fct_sessions[is_first_session] = 1 ), [Sessions] )", PCT),
    ("1 Traffic", "Avg Session Duration (sec)", "AVERAGE ( pbi_fct_sessions[duration_sec] )", DEC1),
    ("1 Traffic", "Pages per Session", "DIVIDE ( SUM ( pbi_fct_sessions[n_page_views] ), [Sessions] )", "0.00"),
    ("2 Funnel", "Sessions with View", "CALCULATE ( [Sessions], pbi_fct_sessions[has_view_item] = 1 )", INT),
    ("2 Funnel", "Sessions with Add to Cart", "CALCULATE ( [Sessions], pbi_fct_sessions[has_add_to_cart] = 1 )", INT),
    ("2 Funnel", "Sessions with Checkout", "CALCULATE ( [Sessions], pbi_fct_sessions[has_begin_checkout] = 1 )", INT),
    ("2 Funnel", "Sessions with Payment Info", "CALCULATE ( [Sessions], pbi_fct_sessions[has_add_payment_info] = 1 )", INT),
    ("2 Funnel", "Purchasing Sessions", "CALCULATE ( [Sessions], pbi_fct_sessions[has_purchase] = 1 )", INT),
    ("2 Funnel", "View Rate", "DIVIDE ( [Sessions with View], [Sessions] )", PCT),
    ("2 Funnel", "Add to Cart Rate", "DIVIDE ( [Sessions with Add to Cart], [Sessions] )", PCT),
    ("2 Funnel", "Session Conversion Rate", "DIVIDE ( [Purchasing Sessions], [Sessions] )", PCT),
    ("2 Funnel", "View to Cart", "DIVIDE ( [Sessions with Add to Cart], [Sessions with View] )", PCT),
    ("2 Funnel", "Cart to Checkout", "DIVIDE ( [Sessions with Checkout], [Sessions with Add to Cart] )", PCT),
    ("2 Funnel", "Checkout to Purchase", "DIVIDE ( [Purchasing Sessions], [Sessions with Checkout] )", PCT),
    ("2 Funnel", "Funnel Sessions", "SWITCH ( SELECTEDVALUE ( funnel_steps[step_order] ), 0, [Sessions], 1, [Sessions with View], 2, [Sessions with Add to Cart], 3, [Sessions with Checkout], 4, [Sessions with Payment Info], 5, [Purchasing Sessions] )", INT),
    ("2 Funnel", "Funnel % of Sessions", "DIVIDE ( [Funnel Sessions], [Sessions] )", PCT),
    ("2 Funnel", "CVR CI Low", "VAR n = [Sessions] VAR p = [Session Conversion Rate] VAR z = 1.96 RETURN IF ( n > 0, ( p + z ^ 2 / ( 2 * n ) - z * SQRT ( p * ( 1 - p ) / n + z ^ 2 / ( 4 * n ^ 2 ) ) ) / ( 1 + z ^ 2 / n ) )", PCT),
    ("2 Funnel", "CVR CI High", "VAR n = [Sessions] VAR p = [Session Conversion Rate] VAR z = 1.96 RETURN IF ( n > 0, ( p + z ^ 2 / ( 2 * n ) + z * SQRT ( p * ( 1 - p ) / n + z ^ 2 / ( 4 * n ^ 2 ) ) ) / ( 1 + z ^ 2 / n ) )", PCT),
    ("3 Revenue", "Orders", "COUNTROWS ( pbi_fct_orders )", INT),
    ("3 Revenue", "Revenue", "SUM ( pbi_fct_orders[revenue_usd] )", USD0),
    ("3 Revenue", "Buyers", "DISTINCTCOUNT ( pbi_fct_orders[user_key] )", INT),
    ("3 Revenue", "AOV", "DIVIDE ( [Revenue], [Orders] )", USD2),
    ("3 Revenue", "Revenue per Session", "DIVIDE ( [Revenue], [Sessions] )", USD2),
    ("3 Revenue", "Revenue per User", "DIVIDE ( [Revenue], [Users] )", USD2),
    ("3 Revenue", "Revenue Share", "DIVIDE ( [Revenue], CALCULATE ( [Revenue], REMOVEFILTERS ( pbi_dim_channel ) ) )", PCT),
    ("4 Repeat", "Repeat Buyers", "CALCULATE ( [Buyers], pbi_fct_orders[order_no] >= 2 )", INT),
    ("4 Repeat", "Repeat Rate", "DIVIDE ( [Repeat Buyers], [Buyers] )", PCT),
    ("4 Repeat", "Next-day Repeat Buyers", "CALCULATE ( [Buyers], pbi_fct_orders[order_no] = 2, pbi_fct_orders[days_since_prev_order] >= 1 )", INT),
    ("4 Repeat", "Next-day Repeat Rate", "DIVIDE ( [Next-day Repeat Buyers], [Buyers] )", PCT),
    ("5 Time", "Revenue Prev Week", "CALCULATE ( [Revenue], DATEADD ( pbi_dim_date[date], -7, DAY ) )", USD0),
    ("5 Time", "Revenue WoW %", "DIVIDE ( [Revenue] - [Revenue Prev Week], [Revenue Prev Week] )", PCT),
    ("5 Time", "Sessions Prev Week", "CALCULATE ( [Sessions], DATEADD ( pbi_dim_date[date], -7, DAY ) )", INT),
    ("5 Time", "Sessions WoW %", "DIVIDE ( [Sessions] - [Sessions Prev Week], [Sessions Prev Week] )", PCT),
    ("5 Time", "Revenue Prev Month", "CALCULATE ( [Revenue], DATEADD ( pbi_dim_date[date], -1, MONTH ) )", USD0),
    ("5 Time", "Revenue MoM %", "DIVIDE ( [Revenue] - [Revenue Prev Month], [Revenue Prev Month] )", PCT),
    ("5 Time", "Revenue MTD", "TOTALMTD ( [Revenue], pbi_dim_date[date] )", USD0),
    ("5 Time", "Revenue Rolling 7D", "CALCULATE ( [Revenue], DATESINPERIOD ( pbi_dim_date[date], MAX ( pbi_dim_date[date] ), -7, DAY ) )", USD0),
    ("6 Cohort", "Cohort Active Users", "SUM ( agg_cohort_retention[active_users] )", INT),
    ("6 Cohort", "Cohort Size", "SUM ( agg_cohort_retention[cohort_size] )", INT),
    ("6 Cohort", "Retention %", "DIVIDE ( [Cohort Active Users], [Cohort Size] )", PCT),
    ("6 Cohort", "Retention % (full cohorts)", "CALCULATE ( [Retention %], agg_cohort_retention[is_partial_cohort] = FALSE () )", "0.0%"),
    ("7 RFM", "RFM Buyers", "CALCULATE ( COUNTROWS ( pbi_dim_user ), pbi_dim_user[is_buyer] = 1 )", INT),
    ("7 RFM", "RFM Revenue", "CALCULATE ( SUM ( pbi_dim_user[lifetime_revenue_usd] ), pbi_dim_user[is_buyer] = 1 )", USD0),
    ("7 RFM", "RFM Revenue Share", "DIVIDE ( [RFM Revenue], CALCULATE ( [RFM Revenue], REMOVEFILTERS ( pbi_dim_user[rfm_segment] ) ) )", "0.0%"),
    ("7 RFM", "RFM Buyer Share", "DIVIDE ( [RFM Buyers], CALCULATE ( [RFM Buyers], REMOVEFILTERS ( pbi_dim_user[rfm_segment] ) ) )", "0.0%"),
    ("7 RFM", "Avg Recency (days)", "CALCULATE ( AVERAGE ( pbi_dim_user[recency_days] ), pbi_dim_user[is_buyer] = 1 )", DEC1),
    ("8 Product", "Product Revenue", "SUM ( pbi_fct_order_items[item_revenue_usd] )", USD0),
    ("8 Product", "Units Sold", "SUM ( pbi_fct_order_items[quantity] )", INT),
    ("8 Product", "Product Orders", "DISTINCTCOUNT ( pbi_fct_order_items[order_key] )", INT),
    ("8 Product", "Product Revenue Rank", "IF ( HASONEVALUE ( pbi_dim_product[product_key] ), RANKX ( ALLSELECTED ( pbi_dim_product[product_key] ), [Product Revenue], , DESC, DENSE ) )", "0"),
    ("8 Product", "Top 15 Product Revenue", "VAR r = RANKX ( ALLSELECTED ( pbi_dim_product[item_name] ), [Product Revenue], , DESC, DENSE ) RETURN IF ( HASONEVALUE ( pbi_dim_product[item_name] ) && r <= 15, [Product Revenue] )", USD0),
    ("8 Product", "Category Revenue Share", "DIVIDE ( [Product Revenue], CALCULATE ( [Product Revenue], REMOVEFILTERS ( pbi_dim_product ) ) )", "0.0%"),
    ("8 Product", "Cumulative Revenue Share", "VAR CurrentRevenue = [Product Revenue] VAR AllProducts = ADDCOLUMNS ( ALLSELECTED ( pbi_dim_product[product_key] ), \"@rev\", [Product Revenue] ) VAR Cumulative = SUMX ( FILTER ( AllProducts, [@rev] >= CurrentRevenue ), [@rev] ) RETURN IF ( CurrentRevenue > 0, DIVIDE ( Cumulative, SUMX ( AllProducts, [@rev] ) ) )", "0.0%"),
    ("8 Product", "Products Sold", "CALCULATE ( DISTINCTCOUNT ( pbi_fct_order_items[product_key] ), pbi_fct_order_items[item_revenue_usd] > 0 )", INT),
    ("8 Product", "Products for 80% of Revenue (ties counted)", "VAR t = ADDCOLUMNS ( VALUES ( pbi_dim_product[product_key] ), \"@rev\", [Product Revenue] ) VAR total = SUMX ( t, [@rev] ) RETURN COUNTROWS ( FILTER ( t, VAR r = [@rev] RETURN r > 0 && SUMX ( FILTER ( t, [@rev] > r ), [@rev] ) < 0.8 * total ) )", INT),
    ("8 Product", "Add to Cart Events", "CALCULATE ( SUM ( pbi_fct_product_funnel[n_event_items] ), pbi_fct_product_funnel[funnel_step] = \"add_to_cart\" )", INT),
]


def q(name):  # TMDL object name quoting
    return name if name.replace("_", "").isalnum() else "'" + name.replace("'", "''") + "'"


def table_tmdl(name, cols):
    out = [f"table {q(name)}", f"\tlineageTag: {lt()}"]
    if name == "pbi_dim_date":
        out.append("\tdataCategory: Time")
    out.append("")
    for c, (dtype, _, fmt) in cols.items():
        out += [f"\tcolumn {q(c)}", f"\t\tdataType: {dtype}"]
        if fmt:
            out.append(f"\t\tformatString: {fmt}")
        if name == "pbi_dim_date" and c == "date":
            out.append("\t\tisKey")
        out += [f"\t\tlineageTag: {lt()}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {c}", "",
                "\t\tannotation SummarizationSetBy = User", ""]
        if dtype == "dateTime":
            out[-1:] = ["", "\t\tannotation UnderlyingDateTimeDataType = Date", ""]
    types = ", ".join('{"%s", %s}' % (c, m) for c, (_, m, _) in cols.items())
    m = ["let",
         f'    Source = Csv.Document(Binary.Decompress(File.Contents(DataFolder & "{name}.csv.gz"), Compression.GZip), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',
         "    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),",
         f'    Typed = Table.TransformColumnTypes(Promoted, {{{types}}}, "en-US")',
         "in", "    Typed"]
    out += [f"\tpartition {q(name)} = m", "\t\tmode: import", "\t\tsource ="] + ["\t\t\t\t" + l for l in m]
    out += ["", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(out)


def measures_tmdl():
    out = ["table _Measures", f"\tlineageTag: {lt()}", ""]
    for folder, name, dax, fmt in MEASURES:
        out += [f"\tmeasure {q(name)} = {dax}", f"\t\tformatString: {fmt}", f"\t\tdisplayFolder: {folder}",
                f"\t\tlineageTag: {lt()}", ""]
    out += ["\tcolumn Value", "\t\tisHidden", "\t\tformatString: 0", f"\t\tlineageTag: {lt()}", "\t\tsummarizeBy: none",
            "\t\tisNameInferred", "\t\tsourceColumn: [Value]", "",
            "\tpartition _Measures = calculated", "\t\tmode: import", "\t\tsource = {0}", ""]
    return "\n".join(out)


# ----------------------------------------------------------------------------------------- report helpers
def col(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def mea(prop):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": prop}}


def proj(f, active=True):
    kind = "Column" if "Column" in f else "Measure"
    ent, prop = f[kind]["Expression"]["SourceRef"]["Entity"], f[kind]["Property"]
    p = {"field": f, "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop}
    if kind == "Column" and active:
        p["active"] = True
    return p


def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def visual(vtype, x, y, w, h, roles, title=None, sort=None, objects=None):
    v = {"visualType": vtype, "query": {"queryState": {r: {"projections": [proj(f, vtype not in ("tableEx",)) for f in fs]} for r, fs in roles.items()}}}
    if sort:
        f, d = sort
        v["query"]["sortDefinition"] = {"sort": [{"field": f, "direction": d}]}
    if objects:
        v["objects"] = objects
    vco = {}
    if title:
        vco["title"] = [{"properties": {"show": lit("true"), "text": lit("'" + title.replace("'", "''") + "'")}}]
    if vco:
        v["visualContainerObjects"] = vco
    v["drillFilterOtherVisuals"] = True
    return {"position": {"x": x, "y": y, "z": 1000, "height": h, "width": w, "tabOrder": 1000}, "visual": v}


def textbox(x, y, w, h, text, size="16pt", bold=True, color="#111111"):
    style = {"fontSize": size, "color": color}
    if bold:
        style["fontWeight"] = "bold"
    return {"position": {"x": x, "y": y, "z": 0, "height": h, "width": w, "tabOrder": 0},
            "visual": {"visualType": "textbox",
                       "objects": {"general": [{"properties": {"paragraphs": [{"textRuns": [{"value": text, "textStyle": style}]}]}}]},
                       "visualContainerObjects": {"background": [{"properties": {"show": lit("false")}}]},
                       "drillFilterOtherVisuals": True}}


def card(x, y, measure, title):
    return visual("card", x, y, 196, 96, {"Values": [mea(measure)]}, title=title,
                  objects={"categoryLabels": [{"properties": {"show": lit("false")}}],
                           "labels": [{"properties": {"labelDisplayUnits": lit("1D"), "fontSize": lit("22D")}}]})


ACCENT = {"dataPoint": [{"properties": {"fill": {"solid": {"color": lit("'#FF4A1C'")}}}}],
          "valueAxis": [{"properties": {"labelDisplayUnits": lit("1D")}}]}
D, DIM_CH, DIM_DEV, U, P = "pbi_dim_date", "pbi_dim_channel", "pbi_dim_device", "pbi_dim_user", "pbi_dim_product"
PAGES = [
    ("Growth overview", [
        textbox(24, 4, 700, 44, "增长总览 Growth overview"), textbox(24, 46, 700, 26, "GA4 Google Merchandise Store public sample · Nov 2020 – Jan 2021", size="10pt", bold=False, color="#5D5753"),
        visual("slicer", 860, 12, 400, 64, {"Values": [col(D, "date")]}, objects={"data": [{"properties": {"mode": lit("'Between'")}}]}),
        visual("slicer", 24, 76, 260, 80, {"Values": [col(DIM_DEV, "device_category")]}, title="Device",
               objects={"data": [{"properties": {"mode": lit("'Dropdown'")}}]}),
        visual("slicer", 300, 76, 520, 80, {"Values": [col(DIM_CH, "channel_group")]}, title="Channel group",
               objects={"data": [{"properties": {"mode": lit("'Dropdown'")}}]}),
        card(24, 168, "Sessions", "Sessions"), card(232, 168, "Users", "Users"), card(440, 168, "Orders", "Orders"),
        card(648, 168, "Revenue", "Revenue"), card(856, 168, "Session Conversion Rate", "Session conversion rate"),
        card(1064, 168, "AOV", "AOV"),
        visual("lineChart", 24, 280, 820, 420, {"Category": [col(D, "date")], "Y": [mea("Sessions")]},
               title="Daily sessions", objects=ACCENT),
        visual("clusteredColumnChart", 864, 280, 392, 420, {"Category": [col(D, "year_month")], "Y": [mea("Revenue")]},
               title="Revenue by month", sort=(col(D, "year_month"), "Ascending"), objects=ACCENT),
    ]),
    ("Conversion funnel", [
        textbox(24, 4, 900, 44, "转化漏斗 Conversion funnel"), textbox(24, 46, 900, 26, "Open funnel: a session counts at a step if the step happened in it", size="10pt", bold=False, color="#5D5753"),
        visual("funnel", 24, 72, 600, 420, {"Category": [col("funnel_steps", "step_label")], "Y": [mea("Funnel Sessions")]},
               title="Sessions reaching each step", sort=(col("funnel_steps", "step_label"), "Ascending"),
               objects={**ACCENT, "labels": [{"properties": {"labelDisplayUnits": lit("1D")}}]}),
        visual("tableEx", 648, 72, 608, 200, {"Values": [col(DIM_DEV, "device_category"), mea("Sessions"), mea("View Rate"),
               mea("View to Cart"), mea("Cart to Checkout"), mea("Checkout to Purchase"), mea("Session Conversion Rate")]},
               title="Step conversion by device"),
        visual("clusteredBarChart", 648, 288, 608, 404, {"Category": [col(DIM_CH, "channel_group")], "Y": [mea("Session Conversion Rate")]},
               title="Session conversion rate by channel group", sort=(mea("Session Conversion Rate"), "Descending"), objects=ACCENT),
        textbox(24, 508, 600, 190, "A strict funnel ordered by event time (sql/bigquery/analysis/01b) confirms the biggest losses are reaching a product page and adding to cart. 4,848 purchasing sessions vs 4,466 orders: 804 sessions have purchase events without a transaction ID; 236 sessions hold 422 extra orders.", size="11pt", bold=False, color="#5D5753"),
    ]),
    ("Retention & customers", [
        textbox(24, 4, 900, 44, "留存与用户分层 Retention & customers"), textbox(24, 46, 900, 26, "Weekly new-user cohorts and RFM segments (snapshot as of 2021-02-01)", size="10pt", bold=False, color="#5D5753"),
        visual("pivotTable", 24, 72, 720, 620, {"Rows": [col("agg_cohort_retention", "cohort_week")],
               "Columns": [col("agg_cohort_retention", "week_offset")], "Values": [mea("Retention % (full cohorts)")]},
               title="Weekly cohort retention (share of the cohort active in week N)",
               objects={"subTotals": [{"properties": {"rowSubtotals": lit("false"), "columnSubtotals": lit("false")}}]}),
        visual("clusteredBarChart", 764, 72, 492, 420, {"Category": [col(U, "rfm_segment")],
               "Y": [mea("RFM Buyer Share"), mea("RFM Revenue Share")]},
               title="RFM: share of buyers vs share of revenue", sort=(mea("RFM Revenue Share"), "Descending")),
        card(764, 508, "Repeat Rate", "Repeat rate (any 2nd order)"),
        card(972, 508, "Next-day Repeat Rate", "Next-day-or-later repeat"),
        card(764, 612, "RFM Buyers", "Buyers"), card(972, 612, "Avg Recency (days)", "Avg days since last order"),
    ]),
    ("Channel & product", [
        textbox(24, 4, 900, 44, "渠道与商品 Channel & product"), textbox(24, 46, 900, 26, "Session conversion with 95% Wilson intervals · no ad cost in the data, so no ROI", size="10pt", bold=False, color="#5D5753"),
        visual("tableEx", 24, 72, 760, 300, {"Values": [col(DIM_CH, "channel_group"), mea("Sessions"), mea("Session Conversion Rate"),
               mea("CVR CI Low"), mea("CVR CI High"), mea("Revenue"), mea("Revenue per Session"), mea("Revenue Share")]},
               title="Channel quality", sort=(mea("Revenue"), "Descending")),
        visual("treemap", 804, 72, 452, 300, {"Group": [col(P, "item_category")], "Values": [mea("Product Revenue")]},
               title="Revenue by product category"),
        visual("clusteredBarChart", 24, 388, 760, 312, {"Category": [col(P, "item_name")], "Y": [mea("Top 15 Product Revenue")]},
               title="Top 15 products by revenue", sort=(mea("Top 15 Product Revenue"), "Descending"), objects=ACCENT),
        card(804, 388, "Product Revenue", "Product revenue"), card(1012, 388, "Products Sold", "Products sold"),
        card(804, 492, "Units Sold", "Units sold"), card(1012, 492, "Product Orders", "Orders with products"),
        textbox(804, 600, 452, 100, "Product IDs in view events barely match purchased items in this obfuscated sample, so product-level view-to-purchase conversion is not reported.", size="10pt", bold=False, color="#5D5753"),
    ]),
]


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if isinstance(text, str) else json.dumps(text, indent=2, ensure_ascii=False), encoding="utf-8")


def previous_ids():
    """(page ids in order, {page id: visual ids ordered by z}) from an earlier build in OUT, if any."""
    pages = OUT / "GrowthIQ.Report" / "definition" / "pages"
    if not (pages / "pages.json").exists():
        return [], {}
    order = json.loads((pages / "pages.json").read_text(encoding="utf-8"))["pageOrder"]
    vis = {}
    for pid in order:
        found = []
        for vf in (pages / pid / "visuals").glob("*/visual.json"):
            v = json.loads(vf.read_text(encoding="utf-8"))
            found.append((v["position"]["z"], v["name"]))
        vis[pid] = [n for _, n in sorted(found)]
    return order, vis


def main():
    old_pages, old_vis = previous_ids()
    if OUT.exists():
        shutil.rmtree(OUT)
    sm, rp = OUT / "GrowthIQ.SemanticModel", OUT / "GrowthIQ.Report"
    write(OUT / "GrowthIQ.pbip", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
          "version": "1.0", "artifacts": [{"report": {"path": "GrowthIQ.Report"}}], "settings": {"enableAutoRecovery": True}})
    plat = lambda t: {"$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
                      "metadata": {"type": t, "displayName": "GrowthIQ"}, "config": {"version": "2.0", "logicalId": str(uuid.uuid4())}}
    write(sm / ".platform", plat("SemanticModel"))
    write(sm / "definition.pbism", {"version": "4.1", "settings": {}})
    d = sm / "definition"
    write(d / "database.tmdl", "database\n\tcompatibilityLevel: 1567\n")
    names = list(TABLES) + ["_Measures"]
    write(d / "model.tmdl", "\n".join([
        "model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tdiscourageImplicitMeasures",
        "\tsourceQueryCulture: en-US", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
        "annotation __PBI_TimeIntelligenceEnabled = 0", "",
        "annotation PBI_QueryOrder = " + json.dumps(["DataFolder"] + names[:-1]), "",
        *[f"ref table {q(n)}" for n in names], "", "ref cultureInfo en-US", ""]))
    write(d / "expressions.tmdl",
          f'expression DataFolder = "{DATA_DIR_WIN}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
          f"\tlineageTag: {lt()}\n\n\tannotation PBI_ResultType = Text\n")
    rels = []
    for a, b, active in RELS:
        ta, ca = a.split("."); tb, cb = b.split(".")
        rels += [f"relationship {uuid.uuid4()}"] + ([] if active else ["\tisActive: false"]) + \
                [f"\tfromColumn: {q(ta)}.{q(ca)}", f"\ttoColumn: {q(tb)}.{q(cb)}", ""]
    write(d / "relationships.tmdl", "\n".join(rels))
    for n, cols in TABLES.items():
        write(d / "tables" / f"{n}.tmdl", table_tmdl(n, cols))
    write(d / "tables" / "_Measures.tmdl", measures_tmdl())
    write(d / "cultures" / "en-US.tmdl", "cultureInfo en-US\n")

    write(rp / ".platform", plat("Report"))
    write(rp / "definition.pbir", {"version": "4.0", "datasetReference": {"byPath": {"path": "../GrowthIQ.SemanticModel"}}})
    rd = rp / "definition"
    write(rd / "version.json", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    write(rd / "report.json", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/1.2.0/schema.json",
        "themeCollection": {"baseTheme": {"name": "CY24SU10", "reportVersionAtImport": "5.61", "type": "SharedResources"}},
        "layoutOptimization": "None",
        "resourcePackages": [{"name": "SharedResources", "type": "SharedResources",
                              "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True}})
    shutil.copy(THEME, (rp / "StaticResources/SharedResources/BaseThemes").mkdir(parents=True, exist_ok=True) or rp / "StaticResources/SharedResources/BaseThemes/CY24SU10.json")
    order = []
    for pi, (title, vis) in enumerate(PAGES):
        pid = old_pages[pi] if pi < len(old_pages) else rid(); order.append(pid)
        reuse = old_vis.get(pid, [])
        write(rd / "pages" / pid / "page.json", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/1.3.0/schema.json",
              "name": pid, "displayName": title, "displayOption": "FitToPage", "height": 720, "width": 1280})
        for i, v in enumerate(vis):
            vid = reuse[i] if i < len(reuse) else rid()
            v["position"]["z"] = v["position"]["tabOrder"] = i * 1000
            write(rd / "pages" / pid / "visuals" / vid / "visual.json",
                  {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/1.5.0/schema.json",
                   "name": vid, **v})
    write(rd / "pages" / "pages.json", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.0.0/schema.json",
          "pageOrder": order, "activePageName": order[0]})

    data = OUT / "data"; data.mkdir()
    for n in TABLES:
        with open(HERE / "data" / f"{n}.csv", "rb") as src, gzip.open(data / f"{n}.csv.gz", "wb", 6) as dst:
            shutil.copyfileobj(src, dst)
    print("written", OUT)


if __name__ == "__main__":
    main()
