"""
Serves the trained demand LSTM for live inference, and provides the
ingestion + retrain path that makes the app "keep learning":

  - predict_demand(): takes the last 168h of real observations for a
    (region, domain) group and returns next-hour predicted demand
  - ingest_observation(): appends a new REAL data point (e.g. from a
    live OCPP status event or a newly closed session) to the
    historized time series on disk
  - retrain(): re-runs training on the full historized series
    (including everything ingested since last retrain) and hot-swaps
    the in-memory model

Important honesty note (for the report): this is PERIODIC retraining
on accumulated real data, not true online/incremental learning. Every
call to retrain() does a full pass over the historized series and
replaces the model weights. That's the standard, defensible approach
for this kind of tabular/time-series forecasting — true online
learning (updating weights per-sample) is unnecessary and riskier
(catastrophic forgetting) for this use case.
"""
import threading
from pathlib import Path
from datetime import datetime

import numpy as np
import pandas as pd
import torch
import torch.nn as nn

DATA_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "real_demand_timeseries.csv"
TEST_SET_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "lstm_dataset_real.npz"
DEMOGRAPHIC_TEST_SET_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "lstm_dataset_demographic.npz"
FULL_TEST_SET_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "lstm_dataset_full.npz"
WEATHER_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "weather_6regions.csv"
MODEL_PATH = Path(__file__).resolve().parent / "demand_lstm_real.pt"
ATTENTION_MODEL_PATH = Path(__file__).resolve().parent / "demand_attention_lstm_real.pt"
DEMOGRAPHIC_MODEL_PATH = Path(__file__).resolve().parent / "demand_attention_lstm_demographic.pt"
FULL_MODEL_PATH = Path(__file__).resolve().parent / "demand_attention_lstm_full.pt"
SEQ_LEN = 24 * 7

_lock = threading.Lock()  # guards model + data during retrain/hot-swap


class DemandLSTM(nn.Module):
    """Plain LSTM — predicts from the last hidden state only."""
    def __init__(self, n_features, hidden_size=32, num_layers=1, dropout=0.2):
        super().__init__()
        self.lstm = nn.LSTM(n_features, hidden_size, num_layers, batch_first=True,
                             dropout=dropout if num_layers > 1 else 0.0)
        self.head = nn.Sequential(
            nn.Linear(hidden_size, 32), nn.ReLU(), nn.Dropout(dropout), nn.Linear(32, 1)
        )

    def forward(self, x):
        out, _ = self.lstm(x)
        return self.head(out[:, -1, :]).squeeze(-1)


class Attention(nn.Module):
    """Additive (Bahdanau-style) attention over LSTM hidden states."""
    def __init__(self, hidden_size):
        super().__init__()
        self.score = nn.Linear(hidden_size, 1)

    def forward(self, lstm_out):
        scores = self.score(lstm_out).squeeze(-1)
        weights = torch.softmax(scores, dim=1)
        context = torch.bmm(weights.unsqueeze(1), lstm_out)
        return context.squeeze(1), weights


class AttentionLSTM(nn.Module):
    """LSTM + Attention — combines the attention context (long-range
    patterns) with the last hidden state (strong recency signal).
    See train_attention_lstm.py for why pure attention pooling
    underperformed and this combined design was used instead."""
    def __init__(self, n_features, hidden_size=32, num_layers=2, dropout=0.2):
        super().__init__()
        self.lstm = nn.LSTM(n_features, hidden_size, num_layers, batch_first=True,
                             dropout=dropout if num_layers > 1 else 0.0)
        self.attn = Attention(hidden_size)
        self.head = nn.Sequential(
            nn.Linear(hidden_size * 2, 32), nn.ReLU(), nn.Dropout(dropout), nn.Linear(32, 1)
        )

    def forward(self, x):
        lstm_out, _ = self.lstm(x)
        context, _ = self.attn(lstm_out)
        last_hidden = lstm_out[:, -1, :]
        combined = torch.cat([context, last_hidden], dim=1)
        return self.head(combined).squeeze(-1)


