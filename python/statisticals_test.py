import pymysql
import pandas as pd

from scipy.stats import chi2_contingency
from scipy.stats import fisher_exact
from scipy.stats import norm


# ============================================================
# 1. CONNECT TO MYSQL
# ============================================================

connection = pymysql.connect(
    host="localhost",
    user="root",
    password="Rohitpatel@12345",
    database="metric_diagnosis",
    port=3306
)

print("Connected to MySQL successfully!")


# ============================================================
# 2. PHASE 1
#    DYNAMICALLY FIND THE STRONGEST KPI DROP
# ============================================================

anomaly_query = """

WITH daily_metrics AS (

    SELECT
        order_date,

        COUNT(*) AS total_sessions,

        SUM(converted) AS conversions,

        AVG(converted) AS conversion_rate

    FROM ecommerce_sessions

    GROUP BY order_date
),

rolling_metrics AS (

    SELECT

        order_date,

        total_sessions,

        conversions,

        conversion_rate,

        AVG(conversion_rate) OVER (
            ORDER BY order_date
            ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING
        ) AS rolling_avg,

        STDDEV_SAMP(conversion_rate) OVER (
            ORDER BY order_date
            ROWS BETWEEN 7 PRECEDING AND 1 PRECEDING
        ) AS rolling_std

    FROM daily_metrics
),

anomalies AS (

    SELECT

        order_date,

        conversion_rate,

        rolling_avg,

        rolling_std,

        (
            conversion_rate - rolling_avg
        ) / NULLIF(rolling_std, 0)
        AS z_score

    FROM rolling_metrics

    WHERE rolling_avg IS NOT NULL
      AND rolling_std IS NOT NULL
)

SELECT

    order_date,
    conversion_rate,
    rolling_avg,
    rolling_std,
    z_score

FROM anomalies

WHERE z_score <= -2

ORDER BY z_score ASC

LIMIT 1;

"""


anomaly = pd.read_sql(
    anomaly_query,
    connection
)


# ============================================================
# 3. CHECK WHETHER ANOMALY WAS FOUND
# ============================================================

if anomaly.empty:

    print("No significant KPI drop detected.")

    connection.close()

    exit()


# ============================================================
# 4. GET DYNAMIC INCIDENT DATE
# ============================================================

incident_start = pd.to_datetime(
    anomaly.iloc[0]["order_date"]
)


# ============================================================
# 5. CREATE DYNAMIC DATE WINDOWS
# ============================================================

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


print("\n==========================================")
print("        DYNAMIC ANOMALY DETECTION")
print("==========================================")

print(
    f"Anomaly date: "
    f"{incident_start.date()}"
)

print(
    f"Baseline period: "
    f"{baseline_start.date()} "
    f"to "
    f"{baseline_end.date()}"
)

print(
    f"Incident period: "
    f"{incident_start.date()} "
    f"to "
    f"{incident_end.date()}"
)

print(
    f"Z-score: "
    f"{anomaly.iloc[0]['z_score']:.4f}"
)


# ============================================================
# 6. FIND TOP CONTRIBUTING SEGMENT
#    USING THE DYNAMIC DATES
# ============================================================

