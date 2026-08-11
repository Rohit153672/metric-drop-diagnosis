import streamlit as st
import pandas as pd
import plotly.express as px

from python.diagnosis_engine import (
    get_connection,
    detect_anomaly,
    find_top_segment,
    statistical_test,
    get_daily_trend,
    get_root_cause_hypotheses,
    get_category_contributions
)


# ============================================================
# PAGE CONFIG
# ============================================================

st.set_page_config(
    page_title="Metric Drop Diagnosis Engine",
    page_icon="📊",
    layout="wide"
)


# ============================================================
# TITLE
# ============================================================

st.title("📊 Metric Drop Diagnosis Engine")

st.markdown(
    """
    **Detect KPI anomalies, identify the segments driving the decline,
    and validate the diagnosis using statistical testing.**
    """
)


# ============================================================
# RUN DIAGNOSIS
# ============================================================

@st.cache_data
def run_diagnosis():

    connection = get_connection()

    # ========================================================
    # PHASE 1 — DETECT ANOMALY
    # ========================================================

    anomaly = detect_anomaly(connection)

    if anomaly is None:

        connection.close()

        return None


    # ========================================================
    # DYNAMIC DATE WINDOWS
    # ========================================================

    incident_start = pd.to_datetime(
        anomaly["order_date"]
    )

    incident_end = (
        incident_start
        + pd.Timedelta(days=6)
    )

    baseline_end = (
        incident_start
        - pd.Timedelta(days=1)
    )

    baseline_start = (
        incident_start
        - pd.Timedelta(days=7)
    )


    # ========================================================
    # PHASE 1 — OVERALL DAILY TREND
    # ========================================================

    trend_start = baseline_start
    trend_end = incident_end

    trend = get_daily_trend(
        connection,
        trend_start.date(),
        trend_end.date()
    )


    # ========================================================
    # PHASE 2 — FIND TOP CONTRIBUTING SEGMENT
    # ========================================================

    segment = find_top_segment(
        connection,

        baseline_start.date(),
        baseline_end.date(),

        incident_start.date(),
        incident_end.date()
    )


    # Extract affected category and region

    category = segment["category"]
    region = segment["region"]


    # ========================================================
    # AFFECTED SEGMENT DAILY TREND
    # ========================================================

    segment_trend = get_daily_trend(
        connection,

        trend_start.date(),
        trend_end.date(),

        category,
        region
    )

    category_contributions = get_category_contributions(
        connection,

        baseline_start.date(),
        baseline_end.date(),

        incident_start.date(),
        incident_end.date()
    )


    # ========================================================
    # STATISTICAL ANALYSIS
    # ========================================================

    statistics = statistical_test(
        connection,

        category,
        region,

        baseline_start.date(),
        baseline_end.date(),

        incident_start.date(),
        incident_end.date()
    )

    hypotheses = get_root_cause_hypotheses(
        connection,

        baseline_start.date(),
        baseline_end.date(),

        incident_start.date(),
        incident_end.date()
    )


    # ========================================================
    # CLOSE MYSQL CONNECTION
    # ========================================================

    connection.close()


    # ========================================================
    # RETURN EVERYTHING TO STREAMLIT
    # ========================================================

    return {

        # ----------------------------------------
        # Incident information
        # ----------------------------------------

        "anomaly_date":
            incident_start.date(),

        "baseline_start":
            baseline_start.date(),

        "baseline_end":
            baseline_end.date(),

        "incident_start":
            incident_start.date(),

        "incident_end":
            incident_end.date(),

        "z_score":
            anomaly["z_score"],


        # ----------------------------------------
        # Affected segment
        # ----------------------------------------

        "category":
            category,

        "region":
            region,


        # ----------------------------------------
        # Time-series data
        # ----------------------------------------

        "trend":
            trend,

        "segment_trend":
            segment_trend,

        "category_contributions":
            category_contributions,

        "hypotheses":
            hypotheses,


        # ----------------------------------------
        # Statistical results
        # ----------------------------------------

        **statistics
    }
# ============================================================
# RUN
# ============================================================

result = run_diagnosis()


# ============================================================
# HANDLE NO ANOMALY
# ============================================================

if result is None:

    st.success(
        "No significant KPI drop detected."
    )

    st.stop()


# ============================================================
# INCIDENT INFORMATION
# ============================================================

