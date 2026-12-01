"""
The app's demand model (AttentionLSTM, train_attention_lstm.py) retrained on HOURLY DEMAND PER STATION
(Paris Belib, 71 stations with records, 3 Jul to 2 Oct 2020).

Unchanged from the app
  - AttentionLSTM: 2-layer LSTM (32 units, dropout 0.2) -> additive attention over the 168 hidden states,
    concatenated with the last hidden state -> Linear(64,32) -> ReLU -> Dropout(0.2) -> Linear(32,1)
  - 168-hour input window, 16 features per hour, target = demand in the NEXT hour
  - Adam lr 1e-3, MSE loss, batch 128, 15 epochs, seed 42

Changed for the new data (one series per station instead of per region and domain)
  - demand_norm = plugs charging / 3 (station capacity) instead of / group maximum
  - region population and density -> rated power per plug and plugs in service
  - 5 usage-domain flags -> 4 area flags (north, south, east, west) + 1 "hour filled in" flag
  - invalid or stuck hours are never targets; as inputs they are filled with the station's weekly profile
  - the best epoch is chosen on the validation days (the app version had no validation set)

Data split (by days)
  - first two months, 3 Jul to 2 Sep 2020: 70 % train, 15 % validation, 15 % test
  - 3rd month, 3 Sep to 2 Oct 2020: never used for training, compared with the actual data in two ways:
      next hour  : each hour forecast from the real previous 168 hours (how the app uses the model)
      day ahead  : at midnight, the model forecasts the 24 hours of the day, feeding its own forecasts
                   back in, using only data up to the day before

Files needed in --data-dir: stations.csv, station_demand_hourly.csv, weather_paris_hourly.csv (optional)
Run:  python train_station_lstm.py --data-dir .          (add --skip-lstm to run only the comparison methods)
"""
import argparse, json, os, time
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

DAY0, TWO_MONTHS_END, MONTH3_END = pd.Timestamp("2020-07-03"), pd.Timestamp("2020-09-02"), pd.Timestamp("2020-10-02")
SPLIT = (0.70, 0.15, 0.15)
SEQ = 168
HOLIDAYS = {pd.Timestamp("2020-07-14"), pd.Timestamp("2020-08-15")}
AREAS = ["north", "south", "east", "west"]
FEATURES = ["demand_norm", "hour_sin", "hour_cos", "dow_sin", "dow_cos", "is_weekend", "is_holiday", "is_peak_hour", "temp_norm",
            "rated_power_norm", "in_service_norm"] + [f"area_{a}" for a in AREAS] + ["filled_in"]          # 16, as in the app
APP = dict(hidden=32, layers=2, dropout=0.2, lr=1e-3, batch=128, epochs=15, seed=42)


# ---------------------------------------------------------------- data
def load(data_dir):
    st = pd.read_csv(os.path.join(data_dir, "stations.csv"))
    h = pd.read_csv(os.path.join(data_dir, "station_demand_hourly.csv"), parse_dates=["timestamp_local"])
    hours = pd.date_range(DAY0, MONTH3_END + pd.Timedelta(hours=23), freq="h")
    h = h[h.timestamp_local.isin(hours)]
    first2 = h[h.timestamp_local < TWO_MONTHS_END + pd.Timedelta(days=1)]
    charged = first2[first2.valid == 1].groupby("station_id").plugs_charging.sum()
    keep = st[(st.status != "never in service") & st.station_id.isin(charged[charged > 0].index)].station_id.tolist()
    dropped = sorted(set(st.station_id) - set(keep))
    piv = lambda c: h.pivot(index="timestamp_local", columns="station_id", values=c).reindex(index=hours, columns=keep).values.T
    Y = np.where(piv("valid") == 1, piv("plugs_charging"), np.nan)          # stations x hours, NaN = invalid / stuck
    insvc = np.nan_to_num(piv("plugs_in_service"), nan=3.0)
    st = st.set_index("station_id").loc[keep]
    wf = os.path.join(data_dir, "weather_paris_hourly.csv")
    temp = pd.read_csv(wf, parse_dates=["timestamp_local"]).set_index("timestamp_local").temp_c.reindex(hours).values if os.path.exists(wf) else np.full(len(hours), np.nan)
    return st, keep, dropped, hours, Y, insvc, temp


def splits():
    days = pd.date_range(DAY0, TWO_MONTHS_END, freq="D"); n = len(days); a = int(round(SPLIT[0] * n)); b = a + int(round(SPLIT[1] * n))
    return {"train": days[:a], "val": days[a:b], "test": days[b:], "month3": pd.date_range(TWO_MONTHS_END + pd.Timedelta(days=1), MONTH3_END, freq="D")}


