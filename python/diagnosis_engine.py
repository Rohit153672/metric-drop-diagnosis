import pymysql
import pandas as pd

from scipy.stats import chi2_contingency, fisher_exact, norm


# ============================================================
# MYSQL CONNECTION
# ============================================================

def get_connection():

    return pymysql.connect(
        host="localhost",
        user="root",
        password="Rohitpatel@12345",
        database="metric_diagnosis",
        port=3306
    )


# ============================================================
# PHASE 1 — FIND ANOMALY
# ============================================================

def detect_anomaly(connection):

    query = """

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
            ) / NULLIF(rolling_std, 0) AS z_score

        FROM rolling_metrics

        WHERE rolling_avg IS NOT NULL
          AND rolling_std IS NOT NULL
    )

    SELECT
        order_date,
        conversion_rate,
        rolling_avg,
        z_score

    FROM anomalies

    WHERE z_score <= -2

    ORDER BY z_score ASC

    LIMIT 1;

    """

    result = pd.read_sql(query, connection)

    if result.empty:
        return None

    return result.iloc[0]


# ============================================================
# CATEGORY CONTRIBUTION ANALYSIS
# ============================================================

def get_category_contributions(
    connection,
    baseline_start,
    baseline_end,
    incident_start,
    incident_end
):

    query = """

    WITH category_metrics AS (

        SELECT
            category,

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

        GROUP BY category
    ),

    category_rates AS (

        SELECT
            category,

            baseline_sessions,

            baseline_conversions /
                NULLIF(baseline_sessions, 0)
                AS baseline_rate,

            incident_conversions /
                NULLIF(incident_sessions, 0)
                AS incident_rate

        FROM category_metrics
    ),

    category_effects AS (

        SELECT
            category,

            baseline_rate,
            incident_rate,

            (
                incident_rate - baseline_rate
            ) AS rate_change,

            (
                baseline_sessions /
                SUM(baseline_sessions) OVER ()
            ) AS baseline_share

        FROM category_rates
    )

    SELECT

        category,

        ROUND(
            baseline_rate * 100,
            2
        ) AS baseline_rate_pct,

        ROUND(
            incident_rate * 100,
            2
        ) AS incident_rate_pct,

        ROUND(
            rate_change * 100,
            2
        ) AS rate_change_pp,

        ROUND(
            baseline_share * rate_change * 100,
            3
        ) AS contribution_pp

    FROM category_effects

    ORDER BY contribution_pp ASC;

    """

    params = (

        # Baseline sessions
        baseline_start,
        baseline_end,

        # Baseline conversions
        baseline_start,
        baseline_end,

        # Incident sessions
        incident_start,
        incident_end,

        # Incident conversions
        incident_start,
        incident_end,

        # Overall date range
        baseline_start,
        incident_end
    )

    return pd.read_sql(
        query,
        connection,
        params=params
    )

# ============================================================
# GET DAILY METRIC TREND
# ============================================================

def get_daily_trend(
    connection,
    start_date,
    end_date,
    category=None,
    region=None
):

    if category is None and region is None:

        query = """

        SELECT
            order_date,
            COUNT(*) AS sessions,
            SUM(converted) AS conversions,
            AVG(converted) * 100 AS conversion_rate

        FROM ecommerce_sessions

        WHERE order_date BETWEEN %s AND %s

        GROUP BY order_date

        ORDER BY order_date;

        """

        params = (
            start_date,
            end_date
        )

    else:

        query = """

        SELECT
            order_date,
            COUNT(*) AS sessions,
            SUM(converted) AS conversions,
            AVG(converted) * 100 AS conversion_rate

        FROM ecommerce_sessions

        WHERE order_date BETWEEN %s AND %s

          AND category = %s
          AND region = %s

        GROUP BY order_date

        ORDER BY order_date;

        """

        params = (
            start_date,
            end_date,
            category,
            region
        )

    return pd.read_sql(
        query,
        connection,
        params=params
    )

# ============================================================
# PHASE 2 — FIND TOP SEGMENT
# ============================================================

def find_top_segment(
    connection,
    baseline_start,
    baseline_end,
    incident_start,
    incident_end
):

    query = """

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
    )

    SELECT

        category,
        region,

        baseline_conversions /
            NULLIF(baseline_sessions, 0)
            AS baseline_rate,

        incident_conversions /
            NULLIF(incident_sessions, 0)
            AS incident_rate,

        baseline_sessions /
            NULLIF(
                SUM(baseline_sessions) OVER (),
                0
            ) AS baseline_share

    FROM segment_metrics

    ORDER BY

        (
            baseline_sessions /
            NULLIF(
                SUM(baseline_sessions) OVER (),
                0
            )
        )
        *
        (
            incident_conversions /
            NULLIF(incident_sessions, 0)
            -
            baseline_conversions /
            NULLIF(baseline_sessions, 0)
        )

    ASC

    LIMIT 1;

    """

    params = (
        baseline_start,
        baseline_end,

        baseline_start,
        baseline_end,

        incident_start,
        incident_end,

        incident_start,
        incident_end,

        baseline_start,
        incident_end
    )

    result = pd.read_sql(
        query,
        connection,
        params=params
    )

    return result.iloc[0]