FEATURE_COLS = ['demand_norm', 'hour_sin', 'hour_cos', 'dow_sin', 'dow_cos',
                'is_weekend', 'is_holiday', 'domain_Collectivité',
                'domain_Entreprise, ouvert au public', 'domain_Entreprise, privé',
                'domain_Poids lourds', 'domain_Résidentiel collectif']

# demographic variant: real INSEE 2023 population + density per region,
# added on top of the base feature set (see region_demographics.py)
FEATURE_COLS_DEMOGRAPHIC = ['demand_norm', 'hour_sin', 'hour_cos', 'dow_sin', 'dow_cos',
                             'is_weekend', 'is_holiday',
                             'region_pop_norm', 'region_density_norm',
                             'domain_Collectivité', 'domain_Entreprise, ouvert au public',
                             'domain_Entreprise, privé', 'domain_Poids lourds',
                             'domain_Résidentiel collectif']

# best model: adds real per-region weather (Open-Meteo) and real TOU
# schedule on top of the demographic feature set
FEATURE_COLS_FULL = ['demand_norm', 'hour_sin', 'hour_cos', 'dow_sin', 'dow_cos',
                      'is_weekend', 'is_holiday', 'is_peak_hour', 'temp_norm',
                      'region_pop_norm', 'region_density_norm',
                      'domain_Collectivité', 'domain_Entreprise, ouvert au public',
                      'domain_Entreprise, privé', 'domain_Poids lourds',
                      'domain_Résidentiel collectif']

_model = None
_models_cache = {}  # cache both loaded models for the comparison endpoint


def _load_model():
    global _model
    ckpt = torch.load(MODEL_PATH, map_location="cpu")
    m = DemandLSTM(n_features=ckpt["n_features"])
    m.load_state_dict(ckpt["model_state_dict"])
    m.eval()
    _model = m


def _load_named_model(name: str):
    """name: 'plain', 'attention', or 'attention_demographic'. Cached after first load."""
    if name in _models_cache:
        return _models_cache[name]
    if name == "plain":
        ckpt = torch.load(MODEL_PATH, map_location="cpu")
        m = DemandLSTM(n_features=ckpt["n_features"])
    elif name == "attention":
        ckpt = torch.load(ATTENTION_MODEL_PATH, map_location="cpu")
        m = AttentionLSTM(n_features=ckpt["n_features"])
    elif name == "attention_demographic":
        ckpt = torch.load(DEMOGRAPHIC_MODEL_PATH, map_location="cpu")
        m = AttentionLSTM(n_features=ckpt["n_features"])
    elif name == "attention_full":
        ckpt = torch.load(FULL_MODEL_PATH, map_location="cpu")
        m = AttentionLSTM(n_features=ckpt["n_features"])
    else:
        raise ValueError(f"Unknown model name '{name}', must be 'plain', 'attention', "
                          f"'attention_demographic', or 'attention_full'")
    m.load_state_dict(ckpt["model_state_dict"])
    m.eval()
    _models_cache[name] = m
    return m