def build_features(st, hours, Y, insvc, temp, train_days):
    n, T = Y.shape; how = (hours.dayofweek * 24 + hours.hour).values; tr = np.isin(hours.normalize(), train_days)
    prof = np.zeros((n, 168))
    for k in range(168):
        m = tr & (how == k)
        with np.errstate(all="ignore"): prof[:, k] = np.nanmean(Y[:, m], axis=1)
    prof = np.where(np.isnan(prof), np.nanmean(np.where(tr, Y, np.nan), axis=1)[:, None], prof); prof = np.nan_to_num(prof)
    Yfill = np.where(np.isnan(Y), prof[:, how], Y)
    t_lo, t_hi = np.nanmin(temp[tr]) if np.isfinite(temp[tr]).any() else 0, np.nanmax(temp[tr]) if np.isfinite(temp[tr]).any() else 1
    tn = np.clip((temp - t_lo) / max(t_hi - t_lo, 1e-6), 0, 1); tn = np.where(np.isnan(tn), 0.5, tn)            # missing weather -> 0.5 (as in the app)
    hr, dw = hours.hour.values, hours.dayofweek.values; hol = np.array([t.normalize() in HOLIDAYS for t in hours], float)
    cal = np.column_stack([np.sin(2 * np.pi * hr / 24), np.cos(2 * np.pi * hr / 24), np.sin(2 * np.pi * dw / 7), np.cos(2 * np.pi * dw / 7), (dw >= 5).astype(float), hol, ((hr >= 6) & (hr < 22)).astype(float), tn])
    X = np.zeros((n, T, len(FEATURES)), np.float32)
    X[:, :, 0] = Yfill / 3.0; X[:, :, 1:9] = cal[None]
    X[:, :, 9] = (st.rated_power_kw_per_plug.values / 22.0)[:, None]; X[:, :, 10] = insvc / 3.0
    for j, a in enumerate(AREAS): X[:, :, 11 + j] = (st.area.values == a).astype(float)[:, None]
    X[:, :, 15] = np.isnan(Y).astype(float)
    return X, prof, how


def target_index(days, hours, need_valid, Y):
    """(station, hour) pairs whose target hour lies in `days`; hour must have 168 h of history."""
    pos = np.where(np.isin(hours.normalize(), days))[0]; pos = pos[pos >= SEQ]
    s, t = np.meshgrid(np.arange(Y.shape[0]), pos, indexing="ij"); s, t = s.ravel(), t.ravel()
    if need_valid: ok = np.isfinite(Y[s, t]); s, t = s[ok], t[ok]
    return s, t


def scores(y, p, kw):
    m = np.isfinite(y) & np.isfinite(p)
    return dict(MAE_plugs=mean_absolute_error(y[m], p[m]), RMSE_plugs=mean_squared_error(y[m], p[m]) ** .5, R2=r2_score(y[m], p[m]), MAE_kWh=mean_absolute_error(y[m] * kw[m], p[m] * kw[m]), n_station_hours=int(m.sum()))


# ---------------------------------------------------------------- the app's model (unchanged)
def make_model(n_features):
    import torch, torch.nn as nn

    class Attention(nn.Module):
        def __init__(self, hidden_size):
            super().__init__(); self.score = nn.Linear(hidden_size, 1)
        def forward(self, lstm_out):
            weights = torch.softmax(self.score(lstm_out).squeeze(-1), dim=1)
            return torch.bmm(weights.unsqueeze(1), lstm_out).squeeze(1), weights

    class AttentionLSTM(nn.Module):
        def __init__(self, n_features, hidden_size=32, num_layers=2, dropout=0.2):
            super().__init__()
            self.lstm = nn.LSTM(n_features, hidden_size, num_layers, batch_first=True, dropout=dropout if num_layers > 1 else 0.0)
            self.attn = Attention(hidden_size)
            self.head = nn.Sequential(nn.Linear(hidden_size * 2, 32), nn.ReLU(), nn.Dropout(dropout), nn.Linear(32, 1))
        def forward(self, x):
            lstm_out, _ = self.lstm(x); context, _ = self.attn(lstm_out)
            return self.head(torch.cat([context, lstm_out[:, -1, :]], dim=1)).squeeze(-1)

    return AttentionLSTM(n_features, APP["hidden"], APP["layers"], APP["dropout"])