# ============================================================
# STATISTICAL TEST
# ============================================================

def statistical_test(
    connection,
    category,
    region,
    baseline_start,
    baseline_end,
    incident_start,
    incident_end
):

    query = """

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

    params = (

        baseline_start,
        baseline_end,

        incident_start,
        incident_end,

        category,
        region,

        baseline_start,
        incident_end,

        baseline_start,
        baseline_end,

        incident_start,
        incident_end
    )

    df = pd.read_sql(
        query,
        connection,
        params=params
    )

    baseline = df[
        df["period"] == "Baseline"
    ].iloc[0]

    incident = df[
        df["period"] == "Incident"
    ].iloc[0]

    baseline_rate = (
        baseline["conversions"]
        / baseline["total_sessions"]
    )

    incident_rate = (
        incident["conversions"]
        / incident["total_sessions"]
    )

    change_pp = (
        incident_rate - baseline_rate
    ) * 100

    relative_change = (
        (incident_rate - baseline_rate)
        / baseline_rate
    ) * 100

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

    chi2_stat, chi2_p, dof, expected = (
        chi2_contingency(table)
    )

    if (expected < 5).any():

        odds_ratio, p_value = fisher_exact(table)

        test_used = "Fisher's Exact Test"

        test_statistic = odds_ratio

    else:

        p_value = chi2_p

        test_used = "Chi-square Test"

        test_statistic = chi2_stat

    # Confidence interval

    p1 = baseline_rate
    p2 = incident_rate

    n1 = baseline["total_sessions"]
    n2 = incident["total_sessions"]

    standard_error = (

        (
            p1 * (1 - p1) / n1
        )

        +

        (
            p2 * (1 - p2) / n2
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

    return {
        "baseline_rate": baseline_rate * 100,
        "incident_rate": incident_rate * 100,
        "change_pp": change_pp,
        "relative_change": relative_change,
        "test_used": test_used,
        "test_statistic": test_statistic,
        "p_value": p_value,
        "ci_lower": ci_lower * 100,
        "ci_upper": ci_upper * 100
    }

# ============================================================
# PHASE 4 + PHASE 5
# EXACT RANKED HYPOTHESIS ENGINE
# ============================================================

def get_root_cause_hypotheses(
    connection,
    baseline_start,
    baseline_end,
    incident_start,
    incident_end
):

    query = """

    WITH

    /* ========================================================
       1. FIND SEGMENT CONTRIBUTIONS
       ======================================================== */

    segment_metrics AS (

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

    segment_contributions AS (

        SELECT
            category,
            region,

            baseline_sessions,

            baseline_conversions /
                NULLIF(baseline_sessions, 0)
                AS baseline_rate,

            incident_conversions /
                NULLIF(incident_sessions, 0)
                AS incident_rate

        FROM segment_metrics
    ),

    segment_ranked AS (

        SELECT
            category,
            region,

            baseline_rate,
            incident_rate,

            (
                incident_rate - baseline_rate
            ) AS rate_change,

            (
                baseline_sessions /
                SUM(baseline_sessions) OVER ()
            ) AS baseline_share

        FROM segment_contributions
    ),

    ranked_segments AS (

        SELECT
            category,
            region,

            baseline_rate,
            incident_rate,

            rate_change,

            baseline_share,

            baseline_share * rate_change
                AS contribution,

            RANK() OVER (
                ORDER BY baseline_share * rate_change
            ) AS contribution_rank

        FROM segment_ranked
    ),

    /* ========================================================
       2. IDENTIFY PRIMARY AFFECTED SEGMENT
       ======================================================== */

    primary_segment AS (

        SELECT
            category,
            region,
            baseline_rate,
            incident_rate,
            rate_change,
            contribution

        FROM ranked_segments

        WHERE contribution_rank = 1

        LIMIT 1
    ),

    /* ========================================================
       3. RATE VS MIX EFFECT
       ======================================================== */

    user_device_metrics AS (

        SELECT
            user_type,
            device,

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
            user_type,
            device
    ),

    user_device_effects AS (

        SELECT
            user_type,
            device,

            baseline_sessions /
                SUM(baseline_sessions) OVER ()
                AS baseline_share,

            incident_sessions /
                SUM(incident_sessions) OVER ()
                AS incident_share,

            baseline_conversions /
                NULLIF(baseline_sessions, 0)
                AS baseline_rate,

            incident_conversions /
                NULLIF(incident_sessions, 0)
                AS incident_rate

        FROM user_device_metrics
    ),

    overall_decomposition AS (

        SELECT

            SUM(
                baseline_share *
                (incident_rate - baseline_rate)
            ) AS total_rate_effect,

            SUM(
                (incident_share - baseline_share) *
                baseline_rate
            ) AS total_mix_effect,

            SUM(
                (incident_share - baseline_share) *
                (incident_rate - baseline_rate)
            ) AS total_interaction_effect

        FROM user_device_effects
    ),

    /* ========================================================
       4. MATCH BUSINESS EVENTS
       ======================================================== */

    event_candidates AS (

        SELECT

            e.event_id,
            e.event_name,
            e.event_type,
            e.description,

            CASE
                WHEN e.category = p.category THEN 2
                WHEN e.category IS NULL THEN 1
                ELSE 0
            END AS category_score,

            CASE
                WHEN e.region = p.region THEN 2
                WHEN e.region IS NULL THEN 1
                ELSE 0
            END AS region_score

        FROM primary_segment p

        JOIN business_events e

            ON e.event_start_date <= %s

            AND e.event_end_date >= %s

            AND (
                e.category = p.category
                OR e.category IS NULL
            )

            AND (
                e.region = p.region
                OR e.region IS NULL
            )
    ),

    scored_events AS (

        SELECT

            event_id,
            event_name,
            event_type,
            description,

            category_score,
            region_score,

            (
                category_score +
                region_score +
                1 +
                1
            ) AS match_score

        FROM event_candidates
    ),

    /* ========================================================
       5. DETERMINE OVERALL DIAGNOSIS
       ======================================================== */

    diagnosis AS (

        SELECT

            CASE

                WHEN ABS(total_rate_effect)
                     >
                     ABS(total_mix_effect)

                THEN 'TRUE RATE DETERIORATION'

                WHEN ABS(total_mix_effect)
                     >
                     ABS(total_rate_effect)

                THEN 'MIX SHIFT'

                ELSE 'MIXED EFFECT'

            END AS diagnosis,

            total_rate_effect,
            total_mix_effect,
            total_interaction_effect

        FROM overall_decomposition
    )

    /* ========================================================
       6. FINAL HYPOTHESIS OUTPUT
       ======================================================== */

    SELECT

        'PRIMARY SEGMENT' AS hypothesis_type,

        CONCAT(
            'Conversion deterioration in ',
            p.category,
            ' / ',
            p.region
        ) AS hypothesis,

        ROUND(
            p.rate_change * 100,
            2
        ) AS rate_change_pp,

        ROUND(
            p.contribution * 100,
            3
        ) AS contribution_pp,

        d.diagnosis,

        NULL AS event_type,

        NULL AS event_match_score,

        CASE
            WHEN d.diagnosis = 'TRUE RATE DETERIORATION'
                THEN 8

            WHEN d.diagnosis = 'MIXED EFFECT'
                THEN 6

            ELSE 3

        END AS hypothesis_score

    FROM primary_segment p

    CROSS JOIN diagnosis d


    UNION ALL


    SELECT

        'BUSINESS EVENT' AS hypothesis_type,

        e.event_name AS hypothesis,

        ROUND(
            p.rate_change * 100,
            2
        ) AS rate_change_pp,

        ROUND(
            p.contribution * 100,
            3
        ) AS contribution_pp,

        d.diagnosis,

        e.event_type,

        e.match_score AS event_match_score,

        (
            e.match_score +

            CASE
                WHEN d.diagnosis = 'TRUE RATE DETERIORATION'
                    THEN 3

                WHEN d.diagnosis = 'MIXED EFFECT'
                    THEN 2

                ELSE 1

            END

        ) AS hypothesis_score

    FROM scored_events e

    CROSS JOIN primary_segment p

    CROSS JOIN diagnosis d

    ORDER BY hypothesis_score DESC;

    """

    params = (

        # --------------------------------------------
        # Segment metrics
        # --------------------------------------------

        baseline_start,
        baseline_end,

        baseline_start,
        baseline_end,

        incident_start,
        incident_end,

        incident_start,
        incident_end,

        baseline_start,
        incident_end,


        # --------------------------------------------
        # User/device metrics
        # --------------------------------------------

        baseline_start,
        baseline_end,

        baseline_start,
        baseline_end,

        incident_start,
        incident_end,

        incident_start,
        incident_end,

        baseline_start,
        incident_end,


        # --------------------------------------------
        # Event matching
        # --------------------------------------------

        incident_end,
        incident_start
    )

    return pd.read_sql(
        query,
        connection,
        params=params
    )

