"""Train 24-hour LSTM for joint irrigation decision and duration prediction.

Predicts:
  - Task A: irrigate_now (classification via binary logit)
  - Task B: irrigation_duration_minutes (regression on positive rows)
Tracked with local MLflow (file-based). Saves model to backend/ml/models/lstm_model.pt
and scaler to backend/ml/models/lstm_scaler.json.
Also performs fair comparison on the exact same LSTM test rows against saved tabular models.
"""

import argparse
import copy
import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    precision_score,
    recall_score,
    roc_auc_score,
)
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset

# Enable local file tracking for MLflow without deprecation exception
os.environ["MLFLOW_ALLOW_FILE_STORE"] = "true"
os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
import mlflow


# =========================================================================
# CONSTANTS & CONFIGURATION
# =========================================================================

ML_DIR = Path(__file__).resolve().parent
DATA_DIR = ML_DIR / "data"
MODELS_DIR = ML_DIR / "models"
MLRUNS_DIR = ML_DIR / "mlruns"

EXPERIMENT_NAME = "riego-irrigation"
RUN_NAME = "LSTM_Classifier_Duration"

WINDOW_SIZE = 24
HIDDEN_SIZE = 64
NUM_LAYERS = 2
DROPOUT = 0.2
LEARNING_RATE = 1e-3
BATCH_SIZE = 512
MAX_EPOCHS = 8
EARLY_STOP_PATIENCE = 2
SEED = 42


# =========================================================================
# DATASET & WINDOW INDEXING
# =========================================================================

class FieldWindowDataset(Dataset):
    """Zero-copy sliding window dataset by index.

    A sample is the last 24 hourly rows of ONE field (never mixing fields).
    Targets are those of the final (24th) row in the window.
    """

    def __init__(
        self,
        X: np.ndarray,
        y_clf: np.ndarray,
        y_dur: np.ndarray,
        sample_indices: np.ndarray,
    ):
        self.X = torch.from_numpy(X).float()
        self.y_clf = torch.from_numpy(y_clf).float()
        self.y_dur = torch.from_numpy(y_dur).float()
        self.sample_indices = sample_indices

    def __len__(self) -> int:
        return len(self.sample_indices)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        target_idx = self.sample_indices[idx]
        start_idx = target_idx - (WINDOW_SIZE - 1)
        window = self.X[start_idx : target_idx + 1]  # Shape: (24, num_features)
        return window, self.y_clf[target_idx], self.y_dur[target_idx]


def compute_sample_indices(field_ids: np.ndarray, window_size: int = 24) -> np.ndarray:
    """Find row indices that have at least (window_size - 1) prior rows for the same field."""
    indices: List[np.ndarray] = []
    unique_fields, start_indices, counts = np.unique(field_ids, return_index=True, return_counts=True)
    for start, count in zip(start_indices, counts):
        if count >= window_size:
            field_valid = np.arange(start + window_size - 1, start + count)
            indices.append(field_valid)
    return np.concatenate(indices) if indices else np.array([], dtype=int)


# =========================================================================
# MODEL ARCHITECTURE
# =========================================================================