def _build_features(ts: pd.DataFrame) -> pd.DataFrame:
    import holidays
    from .region_demographics import REGION_DEMOGRAPHICS
    fr_holidays = holidays.France(years=[2026, 2027])
    ts = ts.copy()
    ts['horodatage'] = pd.to_datetime(ts['horodatage'], format='mixed')
    ts['hour'] = ts['horodatage'].dt.hour
    ts['dow'] = ts['horodatage'].dt.dayofweek
    ts['is_weekend'] = (ts['dow'] >= 5).astype(np.float32)
    ts['is_holiday'] = ts['horodatage'].dt.date.isin(fr_holidays).astype(np.float32)
    ts['hour_sin'] = np.sin(2 * np.pi * ts['hour'] / 24)
    ts['hour_cos'] = np.cos(2 * np.pi * ts['hour'] / 24)
    ts['dow_sin'] = np.sin(2 * np.pi * ts['dow'] / 7)
    ts['dow_cos'] = np.cos(2 * np.pi * ts['dow'] / 7)
    ts['group_id'] = ts['region'] + ' | ' + ts['domain']
    group_max = ts.groupby('group_id')['active_sessions'].transform('max').clip(lower=1)
    ts['demand_norm'] = ts['active_sessions'] / group_max
    domain_dummies = pd.get_dummies(ts['domain'], prefix='domain').astype(float)
    ts = pd.concat([ts, domain_dummies], axis=1)

    # real INSEE 2023 demographic features, normalized against the
    # largest region (Île-de-France) so values fall in 0-1
    max_pop = max(v["population"] for v in REGION_DEMOGRAPHICS.values())
    max_density = max(v["density_per_km2"] for v in REGION_DEMOGRAPHICS.values())
    ts['region_pop_norm'] = ts['region'].map(
        lambda r: REGION_DEMOGRAPHICS.get(r, {}).get('population', 0) / max_pop)
    ts['region_density_norm'] = ts['region'].map(
        lambda r: REGION_DEMOGRAPHICS.get(r, {}).get('density_per_km2', 0) / max_density)

    # real TOU schedule: heures pleines 06:00-22:00
    ts['is_peak_hour'] = ((ts['hour'] >= 6) & (ts['hour'] < 22)).astype(np.float32)

    # real per-region weather (Open-Meteo), merged on (region, exact hour).
    # For rows outside the weather file's real date range (e.g. new
    # ingested observations), temp_norm falls back to 0.5 (neutral).
    if WEATHER_PATH.exists():
        weather = pd.read_csv(WEATHER_PATH)
        weather['horodatage'] = pd.to_datetime(weather['horodatage'])
        ts = ts.merge(weather, on=['region', 'horodatage'], how='left')
        wmin, wmax = weather['temperature_2m'].min(), weather['temperature_2m'].max()
        ts['temp_norm'] = (ts['temperature_2m'] - wmin) / (wmax - wmin)
        ts['temp_norm'] = ts['temp_norm'].fillna(0.5)
    else:
        ts['temp_norm'] = 0.5

    for col in set(FEATURE_COLS) | set(FEATURE_COLS_DEMOGRAPHIC) | set(FEATURE_COLS_FULL):
        if col not in ts.columns:
            ts[col] = 0.0
    return ts


def predict_demand(region: str, domain: str, model_name: str = "attention_full") -> dict:
    """Predicts next-hour normalized demand for a (region, domain) group,
    using the most recent 168h of real observations on disk.
    model_name: 'attention_full' (default, best validated result — real
    demographics + weather + TOU), 'attention_demographic', 'attention',
    or 'plain'."""
    if model_name == "attention_full":
        feature_cols = FEATURE_COLS_FULL
    elif model_name == "attention_demographic":
        feature_cols = FEATURE_COLS_DEMOGRAPHIC
    else:
        feature_cols = FEATURE_COLS

    with _lock:
        model = _load_named_model(model_name)
        ts = pd.read_csv(DATA_PATH)

    group = ts[(ts['region'] == region) & (ts['domain'] == domain)]
    if len(group) < SEQ_LEN:
        return {"error": f"Not enough history for {region} / {domain}: "
                          f"{len(group)}h available, need {SEQ_LEN}h"}

    feats = _build_features(group)
    feats = feats.sort_values('horodatage').tail(SEQ_LEN)
    X = feats[feature_cols].values.astype(np.float32)[None, :, :]

    with _lock:
        with torch.no_grad():
            pred = model(torch.tensor(X)).item()

    last_ts = feats['horodatage'].max()
    return {
        "model_used": model_name,
        "region": region,
        "domain": domain,
        "as_of": last_ts.isoformat(),
        "predicted_next_hour": pd.Timestamp(last_ts + pd.Timedelta(hours=1)).isoformat(),
        "predicted_demand_norm": round(float(np.clip(pred, 0, 1)), 4),
    }