segment_query = """

WITH segment_metrics AS (

    SELECT

        category,
        region,

        SUM(
            CASE
                WHEN order_date BETWEEN %s AND %s
                THEN 1
                ELSE 0
            END
        ) AS baseline_sessions,

        SUM(
            CASE
                WHEN order_date BETWEEN %s AND %s
                THEN converted
                ELSE 0
            END
        ) AS baseline_conversions,

        SUM(
            CASE
                WHEN order_date BETWEEN %s AND %s
                THEN 1
                ELSE 0
            END
        ) AS incident_sessions,

        SUM(
            CASE
                WHEN order_date BETWEEN %s AND %s
                THEN converted
                ELSE 0
            END
        ) AS incident_conversions

    FROM ecommerce_sessions

    WHERE order_date BETWEEN %s AND %s

    GROUP BY
        category,
        region
),

segment_rates AS (

    SELECT

        category,
        region,

        baseline_sessions,
        baseline_conversions,

        incident_sessions,
        incident_conversions,

        baseline_conversions /
            NULLIF(baseline_sessions, 0)
            AS baseline_rate,

        incident_conversions /
            NULLIF(incident_sessions, 0)
            AS incident_rate

    FROM segment_metrics
),

segment_contributions AS (

    SELECT

        category,
        region,

        baseline_rate,
        incident_rate,

        baseline_sessions,

        incident_sessions,

        baseline_share,

        (
            incident_rate - baseline_rate
        ) AS rate_change

    FROM (

        SELECT

            category,
            region,

            baseline_rate,
            incident_rate,

            baseline_sessions,
            incident_sessions,

            baseline_sessions /
            NULLIF(
                SUM(baseline_sessions) OVER (),
                0
            ) AS baseline_share

        FROM segment_rates

    ) x
)

SELECT

    category,
    region,

    baseline_rate,
    incident_rate,

    rate_change,

    baseline_share,

    baseline_share * rate_change
        AS contribution

FROM segment_contributions

ORDER BY contribution ASC

LIMIT 1;

"""


segment_params = (
    baseline_start.date(),
    baseline_end.date(),

    baseline_start.date(),
    baseline_end.date(),

    incident_start.date(),
    incident_end.date(),

    incident_start.date(),
    incident_end.date(),

    baseline_start.date(),
    incident_end.date()
)


top_segment = pd.read_sql(
    segment_query,
    connection,
    params=segment_params
)


# ============================================================
# 7. EXTRACT TOP SEGMENT
# ============================================================

category = top_segment.iloc[0]["category"]
region = top_segment.iloc[0]["region"]


print("\n==========================================")
print("        TOP CONTRIBUTING SEGMENT")
print("==========================================")

print(
    f"Category: {category}"
)

print(
    f"Region: {region}"
)

print(
    f"Contribution: "
    f"{top_segment.iloc[0]['contribution'] * 100:.3f} pp"
)


# ============================================================
# 8. GET BASELINE / INCIDENT COUNTS
#    FOR THE DYNAMICALLY IDENTIFIED SEGMENT
# ============================================================

stat_query = """

SELECT

    CASE

        WHEN order_date BETWEEN %s AND %s
            THEN 'Baseline'

        WHEN order_date BETWEEN %s AND %s
            THEN 'Incident'

    END AS period,

    SUM(converted) AS conversions,

    SUM(
        CASE
            WHEN converted = 0
                THEN 1
            ELSE 0
        END
    ) AS non_conversions,

    COUNT(*) AS total_sessions

FROM ecommerce_sessions

WHERE category = %s
  AND region = %s

  AND order_date BETWEEN %s AND %s

GROUP BY

    CASE

        WHEN order_date BETWEEN %s AND %s
            THEN 'Baseline'

        WHEN order_date BETWEEN %s AND %s
            THEN 'Incident'

    END;

"""


stat_params = (

    baseline_start.date(),
    baseline_end.date(),

    incident_start.date(),
    incident_end.date(),

    category,
    region,

    baseline_start.date(),
    incident_end.date(),

    baseline_start.date(),
    baseline_end.date(),

    incident_start.date(),
    incident_end.date()
)


df = pd.read_sql(
    stat_query,
    connection,
    params=stat_params
)


print("\nData retrieved for affected segment:")
print(df)


# ============================================================
# 9. CLOSE MYSQL CONNECTION
# ============================================================

connection.close()


# ============================================================
# 10. GET BASELINE / INCIDENT ROWS
# ============================================================

baseline = df[
    df["period"] == "Baseline"
].iloc[0]

incident = df[
    df["period"] == "Incident"
].iloc[0]