def train_lstm(X, Y, idx, out_dir):
    import torch
    torch.manual_seed(APP["seed"]); np.random.seed(APP["seed"])
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu"); print(f"[LSTM] device {dev}", flush=True)
    model = make_model(X.shape[-1]).to(dev); opt = torch.optim.Adam(model.parameters(), lr=APP["lr"]); lossf = torch.nn.MSELoss()
    Xt = torch.tensor(X); off = torch.arange(-SEQ, 0)

    def get(s, t):
        win = torch.tensor(t)[:, None] + off[None, :]; return Xt[torch.tensor(s)[:, None], win].to(dev)

    def predict(s, t, bs=2048):
        model.eval(); out = []
        with torch.no_grad():
            for i in range(0, len(s), bs): out.append(model(get(s[i:i + bs], t[i:i + bs])).cpu().numpy())
        return np.clip(np.concatenate(out) * 3.0, 0, 3)                     # back to plugs

    (s_tr, t_tr), (s_va, t_va) = idx["train"], idx["val"]
    y_tr = torch.tensor(Y[s_tr, t_tr] / 3.0, dtype=torch.float32)
    print(f"[LSTM] training samples {len(s_tr):,} | validation samples {len(s_va):,}", flush=True)
    best, best_state, hist = np.inf, None, []
    for ep in range(1, APP["epochs"] + 1):
        model.train(); t0 = time.time(); perm = np.random.permutation(len(s_tr)); ls = []
        for i in range(0, len(perm), APP["batch"]):
            b = perm[i:i + APP["batch"]]; xb = get(s_tr[b], t_tr[b]); yb = y_tr[b].to(dev)
            opt.zero_grad(); loss = lossf(model(xb), yb); loss.backward(); opt.step(); ls.append(loss.item())
        pv = predict(s_va, t_va); v = mean_absolute_error(Y[s_va, t_va], pv)
        hist.append(dict(epoch=ep, train_mse=float(np.mean(ls)), val_mae_plugs=float(v), seconds=round(time.time() - t0, 1)))
        print(f"[LSTM] epoch {ep:2d} | train MSE {np.mean(ls):.4f} | validation MAE {v:.4f} plugs | {time.time()-t0:.0f}s", flush=True)
        if v < best: best, best_state = v, {k: x.detach().clone() for k, x in model.state_dict().items()}
    model.load_state_dict(best_state); be = int(np.argmin([h["val_mae_plugs"] for h in hist])) + 1
    torch.save({"model_state_dict": model.state_dict(), "n_features": X.shape[-1], "features": FEATURES, "best_epoch": be}, os.path.join(out_dir, "station_attention_lstm.pt"))
    pd.DataFrame(hist).to_csv(os.path.join(out_dir, "lstm_training_history.csv"), index=False); print(f"[LSTM] best epoch {be} (validation MAE {best:.4f})", flush=True)

    def day_ahead(days):
        """at midnight of each day: forecast 24 h for every station, feeding forecasts back in (no data from that day)."""
        P = np.full(Y.shape, np.nan); model.eval(); n = Y.shape[0]
        with torch.no_grad():
            for d in days:
                o = int(np.where(hours_global == d)[0][0]); win = Xt[:, o - SEQ:o, :].clone()
                for k in range(24):
                    p = model(win.to(dev)).cpu().numpy(); P[:, o + k] = np.clip(p * 3.0, 0, 3)
                    nxt = Xt[:, o + k, :].clone(); nxt[:, 0] = torch.tensor(np.clip(p, 0, 1), dtype=torch.float32); nxt[:, 10] = win[:, -1, 10]; nxt[:, 15] = 0.0
                    win = torch.cat([win[:, 1:, :], nxt[:, None, :]], 1)
        return P
    return predict, day_ahead


# ---------------------------------------------------------------- main
hours_global = None


