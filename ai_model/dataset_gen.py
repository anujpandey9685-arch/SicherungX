"""Generate a synthetic training set for the anomaly detector.

Features per record (roughly "activity in the last hour"):
    files_accessed      - number of files created/modified
    data_transfer_mb    - MB uploaded
    usb_copy_frequency  - USB plug/copy events
    hour_of_day         - 0-23 in the user's local time

Run:  python ai_model/dataset_gen.py
"""
import os

import numpy as np
import pandas as pd


def generate(num_samples=2000, seed=42):
    rng = np.random.default_rng(seed)

    n_normal = int(num_samples * 0.95)
    n_anom = num_samples - n_normal

    # Normal: light activity during working hours.
    normal = pd.DataFrame({
        'files_accessed': rng.poisson(20, n_normal),
        'data_transfer_mb': rng.exponential(10.0, n_normal),
        'usb_copy_frequency': rng.poisson(1, n_normal),
        'hour_of_day': rng.integers(9, 18, n_normal),
        'is_anomaly': 0,
    })

    # Anomalous: heavy transfers / mass file access, often off-hours.
    anom = pd.DataFrame({
        'files_accessed': rng.integers(200, 1000, n_anom),
        'data_transfer_mb': rng.uniform(500, 5000, n_anom),
        'usb_copy_frequency': rng.integers(10, 50, n_anom),
        'hour_of_day': rng.choice([0, 1, 2, 3, 20, 21, 22, 23], n_anom),
        'is_anomaly': 1,
    })

    df = pd.concat([normal, anom], ignore_index=True)
    df = df.sample(frac=1, random_state=seed).reset_index(drop=True)

    out = os.path.join(os.path.dirname(__file__), 'mock_dataset.csv')
    df.to_csv(out, index=False)
    print(f"Wrote {len(df)} rows to {out}")
    return out


if __name__ == '__main__':
    generate()
