import pandas as pd
import numpy as np
from pathlib import Path

np.random.seed(42)

num_sessions = 2000

data = {
    "session_id": range(1, num_sessions + 1),
    "total_clicks": np.random.randint(5, 50, num_sessions),
    "back_clicks": np.random.randint(0, 10, num_sessions),
    "retry_count": np.random.randint(0, 6, num_sessions),
    "dwell_time": np.random.randint(10, 600, num_sessions),  # seconds
    "page_switch_count": np.random.randint(1, 15, num_sessions)
}

df = pd.DataFrame(data)

# 3-class friction labeling logic:
# 0 = Low, 1 = Medium, 2 = High
high_mask = (
    (df["retry_count"] >= 4)
    | (df["back_clicks"] >= 7)
    | (df["dwell_time"] >= 480)
)
medium_mask = (
    (df["retry_count"].between(2, 3))
    | (df["back_clicks"].between(4, 6))
    | (df["dwell_time"].between(280, 479))
)

df["friction_class"] = np.select(
    [high_mask, medium_mask],
    [2, 1],
    default=0,
)
df["friction_level"] = df["friction_class"].map({0: "Low", 1: "Medium", 2: "High"})

project_root = Path(__file__).resolve().parent.parent
output_path = project_root / "dataset" / "sessions.csv"
df.to_csv(output_path, index=False)

print("Dataset generated successfully!")
print(df["friction_level"].value_counts().sort_index())
print(df.head())