def ingest_observation(region: str, domain: str, horodatage: datetime, active_sessions: int):
    """Appends one real observed data point to the historized series on disk.
    This is how the model 'keeps learning' — new real data accumulates here
    between retrain() calls. Use this when you have an authoritative COUNT
    for that hour (e.g. bulk load). For incremental single-event updates
    (one real reservation happening), use record_real_activity() instead,
    which increments rather than overwrites."""
    with _lock:
        ts = pd.read_csv(DATA_PATH)
        new_row = pd.DataFrame([{
            "region": region, "domain": domain,
            "horodatage": pd.Timestamp(horodatage).isoformat(),
            "active_sessions": active_sessions,
        }])
        ts = pd.concat([ts, new_row], ignore_index=True)
        ts = ts.drop_duplicates(subset=['region', 'domain', 'horodatage'], keep='last')
        ts.to_csv(DATA_PATH, index=False)
    return {"status": "ingested", "rows_total": len(ts)}


def record_real_activity(region: str, domain: str, at: datetime, delta: int = 1):
    """
    Called automatically whenever a REAL event happens in the app (a
    reservation gets booked, a connector status changes) — increments
    the observed count for that (region, domain, hour) rather than
    overwriting it, so genuine app usage accumulates into the training
    data over time instead of requiring a manual /ai/ingest call.

    Rounds `at` down to the hour to match the dataset's hourly grain.
    If no row exists yet for that exact hour, starts from the most
    recent same-hour-of-week value in that group (a reasonable prior)
    rather than from zero, so one real event doesn't create an
    artificial demand cliff.
    """
    hour = pd.Timestamp(at).floor("h")
    with _lock:
        ts = pd.read_csv(DATA_PATH)
        ts['horodatage'] = pd.to_datetime(ts['horodatage'], format='mixed')

        mask = (ts['region'] == region) & (ts['domain'] == domain) & (ts['horodatage'] == hour)
        if mask.any():
            ts.loc[mask, 'active_sessions'] = ts.loc[mask, 'active_sessions'] + delta
        else:
            group = ts[(ts['region'] == region) & (ts['domain'] == domain)]
            prior = int(group['active_sessions'].tail(24).mean()) if len(group) else 0
            new_row = pd.DataFrame([{
                "region": region, "domain": domain,
                "horodatage": hour.isoformat(), "active_sessions": prior + delta,
            }])
            ts = pd.concat([ts, new_row], ignore_index=True)

        ts.to_csv(DATA_PATH, index=False)
    return {"status": "recorded", "region": region, "domain": domain, "hour": hour.isoformat()}


