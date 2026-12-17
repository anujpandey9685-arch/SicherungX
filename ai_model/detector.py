"""Load the trained model and score activity.

analyze() returns (is_anomaly, risk_score) where risk_score is 0-100 and
is_anomaly is derived from the same threshold the backend uses for alerts,
so the two numbers never disagree.
"""
import os

import joblib
import pandas as pd

FEATURES = ['files_accessed', 'data_transfer_mb', 'usb_copy_frequency', 'hour_of_day']


class BehaviorDetector:
    def __init__(self, model_path=None, risk_threshold=70.0):
        self.model_path = model_path or os.path.join(
            os.path.dirname(__file__), 'isolation_forest.pkl')
        if not os.path.exists(self.model_path):
            raise FileNotFoundError(
                "Model not found. Run: python ai_model/train.py")
        self.model = joblib.load(self.model_path)
        self.risk_threshold = risk_threshold

    def analyze(self, files_accessed, data_transfer_mb, usb_copy_frequency, hour_of_day):
        row = pd.DataFrame(
            [[files_accessed, data_transfer_mb, usb_copy_frequency, hour_of_day]],
            columns=FEATURES,
        )

        # decision_function: higher = more normal, lower/negative = more anomalous.
        # The model's decision boundary is score == 0, so we pin that to the
        # alert threshold. Anything the model calls anomalous (score < 0) then
        # scores above the threshold, keeping risk_score and alerts in agreement.
        score = float(self.model.decision_function(row)[0])

        risk = self.risk_threshold - (score * 200.0)
        risk = max(0.0, min(100.0, risk))

        is_anomaly = 1 if risk >= self.risk_threshold else 0
        return is_anomaly, round(risk, 2)
