import pandas as pd
from pathlib import Path
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
import joblib

project_root = Path(__file__).resolve().parent.parent
dataset_copy_v2_path = project_root / "dataset" / "sessions_copy_v2.csv"
dataset_path = (
    dataset_copy_v2_path
    if dataset_copy_v2_path.exists()
    else (project_root / "dataset" / "sessions.csv")
)
model_path = Path(__file__).resolve().parent / "friction_model_expanded_copy.pkl"

# Load dataset
df = pd.read_csv(dataset_path)
print(f"Training dataset: {dataset_path}")

# Use all expanded, non-target session features.
feature_columns = [
    "total_clicks",
    "back_clicks",
    "retry_count",
    "dwell_time",
    "page_switch_count",
    "product_view_count",
    "add_to_cart_count",
    "remove_from_cart_count",
    "checkout_start_count",
    "checkout_abandon_count",
    "payment_failure_count",
    "coupon_apply_attempts",
    "search_query_count",
    "support_click_count",
    "avg_time_per_page_sec",
    "backtrack_rate",
    "retry_rate",
    "cart_conversion_rate",
    "checkout_completion_rate",
]
missing = [col for col in feature_columns if col not in df.columns]
if missing:
    raise ValueError(f"Missing expected expanded feature columns: {missing}")

X = df[feature_columns]

y = df["friction_class"]

# Split data
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)

# Train logistic model for 3 classes (scikit-learn >=1.8 auto-handles multiclass)
model = make_pipeline(
    StandardScaler(),
    LogisticRegression(
        solver="lbfgs",
        max_iter=2000,
    ),
)
model.fit(X_train, y_train)

# Predictions
y_pred = model.predict(X_test)

print("Accuracy:", accuracy_score(y_test, y_pred))
print(f"Feature count: {len(feature_columns)}")
print(classification_report(y_test, y_pred, target_names=["Low", "Medium", "High"], zero_division=0))

# Save model
joblib.dump(model, model_path)

print(f"Model saved as {model_path}")