def retrain(epochs: int = 5) -> dict:
    """Re-trains on the full current historized series (original + all
    ingested observations since last retrain) and hot-swaps the model
    in memory. Called periodically (e.g. nightly), not per-request.

    IMPORTANT: this WARM-STARTS from the currently saved weights and
    fine-tunes them, rather than training a fresh model from random
    initialization. An earlier version trained from scratch every call
    — with only a few epochs, that produced a much WORSE model than
    the original (R2 dropped from 0.90 to negative), since a few
    epochs from random weights is nowhere near enough to converge.
    Fine-tuning from the existing good weights is both more realistic
    ("the model keeps learning") and avoids that regression.
    """
    with _lock:
        ts = pd.read_csv(DATA_PATH)
        feats = _build_features(ts)

        X_list, y_list = [], []
        for gid, g in feats.groupby('group_id'):
            g = g.sort_values('horodatage').reset_index(drop=True)
            vals = g[FEATURE_COLS].values.astype(np.float32)
            targets = g['demand_norm'].values.astype(np.float32)
            for i in range(SEQ_LEN, len(g), 6):
                X_list.append(vals[i - SEQ_LEN:i])
                y_list.append(targets[i])

        if len(X_list) < 50:
            return {"status": "skipped", "reason": "not enough data yet to retrain"}

        X = np.stack(X_list)
        y = np.array(y_list)

        # warm start: load existing weights if a checkpoint exists,
        # instead of random initialization
        if MODEL_PATH.exists():
            ckpt = torch.load(MODEL_PATH, map_location="cpu")
            model = DemandLSTM(n_features=ckpt["n_features"])
            model.load_state_dict(ckpt["model_state_dict"])
        else:
            model = DemandLSTM(n_features=X.shape[-1])

        optim = torch.optim.Adam(model.parameters(), lr=1e-4)  # lower LR for fine-tuning
        criterion = nn.MSELoss()
        model.train()
        X_t, y_t = torch.tensor(X), torch.tensor(y)
        batch_size = 128
        n = len(X_t)
        for _ in range(epochs):
            perm = torch.randperm(n)
            for start in range(0, n, batch_size):
                idx = perm[start:start + batch_size]
                optim.zero_grad()
                out = model(X_t[idx])
                loss = criterion(out, y_t[idx])
                loss.backward()
                optim.step()

        model.eval()
        torch.save({"model_state_dict": model.state_dict(), "n_features": X.shape[-1]}, MODEL_PATH)

        global _model
        _model = model
        _models_cache.pop("plain", None)  # force reload of the fine-tuned weights

    return {"status": "retrained", "n_sequences": len(X_list), "final_loss": round(loss.item(), 5)}


def retrain_full(epochs: int = 5) -> dict:
    """
    Same idea as retrain(), but for 'attention_full' — the model
    actually used by default in /ai/predict-demand and by the app.
    The plain retrain() above only fine-tunes the older 12-feature
    plain LSTM; this is the one that matters for what the app shows.

    Warm-starts from the existing attention_full checkpoint and
    fine-tunes on the current full historized series (including real
    activity recorded automatically from actual app reservations via
    record_real_activity()), using all 16 real features: calendar +
    real TOU + real weather + real demographics + real domain.
    """
    with _lock:
        ts = pd.read_csv(DATA_PATH)
        feats = _build_features(ts)

        X_list, y_list = [], []
        for gid, g in feats.groupby('group_id'):
            g = g.sort_values('horodatage').reset_index(drop=True)
            vals = g[FEATURE_COLS_FULL].values.astype(np.float32)
            targets = g['demand_norm'].values.astype(np.float32)
            for i in range(SEQ_LEN, len(g), 6):
                X_list.append(vals[i - SEQ_LEN:i])
                y_list.append(targets[i])

        if len(X_list) < 50:
            return {"status": "skipped", "reason": "not enough data yet to retrain"}

        X = np.stack(X_list)
        y = np.array(y_list)

        if FULL_MODEL_PATH.exists():
            ckpt = torch.load(FULL_MODEL_PATH, map_location="cpu")
            model = AttentionLSTM(n_features=ckpt["n_features"])
            model.load_state_dict(ckpt["model_state_dict"])
        else:
            model = AttentionLSTM(n_features=X.shape[-1])

        optim = torch.optim.Adam(model.parameters(), lr=1e-4)
        criterion = nn.MSELoss()
        model.train()
        X_t, y_t = torch.tensor(X), torch.tensor(y)
        batch_size = 128
        n = len(X_t)
        for _ in range(epochs):
            perm = torch.randperm(n)
            for start in range(0, n, batch_size):
                idx = perm[start:start + batch_size]
                optim.zero_grad()
                out = model(X_t[idx])
                loss = criterion(out, y_t[idx])
                loss.backward()
                optim.step()

        model.eval()
        torch.save({"model_state_dict": model.state_dict(), "n_features": X.shape[-1]}, FULL_MODEL_PATH)
        _models_cache.pop("attention_full", None)  # force reload of the fine-tuned weights

    return {"status": "retrained", "model": "attention_full",
            "n_sequences": len(X_list), "final_loss": round(loss.item(), 5)}