def main():
    global hours_global
    ap = argparse.ArgumentParser(); ap.add_argument("--data-dir", default="."); ap.add_argument("--out-dir", default="results_station_lstm"); ap.add_argument("--skip-lstm", action="store_true")
    a = ap.parse_args(); os.makedirs(a.out_dir, exist_ok=True)
    st, keep, dropped, hours, Y, insvc, temp = load(a.data_dir); hours_global = hours; sp = splits(); kw = st.rated_power_kw_per_plug.values
    print(f"stations used {len(keep)} | dropped {len(dropped)} (never in service or no charging in the first two months)")
    for k, v in sp.items(): print(f"  {k:6s} {v[0].date()} to {v[-1].date()} ({len(v)} days)")
    X, prof, how = build_features(st, hours, Y, insvc, temp, sp["train"])
    idx = {k: target_index(v, hours, True, Y) for k, v in sp.items()}
    R, preds = [], {k: {} for k in ("val", "test", "month3")}
    # comparison methods (next hour)
    for k in preds:
        s, t = idx[k]; Yf = X[:, :, 0] * 3
        preds[k]["Persistence (last hour)"] = Yf[s, t - 1]; preds[k]["Same hour last week"] = Yf[s, t - 168]; preds[k]["Station weekly profile"] = prof[s, how[t]]
    lag = lambda s, t: np.stack([X[s, t - L, 0] for L in range(1, SEQ + 1)], 1)
    feats = lambda s, t: np.hstack([lag(s, t), X[s, t, 1:9], X[s, t - 1, 9:15]])     # history + calendar/weather of the target hour + station info known at t-1
    s, t = idx["train"]; Xr = feats(s, t); ridge_best = None
    for al in (0.1, 1, 10, 100):
        r = Ridge(alpha=al).fit(Xr, Y[s, t]); sv, tv = idx["val"]; e = mean_absolute_error(Y[sv, tv], np.clip(r.predict(feats(sv, tv)), 0, 3)); ridge_best = (al, e, r) if ridge_best is None or e < ridge_best[1] else ridge_best
    for k in preds: s, t = idx[k]; preds[k]["Ridge regression"] = np.clip(ridge_best[2].predict(feats(s, t)), 0, 3)
    day_ahead_pred = None
    if not a.skip_lstm:
        predict, day_ahead = train_lstm(X, Y, idx, a.out_dir)
        for k in preds: s, t = idx[k]; preds[k]["Attention LSTM (app model)"] = predict(s, t)
        day_ahead_pred = day_ahead(sp["month3"])
    for k in preds:
        s, t = idx[k]
        for name, p in preds[k].items(): R.append(dict(set=k, horizon="next hour", model=name, **scores(Y[s, t], p, kw[s])))
    if day_ahead_pred is not None:
        s, t = idx["month3"]; R.append(dict(set="month3", horizon="day ahead (24 h, from the day before)", model="Attention LSTM (app model)", **scores(Y[s, t], day_ahead_pred[s, t], kw[s])))
    R = pd.DataFrame(R); R.to_csv(os.path.join(a.out_dir, "metrics.csv"), index=False); print("\n" + R.round(4).to_string(index=False))
    # 3rd month: forecast vs actual per station and hour
    s, t = idx["month3"]
    F = pd.DataFrame(dict(station_id=np.array(keep)[s], timestamp=hours[t], actual_plugs=Y[s, t], actual_kwh=Y[s, t] * kw[s]))
    for name, p in preds["month3"].items(): F["pred_kwh_" + name.split(" (")[0].lower().replace(" ", "_")] = p * kw[s]
    if day_ahead_pred is not None: F["pred_kwh_lstm_day_ahead"] = day_ahead_pred[s, t] * kw[s]
    F.sort_values(["station_id", "timestamp"]).to_csv(os.path.join(a.out_dir, "month3_forecast_vs_actual.csv"), index=False)
    col = "pred_kwh_attention_lstm" if not a.skip_lstm else "pred_kwh_ridge_regression"
    net = F.groupby("timestamp")[["actual_kwh", col] + (["pred_kwh_lstm_day_ahead"] if day_ahead_pred is not None else [])].sum()
    fig, ax = plt.subplots(figsize=(12, 4)); ax.plot(net.index, net.actual_kwh, color="k", lw=1, label="actual")
    ax.plot(net.index, net[col], color="#0D9488", lw=1, label="next-hour forecast")
    if day_ahead_pred is not None: ax.plot(net.index, net.pred_kwh_lstm_day_ahead, color="#D97706", lw=1, label="day-ahead forecast")
    ax.set_ylabel("kWh per hour, all stations"); ax.set_title("3rd month: forecast vs actual, network total"); ax.legend(frameon=False); ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.tight_layout(); fig.savefig(os.path.join(a.out_dir, "month3_network.png"), dpi=150); plt.close(fig)
    top = F.groupby("station_id").actual_kwh.sum().sort_values(ascending=False).index[:6]
    fig, ax = plt.subplots(6, 1, figsize=(12, 13), sharex=True)
    for axx, sid in zip(ax, top):
        d = F[F.station_id == sid]; axx.plot(d.timestamp, d.actual_kwh, color="k", lw=.8, label="actual"); axx.plot(d.timestamp, d[col], color="#0D9488", lw=.8, label="next-hour forecast")
        if day_ahead_pred is not None: axx.plot(d.timestamp, d.pred_kwh_lstm_day_ahead, color="#D97706", lw=.8, label="day-ahead forecast")
        axx.set_title(sid, loc="left", fontsize=10); axx.set_ylabel("kWh")
    ax[0].legend(frameon=False, ncol=3); ax[-1].xaxis.set_major_formatter(mdates.DateFormatter("%d %b")); fig.tight_layout(); fig.savefig(os.path.join(a.out_dir, "month3_busiest_stations.png"), dpi=150); plt.close(fig)
    json.dump(dict(stations_used=keep, stations_dropped=dropped, splits={k: [str(v[0].date()), str(v[-1].date()), len(v)] for k, v in sp.items()}, features=FEATURES, app_settings=APP, ridge_alpha=ridge_best[0]), open(os.path.join(a.out_dir, "run_info.json"), "w"), indent=1)
    print(f"\nresults in {os.path.abspath(a.out_dir)}")


if __name__ == "__main__":
    main()