# ============================================================
# 11. CONVERSION RATES
# ============================================================

baseline_rate = (
    baseline["conversions"]
    / baseline["total_sessions"]
)

incident_rate = (
    incident["conversions"]
    / incident["total_sessions"]
)


# ============================================================
# 12. EFFECT SIZE
# ============================================================

change_pp = (
    incident_rate - baseline_rate
) * 100


relative_change = (
    (incident_rate - baseline_rate)
    / baseline_rate
) * 100


# ============================================================
# 13. CONTINGENCY TABLE
# ============================================================

table = [

    [
        int(baseline["conversions"]),
        int(baseline["non_conversions"])
    ],

    [
        int(incident["conversions"]),
        int(incident["non_conversions"])
    ]

]


# ============================================================
# 14. CHI-SQUARE TEST
# ============================================================

chi2_stat, chi2_p_value, dof, expected = (
    chi2_contingency(table)
)


# ============================================================
# 15. AUTOMATIC TEST SELECTION
# ============================================================

if (expected < 5).any():

    odds_ratio, p_value = fisher_exact(table)

    test_used = "Fisher's Exact Test"

    test_statistic = odds_ratio

else:

    p_value = chi2_p_value

    test_used = "Chi-square Test"

    test_statistic = chi2_stat


# ============================================================
# 16. STATISTICAL SIGNIFICANCE
# ============================================================

alpha = 0.05

if p_value < alpha:

    significance = "STATISTICALLY SIGNIFICANT"

else:

    significance = "NOT STATISTICALLY SIGNIFICANT"


# ============================================================
# 17. 95% CONFIDENCE INTERVAL
# ============================================================

p1 = baseline_rate
p2 = incident_rate

n1 = baseline["total_sessions"]
n2 = incident["total_sessions"]


standard_error = (

    (
        p1 * (1 - p1)
        / n1
    )

    +

    (
        p2 * (1 - p2)
        / n2
    )

) ** 0.5


z_critical = norm.ppf(0.975)

difference = p2 - p1


ci_lower = (
    difference
    - z_critical * standard_error
)

ci_upper = (
    difference
    + z_critical * standard_error
)


# ============================================================
# 18. FINAL OUTPUT
# ============================================================

print("\n")
print("        METRIC DROP DIAGNOSIS")


print("\nINCIDENT ")

print(
    f"Anomaly date: "
    f"{incident_start.date()}"
)

print(
    f"Baseline: "
    f"{baseline_start.date()} "
    f"to "
    f"{baseline_end.date()}"
)

print(
    f"Incident: "
    f"{incident_start.date()} "
    f"to "
    f"{incident_end.date()}"
)


print("\nAFFECTED SEGMENT ")

print(
    f"Category: {category}"
)

print(
    f"Region: {region}"
)


print("\n BUSINESS METRICS ")

print(
    f"Baseline conversion: "
    f"{baseline_rate * 100:.2f}%"
)

print(
    f"Incident conversion: "
    f"{incident_rate * 100:.2f}%"
)

print(
    f"Absolute change: "
    f"{change_pp:.2f} percentage points"
)

print(
    f"Relative change: "
    f"{relative_change:.2f}%"
)


print("\nSTATISTICAL TEST ")

print(
    f"Test used: {test_used}"
)

print(
    f"Test statistic: "
    f"{test_statistic:.4f}"
)

print(
    f"p-value: "
    f"{p_value:.10f}"
)

if test_used == "Chi-square Test":

    print(
        f"Degrees of freedom: {dof}"
    )

print(
    f"Significance level: {alpha}"
)

print(
    f"Result: {significance}"
)


print("\n95% CONFIDENCE INTERVAL")

print(
    f"Difference: "
    f"{change_pp:.2f} percentage points"
)

print(
    f"95% CI: "
    f"[{ci_lower * 100:.2f}, "
    f"{ci_upper * 100:.2f}] percentage points"
)