class IrrigationLSTM(nn.Module):
    """Two-layer LSTM with dual classification logit and duration regression heads."""

    def __init__(
        self,
        input_dim: int = 51,
        hidden_dim: int = 64,
        num_layers: int = 2,
        dropout: float = 0.2,
    ):
        super().__init__()
        self.lstm = nn.LSTM(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=num_layers,
            dropout=dropout if num_layers > 1 else 0.0,
            batch_first=True,
        )
        self.fc_clf = nn.Linear(hidden_dim, 1)
        self.fc_dur = nn.Linear(hidden_dim, 1)

    def forward(self, x: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        # x: (batch_size, seq_len=24, input_dim=51)
        out, _ = self.lstm(x)
        last_hidden = out[:, -1, :]  # (batch_size, hidden_dim)
        logit = self.fc_clf(last_hidden).squeeze(-1)     # (batch_size,)
        duration = self.fc_dur(last_hidden).squeeze(-1)  # (batch_size,)
        return logit, duration


# =========================================================================
# EVALUATION & THRESHOLD SELECTION
# =========================================================================

def find_best_threshold(y_true: np.ndarray, probs: np.ndarray) -> Tuple[float, float]:
    """Find threshold on the validation set that maximizes F1 score (91 thresholds: 0.05..0.95)."""
    thresholds = np.linspace(0.05, 0.95, 91)
    best_thresh = 0.5
    best_f1 = -1.0

    for t in thresholds:
        preds = (probs >= t).astype(int)
        score = float(f1_score(y_true, preds, zero_division=0))
        if score > best_f1:
            best_f1 = score
            best_thresh = float(t)

    return best_thresh, best_f1


def evaluate_predictions(
    y_true: np.ndarray,
    probs: np.ndarray,
    dur_preds: np.ndarray,
    y_dur_true: np.ndarray,
    threshold: float,
) -> Dict[str, float]:
    """Compute classification metrics and duration MAE on positive rows."""
    preds = (probs >= threshold).astype(int)
    cm = confusion_matrix(y_true, preds, labels=[0, 1])
    tn, fp, fn, tp = int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1])

    prec = float(precision_score(y_true, preds, zero_division=0))
    rec = float(recall_score(y_true, preds, zero_division=0))
    f1 = float(f1_score(y_true, preds, zero_division=0))

    try:
        pr_auc = float(average_precision_score(y_true, probs))
    except Exception:
        pr_auc = float("nan")

    try:
        roc_auc = float(roc_auc_score(y_true, probs))
    except Exception:
        roc_auc = float("nan")

    # Duration MAE on positive ground-truth rows
    pos_mask = (y_true == 1)
    if pos_mask.sum() > 0:
        dur_mae = float(mean_absolute_error(y_dur_true[pos_mask], dur_preds[pos_mask]))
    else:
        dur_mae = 0.0

    return {
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "pr_auc": pr_auc,
        "roc_auc": roc_auc,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "tp": tp,
        "duration_mae": dur_mae,
    }


# =========================================================================
# MAIN TRAINING PIPELINE
# =========================================================================

