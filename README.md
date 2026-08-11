# 📊 Metric Drop Diagnosis Engine

An end-to-end analytics system that detects KPI anomalies, identifies the segments driving the decline, statistically validates the change, and ranks potential business root causes.

## 🔍 What It Does

- Detects conversion-rate anomalies using rolling averages and Z-scores
- Identifies the category/region segments contributing to the decline
- Decomposes changes into rate, mix, and interaction effects
- Matches affected segments with relevant business events
- Ranks root-cause hypotheses using a scoring framework
- Validates conversion-rate changes using Chi-square / Fisher's Exact tests
- Calculates 95% confidence intervals
- Provides an interactive Streamlit dashboard

## 🛠️ Tech Stack

**MySQL · Python · Pandas · NumPy · SciPy · Plotly · Streamlit**

## 🏗️ Pipeline

```text
KPI Anomaly Detection
        ↓
Segment Contribution Analysis
        ↓
Rate / Mix Decomposition
        ↓
Business Event Matching
        ↓
Statistical Validation
        ↓
Root-Cause Ranking
        ↓
Streamlit Dashboard