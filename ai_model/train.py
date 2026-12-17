"""Train the Isolation Forest and save it as isolation_forest.pkl.

Run:  python ai_model/train.py
(If the dataset is missing it is generated first.)
"""
import os

import joblib
import pandas as pd
from sklearn.ensemble import IsolationForest

FEATURES = ['files_accessed', 'data_transfer_mb', 'usb_copy_frequency', 'hour_of_day']


def train():
    here = os.path.dirname(__file__)
    dataset = os.path.join(here, 'mock_dataset.csv')
    if not os.path.exists(dataset):
        from dataset_gen import generate
        generate()

    df = pd.read_csv(dataset)
    X = df[FEATURES]

    model = IsolationForest(n_estimators=150, contamination=0.05, random_state=42)
    model.fit(X)

    out = os.path.join(here, 'isolation_forest.pkl')
    joblib.dump(model, out)
    print(f"Model saved to {out}")


if __name__ == '__main__':
    train()
