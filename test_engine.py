from python.diagnosis_engine import (
    get_connection,
    detect_anomaly,
    find_top_segment,
    statistical_test
)

import pandas as pd


connection = get_connection()

print("Connection successful!")


# --------------------------------------------
# Detect anomaly
# --------------------------------------------

anomaly = detect_anomaly(connection)

print("\nANOMALY")
print(anomaly)


# --------------------------------------------
# Create date windows
# --------------------------------------------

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


# --------------------------------------------
# Find top segment
# --------------------------------------------

segment = find_top_segment(
    connection,
    baseline_start.date(),
    baseline_end.date(),
    incident_start.date(),
    incident_end.date()
)

print("\nTOP SEGMENT")
print(segment)


# --------------------------------------------
# Statistical test
# --------------------------------------------

result = statistical_test(
    connection,

    segment["category"],
    segment["region"],

    baseline_start.date(),
    baseline_end.date(),

    incident_start.date(),
    incident_end.date()
)

print("\nSTATISTICAL RESULT")

for key, value in result.items():
    print(key, ":", value)


connection.close()