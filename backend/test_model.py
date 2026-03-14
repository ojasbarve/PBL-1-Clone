import joblib
import pandas as pd
from pathlib import Path

model_path = Path(__file__).resolve().parent / "friction_model.pkl"
model = joblib.load(model_path)

# Example new session
new_session = pd.DataFrame(
    [[30, 7, 3, 500, 10]],
    columns=[
        "total_clicks",
        "back_clicks",
        "retry_count",
        "dwell_time",
        "page_switch_count",
    ],
)

prediction = model.predict(new_session)
probabilities = model.predict_proba(new_session)[0]
class_to_level = {0: "Low", 1: "Medium", 2: "High"}

predicted_class = int(prediction[0])
print("Predicted class:", predicted_class)
print("Predicted level:", class_to_level.get(predicted_class, "Unknown"))
print("Class probabilities:", probabilities)
print("Low/Medium/High:", {class_to_level[i]: float(probabilities[i]) for i in range(len(probabilities))})