st.error(
    f"🚨 Conversion drop detected on "
    f"{result['anomaly_date']}"
)


st.caption(
    f"Baseline: {result['baseline_start']} → "
    f"{result['baseline_end']}   |   "
    f"Incident: {result['incident_start']} → "
    f"{result['incident_end']}"
)

st.header("📊 Incident Summary")

summary_df = pd.DataFrame({
    "Metric": [
        "Baseline Conversion",
        "Incident Conversion",
        "Absolute Change",
        "Relative Change"
    ],
    "Value": [
        f"{result['baseline_rate']:.2f}%",
        f"{result['incident_rate']:.2f}%",
        f"{result['change_pp']:.2f} pp",
        f"{result['relative_change']:.2f}%"
    ]
})

st.dataframe(
    summary_df,
    use_container_width=True,
    hide_index=True
)


# ============================================================
# DIAGNOSIS
# ============================================================

st.header("🔎 Diagnosis")

diagnosis_df = pd.DataFrame({
    "Affected Segment": [
        f"{result['category']} / {result['region']}"
    ],
    "Rate Deterioration": [
        f"{result['change_pp']:.2f} pp"
    ],
    "Statistical Significance": [
        "SIGNIFICANT"
        if result["p_value"] < 0.05
        else "NOT SIGNIFICANT"
    ]
})

st.dataframe(
    diagnosis_df,
    use_container_width=True,
    hide_index=True
)


# ============================================================
# STATISTICAL EVIDENCE
# ============================================================

st.header("🧪 Statistical Evidence")

statistical_df = pd.DataFrame({
    "Test": [
        result["test_used"]
    ],
    "Test Statistic": [
        f"{result['test_statistic']:.2f}"
    ],
    "p-value": [
        f"{result['p_value']:.2e}"
    ],
    "Significance Level": [
        "0.05"
    ],
    "Result": [
        "SIGNIFICANT"
        if result["p_value"] < 0.05
        else "NOT SIGNIFICANT"
    ]
})

st.dataframe(
    statistical_df,
    use_container_width=True,
    hide_index=True
)


# ============================================================
# CONFIDENCE INTERVAL
# ============================================================

with st.expander(
    "📐 95% Confidence Interval",
    expanded=False
):

    st.write(
        f"Estimated conversion-rate change: "
        f"**{result['change_pp']:.2f} percentage points**"
    )

    st.write(
        f"95% CI: "
        f"**[{result['ci_lower']:.2f}, "
        f"{result['ci_upper']:.2f}] percentage points**"
    )

st.header("📊 Category Contribution to Conversion Decline")

contribution_df = result["category_contributions"].copy()

# Sort from largest negative contribution to positive
contribution_df = contribution_df.sort_values(
    "contribution_pp",
    ascending=True
)


fig = px.bar(
    contribution_df,
    x="contribution_pp",
    y="category",
    orientation="h",
    text="contribution_pp",
    title="Category Contribution to Overall Conversion Change",
    labels={
        "category": "Category",
        "contribution_pp": "Contribution (percentage points)"
    }
)


fig.update_traces(
    texttemplate="%{text:.3f} pp",
    textposition="outside"
)


fig.update_layout(
    xaxis_title="Contribution (pp)",
    yaxis_title="Category",
    showlegend=False,
    height=400
)


st.plotly_chart(
    fig,
    use_container_width=True
)


# ============================================================
# CONVERSION TREND
# ============================================================

st.header("📈 Conversion Rate Trend")

trend_df = result["trend"].copy()

trend_df["order_date"] = pd.to_datetime(
    trend_df["order_date"]
)

fig = px.line(
    trend_df,
    x="order_date",
    y="conversion_rate",
    markers=True,
    labels={
        "order_date": "Date",
        "conversion_rate": "Conversion Rate (%)"
    },
    title="Daily Conversion Rate"
)


# ------------------------------------------------------------
# Add detected anomaly line
# ------------------------------------------------------------

anomaly_date = pd.to_datetime(
    result["anomaly_date"]
)

fig.add_shape(
    type="line",
    x0=anomaly_date,
    x1=anomaly_date,
    y0=0,
    y1=1,
    xref="x",
    yref="paper",
    line=dict(
        dash="dash"
    )
)

fig.add_annotation(
    x=anomaly_date,
    y=1,
    xref="x",
    yref="paper",
    text="Detected Drop",
    showarrow=False,
    yshift=10
)