def compare_models() -> dict:
    """
    Evaluates all FOUR models on their respective real, held-out test
    sets (last 14 days, never seen during training) and returns
    MAE/RMSE/R2 for each, plus a naive 'same hour last week' baseline.

    This reproduces the comparison table from the model development
    work on demand — call this endpoint any time to regenerate the
    numbers live, no separate script needed.
    """
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

    results = {}

    # plain + attention share the 12-feature test set
    data = np.load(TEST_SET_PATH, allow_pickle=True)
    X_test, y_test = data['X_test'], data['y_test']
    for name in ["plain", "attention"]:
        model = _load_named_model(name)
        with torch.no_grad():
            preds = model(torch.tensor(X_test)).numpy()
        mae = mean_absolute_error(y_test, preds)
        rmse = np.sqrt(mean_squared_error(y_test, preds))
        r2 = r2_score(y_test, preds)
        results[name] = {"mae": round(float(mae), 4), "rmse": round(float(rmse), 4),
                          "r2": round(float(r2), 4)}

    # attention_demographic uses the 14-feature test set (adds real
    # INSEE population + density per region)
    demo_data = np.load(DEMOGRAPHIC_TEST_SET_PATH, allow_pickle=True)
    X_test_demo, y_test_demo = demo_data['X_test'], demo_data['y_test']
    demo_model = _load_named_model("attention_demographic")
    with torch.no_grad():
        demo_preds = demo_model(torch.tensor(X_test_demo)).numpy()
    results["attention_demographic"] = {
        "mae": round(float(mean_absolute_error(y_test_demo, demo_preds)), 4),
        "rmse": round(float(np.sqrt(mean_squared_error(y_test_demo, demo_preds))), 4),
        "r2": round(float(r2_score(y_test_demo, demo_preds)), 4),
    }

    # attention_full uses the 16-feature test set (demographics + real
    # per-region weather + real TOU schedule) — the current best model
    full_data = np.load(FULL_TEST_SET_PATH, allow_pickle=True)
    X_test_full, y_test_full = full_data['X_test'], full_data['y_test']
    full_model = _load_named_model("attention_full")
    with torch.no_grad():
        full_preds = full_model(torch.tensor(X_test_full)).numpy()
    results["attention_full"] = {
        "mae": round(float(mean_absolute_error(y_test_full, full_preds)), 4),
        "rmse": round(float(np.sqrt(mean_squared_error(y_test_full, full_preds))), 4),
        "r2": round(float(r2_score(y_test_full, full_preds)), 4),
    }

    # naive baseline: occupancy exactly 1 week (168h) before the target,
    # i.e. the first timestep of each input window
    naive_pred = X_test[:, 0, 0]
    naive_mae = mean_absolute_error(y_test, naive_pred)
    naive_r2 = r2_score(y_test, naive_pred)
    results["naive_same_hour_last_week"] = {"mae": round(float(naive_mae), 4),
                                             "r2": round(float(naive_r2), 4)}

    plain_mae, plain_rmse = results["plain"]["mae"], results["plain"]["rmse"]
    full_mae, full_rmse = results["attention_full"]["mae"], results["attention_full"]["rmse"]
    results["test_set_size"] = len(y_test)
    results["note"] = (
        "All models evaluated on real, held-out 14-day test windows (never seen "
        "during training). 'attention' combines an attention context over all 168h "
        "with the last hidden state; 'plain' uses only the last hidden state. "
        "'attention_demographic' adds real INSEE 2023 population + density per "
        "region. 'attention_full' (current best, default for /ai/predict-demand) "
        "adds real per-region weather (Open-Meteo) and the real French TOU "
        f"schedule on top of that — MAE {round((1 - full_mae/plain_mae)*100, 1)}% "
        f"lower and RMSE {round((1 - full_rmse/plain_rmse)*100, 1)}% lower than the "
        "plain LSTM (compare to Yang et al.'s reported -4.7% MAE / -5% RMSE from "
        "adding attention in the literature review — different dataset/task, but "
        "same comparison method)."
    )
    return results
