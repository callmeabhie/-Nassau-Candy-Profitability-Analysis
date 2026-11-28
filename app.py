import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path

st.set_page_config(
    page_title="Nassau Candy | Profitability Analysis",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ----------------------------- PAGE STYLE -----------------------------
st.markdown("""
<style>
    .main {
        background-color: #f7f9fc;
    }

    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2rem;
    }

    /* KPI Cards */
    [data-testid="stMetric"] {
        background-color: #ffffff !important;
        border: 1px solid #e5eaf2 !important;
        padding: 14px 16px !important;
        border-radius: 12px !important;
    }

    /* KPI Labels */
    [data-testid="stMetricLabel"],
    [data-testid="stMetricLabel"] p {
        color: #475569 !important;
        font-weight: 600 !important;
    }

    /* KPI Values */
    [data-testid="stMetricValue"],
    [data-testid="stMetricValue"] div {
        color: #0f172a !important;
        font-weight: 700 !important;
    }

    /* KPI Delta */
    [data-testid="stMetricDelta"] {
        color: #334155 !important;
    }

    .section-note {
        color: #64748b;
        font-size: 0.9rem;
    }
</style>
""", unsafe_allow_html=True)

st.title("📊 Product Line Profitability & Margin Performance")
st.caption("Nassau Candy Distributor | Interactive business intelligence dashboard")


# ----------------------------- HELPERS -----------------------------
def normalize_columns(df):
    """Normalize common column-name variations while preserving readable names."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    aliases = {
        "product": "Product Name", "productname": "Product Name",
        "sales": "Sales", "revenue": "Sales", "total sales": "Sales",
        "units": "Units", "quantity": "Units", "qty": "Units",
        "gross profit": "Gross Profit", "profit": "Gross Profit",
        "cost": "Cost", "total cost": "Cost",
        "division": "Division", "product division": "Division",
        "order date": "Order Date", "orderdate": "Order Date",
        "order id": "Order ID", "orderid": "Order ID",
        "ship date": "Ship Date", "shipdate": "Ship Date",
        "ship mode": "Ship Mode", "region": "Region",
        "country/region": "Country/Region", "customer id": "Customer ID",
        "product id": "Product ID", "city": "City",
        "state/province": "State/Province", "postal code": "Postal Code",
        "row id": "Row ID"
    }
    rename = {}
    for col in df.columns:
        key = col.lower().replace("_", " ").strip()
        compact = key.replace(" ", "")
        if key in aliases:
            rename[col] = aliases[key]
        elif compact in aliases:
            rename[col] = aliases[compact]
    return df.rename(columns=rename)

def money(value):
    if pd.isna(value):
        return "—"
    return f"${value:,.2f}"

def pct(value):
    if pd.isna(value):
        return "—"
    return f"{value:.1%}"

def safe_divide(numerator, denominator):
    denominator = denominator.replace(0, np.nan) if isinstance(denominator, pd.Series) else denominator
    return numerator / denominator

@st.cache_data(show_spinner=False)
def load_file(file):
    name = file.name.lower()
    if name.endswith(".csv"):
        return pd.read_csv(file)
    if name.endswith((".xlsx", ".xls")):
        return pd.read_excel(file)
    raise ValueError("Upload a CSV or Excel file.")

def prepare_data(raw):
    df = normalize_columns(raw)
    required = ["Product Name", "Sales", "Units", "Gross Profit"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(
            "Missing required columns: " + ", ".join(missing) +
            ". Required fields are Product Name, Sales, Units and Gross Profit."
        )

    # Convert numeric fields safely.
    for col in ["Sales", "Units", "Gross Profit", "Cost"]:
        if col in df.columns:
            df[col] = pd.to_numeric(
                df[col].astype(str).str.replace(r"[$,]", "", regex=True),
                errors="coerce"
            )

    # Remove exact duplicate rows; do not remove repeated Order IDs because
    # one order can legitimately contain multiple product lines.
    exact_duplicates = int(df.duplicated().sum())
    df = df.drop_duplicates().copy()

    # Remove rows missing core product/financial values.
    before_missing = len(df)
    df = df.dropna(subset=["Product Name", "Sales", "Units", "Gross Profit"]).copy()
    removed_missing = before_missing - len(df)

    # Exclude invalid/non-positive sales and units as specified in the brief.
    before_invalid = len(df)
    df = df[(df["Sales"] > 0) & (df["Units"] > 0)].copy()
    removed_invalid = before_invalid - len(df)

    # If cost is not supplied, calculate it from Sales - Gross Profit.
    if "Cost" not in df.columns:
        df["Cost"] = df["Sales"] - df["Gross Profit"]
        cost_note = "Cost was derived as Sales − Gross Profit."
    else:
        missing_cost = df["Cost"].isna()
        df.loc[missing_cost, "Cost"] = (
            df.loc[missing_cost, "Sales"] - df.loc[missing_cost, "Gross Profit"]
        )
        cost_note = "Missing Cost values were derived as Sales − Gross Profit."

    # Fill optional dimensions for reliable filtering/grouping.
    for col in ["Division", "Region", "Ship Mode", "Country/Region", "Product ID"]:
        if col not in df.columns:
            df[col] = "Not Available"
        else:
            df[col] = df[col].fillna("Not Available").astype(str)

    if "Order Date" in df.columns:
        df["Order Date"] = pd.to_datetime(df["Order Date"], errors="coerce")
    else:
        df["Order Date"] = pd.NaT

    # Business KPIs.
    df["Gross Margin (%)"] = safe_divide(df["Gross Profit"], df["Sales"]) * 100
    df["Profit per Unit"] = safe_divide(df["Gross Profit"], df["Units"])
    df["Revenue Contribution (%)"] = (
        df["Sales"] / df["Sales"].sum() * 100 if df["Sales"].sum() else 0
    )
    total_profit = df["Gross Profit"].sum()
    df["Profit Contribution (%)"] = (
        df["Gross Profit"] / total_profit * 100 if total_profit != 0 else np.nan
    )
    df["Calculated Cost"] = df["Sales"] - df["Gross Profit"]
    return df, {
        "exact_duplicates": exact_duplicates,
        "removed_missing": removed_missing,
        "removed_invalid": removed_invalid,
        "cost_note": cost_note,
        "rows": len(df)
    }

def pareto_frame(data, group_col):
    out = data.groupby(group_col, dropna=False).agg(
        Sales=("Sales", "sum"),
        **{"Gross Profit": ("Gross Profit", "sum")}
    ).reset_index()
    out = out.sort_values("Gross Profit", ascending=False)
    total = out["Gross Profit"].sum()
    out["Cumulative Profit (%)"] = (
        out["Gross Profit"].cumsum() / total * 100 if total != 0 else 0
    )
    return out

def top_sentence(frame, metric, label):
    if frame.empty:
        return "Not enough data to identify a leader."
    row = frame.sort_values(metric, ascending=False).iloc[0]
    return f"Top {label}: **{row.iloc[0]}** ({money(row[metric])})."

# ----------------------------- DATA INPUT -----------------------------
with st.sidebar:
    st.header("⚙️ Dashboard Controls")
    uploaded = st.file_uploader("Upload Nassau Candy dataset", type=["csv", "xlsx", "xls"])
    st.caption("Expected columns: Product Name, Sales, Units, Gross Profit. Division and Order Date are recommended.")
    st.divider()

if uploaded is None:
    st.info("Upload your Nassau Candy CSV or Excel dataset in the sidebar to start the analysis.")
    st.subheader("Expected dataset structure")
    template = pd.DataFrame({
        "Order ID": ["ORD-001", "ORD-002", "ORD-003"],
        "Order Date": ["2025-01-05", "2025-01-06", "2025-01-07"],
        "Division": ["Chocolate", "Sugar", "Other"],
        "Product Name": ["Example Chocolate Bar", "Example Candy", "Example Drink"],
        "Sales": [1200, 850, 500],
        "Units": [100, 170, 50],
        "Gross Profit": [360, 170, 125],
        "Cost": [840, 680, 375],
        "Region": ["North", "South", "West"]
    })
    st.dataframe(template, use_container_width=True, hide_index=True)
    st.download_button(
        "⬇️ Download sample CSV template",
        template.to_csv(index=False).encode("utf-8"),
        "nassau_candy_template.csv",
        "text/csv"
    )
    st.stop()

try:
    raw_df = load_file(uploaded)
    df, cleaning = prepare_data(raw_df)
except Exception as exc:
    st.error(f"Unable to process the uploaded file: {exc}")
    st.stop()

if df.empty:
    st.error("No valid records remain after cleaning. Check the Sales, Units, Product Name and Gross Profit columns.")
    st.stop()

# ----------------------------- FILTERS -----------------------------
with st.sidebar:
    st.subheader("Filter records")
    date_values = df["Order Date"].dropna()
    if not date_values.empty:
        min_date, max_date = date_values.min().date(), date_values.max().date()
        selected_dates = st.date_input("Order date range", value=(min_date, max_date),
                                       min_value=min_date, max_value=max_date)
    else:
        selected_dates = None
        st.caption("No valid Order Date column; date filter is disabled.")

    divisions = sorted(df["Division"].astype(str).unique().tolist())
    selected_divisions = st.multiselect("Division", divisions, default=divisions)
    regions = sorted(df["Region"].astype(str).unique().tolist())
    selected_regions = st.multiselect("Region", regions, default=regions)
    margin_threshold = st.slider("Low-margin threshold (%)", 0, 100, 20, 1)
    search = st.text_input("Search product", placeholder="Enter product name...")

filtered = df.copy()
if selected_dates and isinstance(selected_dates, (tuple, list)) and len(selected_dates) == 2 and "Order Date" in filtered:
    start_date, end_date = pd.Timestamp(selected_dates[0]), pd.Timestamp(selected_dates[1]) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
    filtered = filtered[filtered["Order Date"].between(start_date, end_date) | filtered["Order Date"].isna()]
filtered = filtered[filtered["Division"].isin(selected_divisions)]
filtered = filtered[filtered["Region"].isin(selected_regions)]
if search:
    filtered = filtered[filtered["Product Name"].astype(str).str.contains(search, case=False, na=False)]

if filtered.empty:
    st.warning("No records match the selected filters. Adjust the filters in the sidebar.")
    st.stop()

# ----------------------------- KPI SUMMARY -----------------------------
total_sales = filtered["Sales"].sum()
total_profit = filtered["Gross Profit"].sum()
total_units = filtered["Units"].sum()
total_cost = filtered["Cost"].sum()
overall_margin = total_profit / total_sales * 100 if total_sales else np.nan
profit_per_unit = total_profit / total_units if total_units else np.nan
revenue_contribution = 100.0

st.subheader("Key Performance Indicators")
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Total Revenue", money(total_sales))
k2.metric("Gross Profit", money(total_profit))
k3.metric("Gross Margin", pct(overall_margin / 100))
k4.metric("Profit per Unit", money(profit_per_unit))
k5.metric("Total Units", f"{total_units:,.0f}")

st.caption(f"Showing {len(filtered):,} valid product-line records after filters. Revenue contribution within the current selection: {revenue_contribution:.0f}%.")

# ----------------------------- TABS -----------------------------
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "Overview", "Product Analysis", "Division Analysis",
    "Pareto Analysis", "Cost Diagnostics", "Data Quality"
])

with tab1:
    st.subheader("Profitability Overview")
    left, right = st.columns(2)
    with left:
        div_summary = filtered.groupby("Division", as_index=False).agg(
            Sales=("Sales", "sum"), **{"Gross Profit": ("Gross Profit", "sum")}
        )
        div_summary["Gross Margin (%)"] = div_summary["Gross Profit"] / div_summary["Sales"] * 100
        fig = px.bar(div_summary.sort_values("Gross Profit", ascending=False),
                     x="Division", y="Gross Profit", color="Division",
                     title="Gross Profit by Division", text_auto=".2s")
        fig.update_layout(showlegend=False, xaxis_title="", yaxis_title="Gross profit ($)")
        st.plotly_chart(fig, use_container_width=True)
    with right:
        fig = px.scatter(filtered, x="Sales", y="Gross Profit", color="Division",
                         size="Units", hover_name="Product Name",
                         title="Sales vs Gross Profit by Product")
        st.plotly_chart(fig, use_container_width=True)

    if filtered["Order Date"].notna().any():
        monthly = filtered.dropna(subset=["Order Date"]).copy()
        monthly["Month"] = monthly["Order Date"].dt.to_period("M").astype(str)
        monthly = monthly.groupby("Month", as_index=False).agg(
            Sales=("Sales", "sum"), **{"Gross Profit": ("Gross Profit", "sum")}
        )
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=monthly["Month"], y=monthly["Sales"], mode="lines+markers", name="Sales"))
        fig.add_trace(go.Scatter(x=monthly["Month"], y=monthly["Gross Profit"], mode="lines+markers", name="Gross Profit"))
        fig.update_layout(title="Monthly Revenue and Gross Profit Trend", xaxis_title="Month", yaxis_title="Amount ($)")
        st.plotly_chart(fig, use_container_width=True)

    st.markdown("#### Quick business observations")
    product_summary = filtered.groupby("Product Name", as_index=False).agg(
        Sales=("Sales", "sum"), **{"Gross Profit": ("Gross Profit", "sum")}
    )
    product_summary["Gross Margin (%)"] = product_summary["Gross Profit"] / product_summary["Sales"] * 100
    st.markdown("- " + top_sentence(product_summary, "Gross Profit", "profit-generating product"))
    st.markdown("- " + top_sentence(div_summary, "Gross Profit", "profit-generating division"))
    low_margin_count = int((product_summary["Gross Margin (%)"] < margin_threshold).sum())
    st.markdown(f"- **{low_margin_count} products** are below the selected low-margin threshold of {margin_threshold}%.")

with tab2:
    st.subheader("Product-Level Profitability")
    prod = filtered.groupby("Product Name", as_index=False).agg(
        Sales=("Sales", "sum"), Units=("Units", "sum"),
        **{"Gross Profit": ("Gross Profit", "sum"), "Cost": ("Cost", "sum")}
    )
    prod["Gross Margin (%)"] = np.where(prod["Sales"] != 0, prod["Gross Profit"] / prod["Sales"] * 100, np.nan)
    prod["Profit per Unit"] = np.where(prod["Units"] != 0, prod["Gross Profit"] / prod["Units"], np.nan)
    prod["Profit Contribution (%)"] = prod["Gross Profit"] / total_profit * 100 if total_profit != 0 else np.nan
    prod["Revenue Contribution (%)"] = prod["Sales"] / total_sales * 100 if total_sales != 0 else np.nan
    prod["Performance Segment"] = np.select(
        [
            (prod["Sales"] >= prod["Sales"].median()) & (prod["Gross Margin (%)"] >= margin_threshold),
            (prod["Sales"] >= prod["Sales"].median()) & (prod["Gross Margin (%)"] < margin_threshold),
            (prod["Sales"] < prod["Sales"].median()) & (prod["Gross Margin (%)"] >= margin_threshold)
        ],
        ["High sales / high margin", "High sales / low margin", "Low sales / high margin"],
        default="Low sales / low margin"
    )
    st.markdown("Products are grouped using median sales and the selected margin threshold.")
    segment_counts = prod["Performance Segment"].value_counts().rename_axis("Segment").reset_index(name="Products")
    c1, c2 = st.columns([1, 1])
    with c1:
        st.plotly_chart(px.bar(segment_counts, x="Segment", y="Products", color="Segment",
                               title="Product Performance Segments"), use_container_width=True)
    with c2:
        st.plotly_chart(px.scatter(prod, x="Sales", y="Gross Margin (%)", size="Units",
                                   color="Performance Segment", hover_name="Product Name",
                                   title="Product Sales vs Gross Margin"), use_container_width=True)
    st.dataframe(prod.sort_values("Gross Profit", ascending=False).round(2),
                 use_container_width=True, hide_index=True)
    st.download_button("⬇️ Download product analysis",
                       prod.to_csv(index=False).encode("utf-8"),
                       "product_profitability_analysis.csv", "text/csv")

with tab3:
    st.subheader("Division-Level Performance")
    division = filtered.groupby("Division", as_index=False).agg(
        Sales=("Sales", "sum"), Units=("Units", "sum"),
        **{"Gross Profit": ("Gross Profit", "sum"), "Cost": ("Cost", "sum")}
    )
    division["Average Margin (%)"] = division["Gross Profit"] / division["Sales"] * 100
    division["Profit per Unit"] = division["Gross Profit"] / division["Units"]
    division["Revenue Contribution (%)"] = division["Sales"] / total_sales * 100 if total_sales else np.nan
    division["Profit Contribution (%)"] = division["Gross Profit"] / total_profit * 100 if total_profit else np.nan
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(px.bar(division, x="Division", y="Sales", color="Division",
                               title="Revenue by Division", text_auto=".2s"), use_container_width=True)
    with c2:
        st.plotly_chart(px.bar(division, x="Division", y="Average Margin (%)", color="Division",
                               title="Average Gross Margin by Division"), use_container_width=True)
    st.dataframe(division.sort_values("Gross Profit", ascending=False).round(2),
                 use_container_width=True, hide_index=True)
    if not division.empty:
        best = division.loc[division["Average Margin (%)"].idxmax()]
        weakest = division.loc[division["Average Margin (%)"].idxmin()]
        st.info(f"Highest-margin division: **{best['Division']}** ({best['Average Margin (%)']:.2f}%). "
                f"Lowest-margin division: **{weakest['Division']}** ({weakest['Average Margin (%)']:.2f}%).")

with tab4:
    st.subheader("Profit Concentration (Pareto Analysis)")
    pareto = pareto_frame(filtered, "Product Name")
    if not pareto.empty:
        fig = go.Figure()
        fig.add_trace(go.Bar(x=pareto["Product Name"], y=pareto["Gross Profit"], name="Gross Profit"))
        fig.add_trace(go.Scatter(x=pareto["Product Name"], y=pareto["Cumulative Profit (%)"],
                                 name="Cumulative Profit (%)", yaxis="y2", mode="lines+markers"))
        fig.add_hline(y=80, line_dash="dash", line_color="gray", yref="y2",
                      annotation_text="80% profit reference")
        fig.update_layout(
            title="Product Contribution to Total Gross Profit",
            xaxis_title="Products (ranked by gross profit)",
            yaxis=dict(title="Gross Profit ($)"),
            yaxis2=dict(title="Cumulative Profit (%)", overlaying="y", side="right", range=[0, 105]),
            legend=dict(orientation="h", y=1.12)
        )
        st.plotly_chart(fig, use_container_width=True)
        count_80 = int((pareto["Cumulative Profit (%)"] <= 80).sum()) + 1
        count_80 = min(count_80, len(pareto))
        share = count_80 / len(pareto) * 100
        st.write(f"Approximately **{count_80} of {len(pareto)} products ({share:.1f}%)** are needed to reach the 80% cumulative-profit point.")
        st.caption("This is a descriptive Pareto result; it does not assume that every business follows an exact 80/20 split.")
        st.dataframe(pareto.round(2), use_container_width=True, hide_index=True)
        st.download_button("⬇️ Download Pareto results", pareto.to_csv(index=False).encode("utf-8"),
                           "pareto_profit_analysis.csv", "text/csv")

with tab5:
    st.subheader("Cost Structure Diagnostics")
    cost_summary = filtered.groupby("Product Name", as_index=False).agg(
        Sales=("Sales", "sum"), Cost=("Cost", "sum"),
        **{"Gross Profit": ("Gross Profit", "sum")}
    )
    cost_summary["Cost-to-Sales (%)"] = cost_summary["Cost"] / cost_summary["Sales"] * 100
    cost_summary["Gross Margin (%)"] = cost_summary["Gross Profit"] / cost_summary["Sales"] * 100
    c1, c2 = st.columns(2)
    with c1:
        fig = px.scatter(cost_summary, x="Cost", y="Sales", color="Gross Margin (%)",
                         hover_name="Product Name", title="Cost vs Sales by Product")
        st.plotly_chart(fig, use_container_width=True)
    with c2:
        low = cost_summary.nsmallest(10, "Gross Margin (%)")
        fig = px.bar(low.sort_values("Gross Margin (%)"), x="Gross Margin (%)", y="Product Name",
                     orientation="h", title="10 Lowest-Margin Products", color="Gross Margin (%)")
        st.plotly_chart(fig, use_container_width=True)
    flagged = cost_summary[
        (cost_summary["Gross Margin (%)"] < margin_threshold) |
        (cost_summary["Cost-to-Sales (%)"] > 100)
    ].sort_values("Gross Margin (%)")
    st.markdown(f"**Products flagged for review:** {len(flagged)}")
    st.dataframe(flagged.round(2), use_container_width=True, hide_index=True)
    st.caption("A low margin is a review signal, not proof of an operational problem. Check pricing, discounts, sourcing and cost allocation before taking action.")

with tab6:
    st.subheader("Data Cleaning & Validation Report")
    q1, q2, q3, q4 = st.columns(4)
    q1.metric("Original rows", f"{len(raw_df):,}")
    q2.metric("Valid rows", f"{cleaning['rows']:,}")
    q3.metric("Exact duplicates removed", f"{cleaning['exact_duplicates']:,}")
    q4.metric("Invalid/missing rows removed", f"{cleaning['removed_missing'] + cleaning['removed_invalid']:,}")
    st.write(f"- Missing core-field rows removed: **{cleaning['removed_missing']:,}**")
    st.write(f"- Non-positive Sales/Units rows removed: **{cleaning['removed_invalid']:,}**")
    st.write(f"- {cleaning['cost_note']}")
    st.write("- Repeated Order IDs are retained because an order may contain multiple product records.")
    st.write("- Optional categorical fields are filled with `Not Available`.")
    st.write("- Date values that cannot be parsed are treated as missing.")
    st.markdown("#### Cleaned dataset preview")
    st.dataframe(filtered.head(500), use_container_width=True, hide_index=True)
    st.download_button("⬇️ Download cleaned filtered dataset",
                       filtered.to_csv(index=False).encode("utf-8"),
                       "nassau_candy_cleaned_data.csv", "text/csv")

# ----------------------------- EXECUTIVE SUMMARY -----------------------------
st.divider()
st.subheader("Executive Summary & Suggested Actions")
product_rollup = filtered.groupby("Product Name", as_index=False).agg(
    Sales=("Sales", "sum"), **{"Gross Profit": ("Gross Profit", "sum")}
)
product_rollup["Gross Margin (%)"] = product_rollup["Gross Profit"] / product_rollup["Sales"] * 100
division_rollup = filtered.groupby("Division", as_index=False).agg(
    Sales=("Sales", "sum"), **{"Gross Profit": ("Gross Profit", "sum")}
)
division_rollup["Gross Margin (%)"] = division_rollup["Gross Profit"] / division_rollup["Sales"] * 100

actions = []
if not product_rollup.empty:
    best_profit = product_rollup.loc[product_rollup["Gross Profit"].idxmax()]
    low_margin = product_rollup.nsmallest(1, "Gross Margin (%)").iloc[0]
    actions.append(f"Protect availability and monitor the economics of **{best_profit['Product Name']}**, currently the largest gross-profit contributor ({money(best_profit['Gross Profit'])}).")
    actions.append(f"Review pricing, discounts and input costs for **{low_margin['Product Name']}**, which has the lowest gross margin ({low_margin['Gross Margin (%)']:.2f}%).")
if not division_rollup.empty:
    best_div = division_rollup.loc[division_rollup["Gross Margin (%)"].idxmax()]
    actions.append(f"Investigate the practices behind the **{best_div['Division']}** division's margin ({best_div['Gross Margin (%)']:.2f}%) before considering whether they can be replicated.")
actions.append("Use the Pareto results to monitor dependence on a small group of products and prepare contingency plans for high-contribution items.")
actions.append("Validate cost definitions and allocations with finance before making pricing, repricing or discontinuation decisions.")
for i, action in enumerate(actions, 1):
    st.markdown(f"{i}. {action}")

st.caption("All results are calculated from the uploaded dataset and current sidebar filters. Currency is displayed in USD by default; change labels if your source data uses another currency.")