def main():
    parser = argparse.ArgumentParser(description="Train LSTM irrigation model.")
    parser.add_argument("--device", type=str, default=None, help="Device to use: 'mps', 'cpu', etc.")
    parser.add_argument("--epochs", type=int, default=MAX_EPOCHS, help=f"Max epochs (default: {MAX_EPOCHS})")
    args = parser.parse_args()

    max_epochs = args.epochs

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    MLRUNS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Device and reproducibility
    if args.device:
        device = torch.device(args.device)
    else:
        device = torch.device(
            "mps" if hasattr(torch.backends, "mps") and torch.backends.mps.is_available() else "cpu"
        )

    torch.manual_seed(SEED)
    np.random.seed(SEED)
    if device.type == "mps":
        torch.mps.manual_seed(SEED)

    print(f"Using device: {device} (seed={SEED}, max_epochs={max_epochs})")

    # 2. Load feature columns and raw CSVs
    with open(DATA_DIR / "feature_columns.json", "r") as f:
        feature_cols: List[str] = json.load(f)

    print(f"Loading data from {DATA_DIR}...")
    train_df = pd.read_csv(DATA_DIR / "train.csv")
    val_df   = pd.read_csv(DATA_DIR / "val.csv")
    test_df  = pd.read_csv(DATA_DIR / "test.csv")

    X_train_raw = train_df[feature_cols].values.astype(np.float32)
    X_val_raw   = val_df[feature_cols].values.astype(np.float32)
    X_test_raw  = test_df[feature_cols].values.astype(np.float32)

    # 3. Fit scaler on TRAIN ONLY and apply to val/test
    train_mean = np.mean(X_train_raw, axis=0)
    train_std = np.std(X_train_raw, axis=0)
    train_std = np.where(train_std == 0.0, 1.0, train_std)

    X_train = (X_train_raw - train_mean) / train_std
    X_val   = (X_val_raw - train_mean) / train_std
    X_test  = (X_test_raw - train_mean) / train_std

    scaler_path = MODELS_DIR / "lstm_scaler.json"
    scaler_payload = {
        "features": feature_cols,
        "mean": {col: float(m) for col, m in zip(feature_cols, train_mean)},
        "std": {col: float(s) for col, s in zip(feature_cols, train_std)},
    }
    with open(scaler_path, "w") as f:
        json.dump(scaler_payload, f, indent=2)
    print(f"Saved scaler parameters to: {scaler_path}")

    # Targets
    y_train_clf = train_df["irrigate_now"].values.astype(np.float32)
    y_train_dur = train_df["irrigation_duration_minutes"].values.astype(np.float32)

    y_val_clf = val_df["irrigate_now"].values.astype(np.float32)
    y_val_dur = val_df["irrigation_duration_minutes"].values.astype(np.float32)

    y_test_clf = test_df["irrigate_now"].values.astype(np.float32)
    y_test_dur = test_df["irrigation_duration_minutes"].values.astype(np.float32)

    # 4. Sliding window index generation per field
    train_sample_idx = compute_sample_indices(train_df["field_id"].values, WINDOW_SIZE)
    val_sample_idx   = compute_sample_indices(val_df["field_id"].values, WINDOW_SIZE)
    test_sample_idx  = compute_sample_indices(test_df["field_id"].values, WINDOW_SIZE)

    print(f"Window samples — Train: {len(train_sample_idx):,}, Val: {len(val_sample_idx):,}, Test: {len(test_sample_idx):,}")

    train_dataset = FieldWindowDataset(X_train, y_train_clf, y_train_dur, train_sample_idx)
    val_dataset   = FieldWindowDataset(X_val, y_val_clf, y_val_dur, val_sample_idx)
    test_dataset  = FieldWindowDataset(X_test, y_test_clf, y_test_dur, test_sample_idx)

    train_loader = DataLoader(train_dataset, batch_size=BATCH_SIZE, shuffle=True, drop_last=False)
    val_loader   = DataLoader(val_dataset, batch_size=BATCH_SIZE, shuffle=False, drop_last=False)
    test_loader  = DataLoader(test_dataset, batch_size=BATCH_SIZE, shuffle=False, drop_last=False)

    # 5. Model, loss and optimizer
    model = IrrigationLSTM(
        input_dim=len(feature_cols),
        hidden_dim=HIDDEN_SIZE,
        num_layers=NUM_LAYERS,
        dropout=DROPOUT,
    ).to(device)

    # pos_weight from train share of window samples
    train_targets_clf = y_train_clf[train_sample_idx]
    pos_count = float((train_targets_clf == 1.0).sum())
    neg_count = float((train_targets_clf == 0.0).sum())
    pos_weight_val = neg_count / max(1.0, pos_count)
    pos_weight = torch.tensor([pos_weight_val], device=device, dtype=torch.float32)

    criterion_clf = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE)

    # 6. Training loop with early stopping on val PR-AUC
    best_val_pr_auc = -1.0
    best_model_state = None
    epochs_no_improve = 0
    actual_epochs_run = 0

    def predict_loader(loader: DataLoader) -> Tuple[np.ndarray, np.ndarray]:
        model.eval()
        all_probs: List[np.ndarray] = []
        all_durs: List[np.ndarray] = []
        with torch.no_grad():
            for x_b, _, _ in loader:
                x_b = x_b.to(device)
                logits, durs = model(x_b)
                probs = torch.sigmoid(logits).cpu().numpy()
                all_probs.append(probs)
                all_durs.append(durs.cpu().numpy())
        return np.concatenate(all_probs), np.concatenate(all_durs)

    val_targets_clf = y_val_clf[val_sample_idx]
    val_targets_dur = y_val_dur[val_sample_idx]

    test_targets_clf = y_test_clf[test_sample_idx]
    test_targets_dur = y_test_dur[test_sample_idx]

    total_train_start = time.time()
    print("\nStarting LSTM Training...")
    for epoch in range(1, max_epochs + 1):
        actual_epochs_run = epoch
        start_time = time.time()
        model.train()
        total_loss = 0.0
        num_batches = 0

        for x_b, y_c, y_d in train_loader:
            x_b = x_b.to(device)
            y_c = y_c.to(device)
            y_d = y_d.to(device)

            optimizer.zero_grad()
            logits, durs = model(x_b)

            loss_clf = criterion_clf(logits, y_c)

            # Duration loss: only count rows where irrigate_now is 1
            pos_mask = (y_c == 1.0)
            if pos_mask.any():
                dur_pred_scaled = durs[pos_mask] / 60.0
                dur_true_scaled = y_d[pos_mask] / 60.0
                loss_dur = F.huber_loss(dur_pred_scaled, dur_true_scaled, delta=1.0)
            else:
                loss_dur = torch.tensor(0.0, device=device)

            loss = loss_clf + 0.1 * loss_dur
            loss.backward()
            optimizer.step()

            total_loss += float(loss.item())
            num_batches += 1

        avg_train_loss = total_loss / max(1, num_batches)

        # Validation PR-AUC
        val_probs, _ = predict_loader(val_loader)
        try:
            val_pr_auc = float(average_precision_score(val_targets_clf, val_probs))
        except Exception:
            val_pr_auc = 0.0

        elapsed = time.time() - start_time
        print(f"Epoch {epoch}/{max_epochs} | Train Loss: {avg_train_loss:.4f} | Val PR-AUC: {val_pr_auc:.4f} | Time: {elapsed:.1f}s")

        # Check early stopping
        if val_pr_auc > best_val_pr_auc:
            best_val_pr_auc = val_pr_auc
            best_model_state = copy.deepcopy(model.state_dict())
            epochs_no_improve = 0
        else:
            epochs_no_improve += 1
            if epochs_no_improve >= EARLY_STOP_PATIENCE:
                print(f"Early stopping triggered: val PR-AUC did not improve for {EARLY_STOP_PATIENCE} consecutive epochs.")
                break

    lstm_train_time = time.time() - total_train_start

    # Restore best model weights
    if best_model_state is not None:
        model.load_state_dict(best_model_state)

    # 7. Validation evaluation and threshold selection
    val_probs, val_durs = predict_loader(val_loader)
    best_thresh, val_best_f1 = find_best_threshold(val_targets_clf, val_probs)
    val_metrics = evaluate_predictions(val_targets_clf, val_probs, val_durs, val_targets_dur, best_thresh)

    # 8. Test evaluation
    test_probs, test_durs = predict_loader(test_loader)
    test_metrics = evaluate_predictions(test_targets_clf, test_probs, test_durs, test_targets_dur, best_thresh)

    # 9. Save model weights (Never overwrite tabular models or threshold.json)
    model_save_path = MODELS_DIR / "lstm_model.pt"
    torch.save(best_model_state, model_save_path)
    print(f"\nSaved LSTM model checkpoint to: {model_save_path}")

    # 10. MLflow tracking for LSTM
    mlflow.set_tracking_uri(f"file://{MLRUNS_DIR.resolve()}")
    mlflow.set_experiment(EXPERIMENT_NAME)

    with mlflow.start_run(run_name=RUN_NAME):
        mlflow.log_params({
            "window": WINDOW_SIZE,
            "hidden_size": HIDDEN_SIZE,
            "num_layers": NUM_LAYERS,
            "dropout": DROPOUT,
            "learning_rate": LEARNING_RATE,
            "batch_size": BATCH_SIZE,
            "epochs_run": actual_epochs_run,
            "best_threshold": float(best_thresh),
            "device": str(device),
        })
        mlflow.log_metrics({f"val_{k}": v for k, v in val_metrics.items()})
        mlflow.log_metrics({f"test_{k}": v for k, v in test_metrics.items()})
        mlflow.log_metric("training_time_seconds", float(lstm_train_time))
        mlflow.log_artifact(str(scaler_path))
        mlflow.log_artifact(str(model_save_path))

    # 11. Fair comparison: score tabular models on exact same test rows
    tab_clf_path = MODELS_DIR / "best_classifier.joblib"
    tab_reg_path = MODELS_DIR / "best_regressor.joblib"
    thresh_path  = MODELS_DIR / "threshold.json"

    tab_test_metrics = None
    tab_clf_name = "Tabular"
    tab_reg_name = "Tabular"

    if tab_clf_path.exists() and tab_reg_path.exists() and thresh_path.exists():
        with open(thresh_path, "r") as f:
            thresh_data = json.load(f)
        tab_thresh = float(thresh_data["decision_threshold"])
        tab_clf_name = thresh_data.get("best_classifier", "BestClassifier")
        tab_reg_name = thresh_data.get("best_regressor", "BestRegressor")

        tab_clf = joblib.load(tab_clf_path)
        tab_reg = joblib.load(tab_reg_path)

        # Subset test_df to the exact same 24-hour window test rows
        X_test_sub = test_df[feature_cols].iloc[test_sample_idx]
        tab_probs = tab_clf.predict_proba(X_test_sub)[:, 1]
        tab_durs  = tab_reg.predict(X_test_sub)

        tab_test_metrics = evaluate_predictions(
            test_targets_clf,
            tab_probs,
            tab_durs,
            test_targets_dur,
            tab_thresh,
        )

        with mlflow.start_run(run_name="Tabular_on_LSTM_rows"):
            mlflow.log_params({
                "best_classifier": tab_clf_name,
                "best_regressor": tab_reg_name,
                "decision_threshold": tab_thresh,
                "test_sample_count": len(test_sample_idx),
            })
            mlflow.log_metrics({f"test_{k}": v for k, v in tab_test_metrics.items()})

    # 12. Print Comparison Table
    print("\n" + "=" * 95)
    print("MODEL COMPARISON ON IDENTICAL TEST ROWS (FULL 24H WINDOW)")
    print("=" * 95)

    comparison_rows = [
        {
            "Model": "LSTM (2-layer, 24h seq)",
            "Test F1": f"{test_metrics['f1']:.4f}",
            "PR-AUC": f"{test_metrics['pr_auc']:.4f}",
            "ROC-AUC": f"{test_metrics['roc_auc']:.4f}",
            "Duration MAE (min)": f"{test_metrics['duration_mae']:.2f}",
            "Training Time": f"{lstm_train_time:.1f}s",
        }
    ]

    if tab_test_metrics is not None:
        comparison_rows.append({
            "Model": f"{tab_clf_name} + {tab_reg_name}",
            "Test F1": f"{tab_test_metrics['f1']:.4f}",
            "PR-AUC": f"{tab_test_metrics['pr_auc']:.4f}",
            "ROC-AUC": f"{tab_test_metrics['roc_auc']:.4f}",
            "Duration MAE (min)": f"{tab_test_metrics['duration_mae']:.2f}",
            "Training Time": "~24s (full dataset)",
        })

    pd.set_option("display.max_columns", 10)
    pd.set_option("display.width", 1000)
    comp_df = pd.DataFrame(comparison_rows)
    print(comp_df.to_string(index=False))
    print("=" * 95)


if __name__ == "__main__":
    main()