# ------------------------------------------------------------
# Chart formatting
# ------------------------------------------------------------

fig.update_layout(
    hovermode="x unified"
)

st.plotly_chart(
    fig,
    use_container_width=True
)


# ============================================================
# AFFECTED SEGMENT TREND
# ============================================================

st.header(
    f"🔎 {result['category']} / {result['region']} "
    "Conversion Trend"
)

segment_df = result["segment_trend"].copy()

segment_df["order_date"] = pd.to_datetime(
    segment_df["order_date"]
)

fig_segment = px.line(
    segment_df,
    x="order_date",
    y="conversion_rate",
    markers=True,
    labels={
        "order_date": "Date",
        "conversion_rate": "Conversion Rate (%)"
    },
    title=(
        f"{result['category']} / {result['region']} "
        "Daily Conversion Rate"
    )
)


# ------------------------------------------------------------
# Detected anomaly line
# ------------------------------------------------------------

anomaly_date = pd.to_datetime(
    result["anomaly_date"]
)

fig_segment.add_shape(
    type="line",
    x0=anomaly_date,
    x1=anomaly_date,
    y0=0,
    y1=1,
    xref="x",
    yref="paper",
    line=dict(
        dash="dash"
    )
)

fig_segment.add_annotation(
    x=anomaly_date,
    y=1,
    xref="x",
    yref="paper",
    text="Detected Drop",
    showarrow=False,
    yshift=10
)

fig_segment.update_layout(
    hovermode="x unified"
)

st.plotly_chart(
    fig_segment,
    use_container_width=True
)

st.header("💡 Root-Cause Hypotheses")

hypotheses = result["hypotheses"]


if hypotheses.empty:

    st.info(
        "No business events or root-cause hypotheses "
        "were identified for the incident."
    )

else:

    # --------------------------------------------------------
    # Top hypothesis
    # --------------------------------------------------------

    top_hypothesis = hypotheses.iloc[0]

    st.success(
        f"🥇 Top hypothesis: "
        f"{top_hypothesis['hypothesis']}"
    )


    # --------------------------------------------------------
    # Prepare ranking table
    # --------------------------------------------------------

    ranking_df = hypotheses.copy()

    ranking_df.insert(
        0,
        "Rank",
        range(1, len(ranking_df) + 1)
    )


    # Rename columns for dashboard

    ranking_df = ranking_df.rename(
        columns={
            "hypothesis": "Hypothesis",
            "hypothesis_type": "Type",
            "hypothesis_score": "Score",
            "diagnosis": "Diagnosis",
            "event_type": "Event",
            "event_match_score": "Match Score",
            "rate_change_pp": "Rate Change (pp)",
            "contribution_pp": "Contribution (pp)"
        }
    )


    # --------------------------------------------------------
    # Keep only useful columns
    # --------------------------------------------------------

    ranking_df = ranking_df[
        [
            "Rank",
            "Hypothesis",
            "Type",
            "Score",
            "Diagnosis",
            "Event",
            "Match Score",
            "Rate Change (pp)",
            "Contribution (pp)"
        ]
    ]


    # --------------------------------------------------------
    # Format values
    # --------------------------------------------------------

    ranking_df["Score"] = (
        ranking_df["Score"]
        .astype(int)
    )


    ranking_df["Rate Change (pp)"] = (
        ranking_df["Rate Change (pp)"]
        .map(lambda x: f"{x:.2f}")
    )


    ranking_df["Contribution (pp)"] = (
        ranking_df["Contribution (pp)"]
        .map(lambda x: f"{x:.3f}")
    )


    ranking_df["Match Score"] = (
        ranking_df["Match Score"]
        .apply(
            lambda x:
                "—"
                if pd.isna(x)
                else str(int(x))
        )
    )


    ranking_df["Event"] = (
        ranking_df["Event"]
        .fillna("—")
    )


    # --------------------------------------------------------
    # Display table
    # --------------------------------------------------------

    st.dataframe(
        ranking_df,
        use_container_width=True,
        hide_index=True
    )

# ============================================================
# STATISTICAL INTERPRETATION
# ============================================================

if result["p_value"] < 0.05:

    st.success(
        "The observed conversion-rate decline is "
        "statistically significant (p < 0.05)."
    )

else:

    st.warning(
        "The observed conversion-rate decline is "
        "not statistically significant (p ≥ 0.05)."
    )

