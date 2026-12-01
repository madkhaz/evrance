"""
One model per station: the app's AttentionLSTM (same architecture and settings as train_station_lstm.py)
is trained separately for every station, on that station's own hours only. Then every station gets
a page of plots of its hourly demand in the 3rd month: actual vs next-hour forecast vs day-ahead forecast.

Uses the data functions of train_station_lstm.py (keep both files in the same folder).
Run:  python train_per_station.py --data-dir .
      python train_per_station.py --data-dir . --stations S004 S071      (only some stations)
      python train_per_station.py --data-dir . --dry-run                  (no PyTorch: tests the pipeline with persistence)
"""
import argparse, os, sys, time, json
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.backends.backend_pdf import PdfPages
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import train_station_lstm as B

MIN_TRAIN_HOURS = 200        # a station needs at least this many valid training hours to get its own model


FT = dict(lr=3e-4, batch=32, max_epochs=40, patience=8)            # fine-tuning settings per station
SCRATCH = dict(lr=1e-3, batch=32, max_epochs=100, patience=15)      # if --scratch: own model from zero, but with enough updates


def train_one(Xk, Yk, t_tr, t_va, init_state=None, cfg=FT, seed=42):
    """train (or fine-tune from the shared model) the app's AttentionLSTM on one station; returns predict, day_ahead, history."""
    import torch
    torch.manual_seed(seed); np.random.seed(seed)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = B.make_model(Xk.shape[-1]).to(dev)
    if init_state is not None: model.load_state_dict(init_state)
    opt = torch.optim.Adam(model.parameters(), lr=cfg["lr"]); lossf = torch.nn.MSELoss()
    Xs = torch.tensor(Xk); off = torch.arange(-B.SEQ, 0)
    win = lambda t: Xs[torch.tensor(t)[:, None] + off[None, :]].to(dev)
    y_tr = torch.tensor(Yk[t_tr] / 3.0, dtype=torch.float32)

    def predict(t):
        model.eval()
        with torch.no_grad(): return np.clip(np.concatenate([model(win(t[i:i + 1024])).cpu().numpy() for i in range(0, len(t), 1024)]) * 3.0, 0, 3)

    val = lambda: float(np.mean(np.abs(predict(t_va) - Yk[t_va]))) if len(t_va) else np.nan
    v0 = val(); hist = [dict(epoch=0, train_mse=np.nan, val_mae_plugs=v0)]          # epoch 0 = starting point
    best = v0 if np.isfinite(v0) else np.inf; best_state = {k: x.detach().clone() for k, x in model.state_dict().items()}; bad = 0
    for ep in range(1, cfg["max_epochs"] + 1):
        model.train(); perm = np.random.permutation(len(t_tr)); ls = []
        for i in range(0, len(perm), cfg["batch"]):
            b = perm[i:i + cfg["batch"]]; opt.zero_grad(); loss = lossf(model(win(t_tr[b])), y_tr[b].to(dev)); loss.backward(); opt.step(); ls.append(loss.item())
        v = val(); hist.append(dict(epoch=ep, train_mse=float(np.mean(ls)), val_mae_plugs=v))
        if np.isfinite(v) and v < best - 1e-4: best, bad = v, 0; best_state = {k: x.detach().clone() for k, x in model.state_dict().items()}
        elif not np.isfinite(v): best_state = {k: x.detach().clone() for k, x in model.state_dict().items()}
        else:
            bad += 1
            if bad >= cfg["patience"]: break
    model.load_state_dict(best_state)

    def day_ahead(origins):
        """at midnight: forecast 24 hours, feeding forecasts back in (only data up to the day before)."""
        P = {}; model.eval()
        with torch.no_grad():
            for o in origins:
                w = Xs[o - B.SEQ:o].clone()
                for k in range(24):
                    p = float(model(w[None].to(dev)).cpu().numpy()[0]); P[o + k] = float(np.clip(p * 3.0, 0, 3))
                    nxt = Xs[o + k].clone(); nxt[0] = float(np.clip(p, 0, 1)); nxt[10] = w[-1, 10]; nxt[15] = 0.0
                    w = torch.cat([w[1:], nxt[None]], 0)
        return P
    return predict, day_ahead, hist


def dry_one(Xk, Yk, t_tr, t_va):
    """no PyTorch: persistence stands in for the model, only to test the pipeline and the plots."""
    predict = lambda t: np.clip(Xk[t - 1, 0] * 3.0, 0, 3)
    def day_ahead(origins): return {o + k: float(Xk[o - 24 + k, 0] * 3.0) for o in origins for k in range(24)}
    return predict, day_ahead, [dict(epoch=e, train_mse=np.nan, val_mae_plugs=np.nan) for e in range(0, 16)]


def best_week(hrs, actual):
    """7-day window (starting any day) of the 3rd month with the most demand among windows with at least 70 % valid hours."""
    a = pd.Series(actual, index=hrs); best = None
    for d in pd.date_range(hrs[0].normalize(), hrs[-1].normalize() - pd.Timedelta(days=6), freq="D"):
        w = a[d:d + pd.Timedelta(days=7) - pd.Timedelta(hours=1)]; n, tot = int(w.notna().sum()), float(np.nansum(w.values))
        key = (n >= 0.7 * 168, tot)
        if best is None or key > best[0]: best = (key, d)
    return best[1], best[1] + pd.Timedelta(days=7)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--data-dir", default="."); ap.add_argument("--out-dir", default="results_per_station")
    ap.add_argument("--stations", nargs="*"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--base", help="shared model file (default results_station_lstm/station_attention_lstm.pt)"); ap.add_argument("--scratch", action="store_true", help="train each station from zero instead of fine-tuning"); a = ap.parse_args()
    os.makedirs(os.path.join(a.out_dir, "station_plots"), exist_ok=True)
    st, keep, dropped, hours, Y, insvc, temp = B.load(a.data_dir); sp = B.splits(); kw = st.rated_power_kw_per_plug.values
    X, prof, how = B.build_features(st, hours, Y, insvc, temp, sp["train"])
    sel = [k for k, s in enumerate(keep) if not a.stations or s in a.stations]
    base_state = None
    if not a.dry_run and not a.scratch:
        import torch
        bp = a.base or os.path.join("results_station_lstm", "station_attention_lstm.pt")
        if not os.path.exists(bp):
            print(f"shared model not found at {bp}: training it first (all stations, app settings)", flush=True)
            B.hours_global = hours; idx = {k: B.target_index(v, hours, True, Y) for k, v in sp.items()}
            os.makedirs(os.path.dirname(bp) or ".", exist_ok=True); B.train_lstm(X, Y, idx, os.path.dirname(bp) or ".")
        base_state = torch.load(bp, map_location="cpu")["model_state_dict"]; print(f"starting every station from the shared model: {bp}", flush=True)
    hidx = lambda days: np.where(np.isin(hours.normalize(), days))[0]
    m3h = hidx(sp["month3"]); m3_orig = [int(np.where(hours == d)[0][0]) for d in sp["month3"]]
    rows, F, t0 = [], [], time.time()
    pdf = PdfPages(os.path.join(a.out_dir, "per_station_hourly_demand.pdf"))
    for n, k in enumerate(sel, 1):
        sid = keep[k]; Yk, Xk = Y[k], X[k]
        pick = lambda days: (lambda t: t[(t >= B.SEQ) & np.isfinite(Yk[t])])(hidx(days))
        t_tr, t_va, t_te, t_m3 = pick(sp["train"]), pick(sp["val"]), pick(sp["test"]), pick(sp["month3"])
        if len(t_tr) < MIN_TRAIN_HOURS or len(t_m3) == 0:
            print(f"[{n}/{len(sel)}] {sid}: skipped ({len(t_tr)} valid training hours)", flush=True); rows.append(dict(station_id=sid, trained=False, train_hours=len(t_tr))); continue
        ts = time.time(); predict, day_ahead, hist = dry_one(Xk, Yk, t_tr, t_va) if a.dry_run else train_one(Xk, Yk, t_tr, t_va, init_state=base_state, cfg=SCRATCH if a.scratch else FT)
        nh = predict(t_m3); da = day_ahead(m3_orig); dah = np.array([da.get(t, np.nan) for t in t_m3]); pers = np.clip(Xk[t_m3 - 1, 0] * 3, 0, 3)
        r = dict(station_id=sid, trained=True, train_hours=len(t_tr), month3_hours=len(t_m3), area=st.area.iloc[k], rated_kw=kw[k])
        for name, p in (("lstm_next_hour", nh), ("lstm_day_ahead", dah), ("persistence", pers)):
            sc = B.scores(Yk[t_m3], p, np.full(len(t_m3), kw[k])) if np.std(Yk[t_m3]) > 0 else dict(MAE_plugs=float(np.mean(np.abs(Yk[t_m3] - p))), R2=np.nan, MAE_kWh=float(np.mean(np.abs(Yk[t_m3] - p))) * kw[k])
            r[f"{name}_MAE_kWh"] = sc["MAE_kWh"]; r[f"{name}_R2"] = sc["R2"]
        if len(t_te): r["lstm_test_MAE_kWh"] = float(np.mean(np.abs(predict(t_te) - Yk[t_te]))) * kw[k]
        vv = [h["val_mae_plugs"] for h in hist]; r["best_epoch"] = int(hist[int(np.nanargmin(vv))]["epoch"]) if np.isfinite(vv).any() else int(hist[-1]["epoch"])
        r["forecast_flat"] = bool(np.std(nh) < 0.02)
        if r["forecast_flat"]: print(f"   WARNING {sid}: next-hour forecast is almost constant", flush=True)
        rows.append(r); F.append(pd.DataFrame(dict(station_id=sid, timestamp=hours[t_m3], actual_plugs=Yk[t_m3], next_hour_plugs=nh, day_ahead_plugs=dah, actual_kwh=Yk[t_m3] * kw[k], next_hour_kwh=nh * kw[k], day_ahead_kwh=dah * kw[k])))
        # ---- plot page
        full = pd.Series(np.nan, index=hours[m3h]); act = full.copy(); act[hours[t_m3]] = Yk[t_m3] * kw[k]
        pnh = full.copy(); pnh[hours[t_m3]] = nh * kw[k]; pda = full.copy(); pda[hours[t_m3]] = dah * kw[k]
        fig = plt.figure(figsize=(11.7, 8.3)); gs = fig.add_gridspec(3, 3, height_ratios=[1.2, 1.2, .9])
        fig.suptitle(f"{sid} ({st.belib_id.iloc[k]}) · {st.area.iloc[k]} · 3 plugs × {kw[k]:g} kW   |   3rd month, next hour: MAE {r['lstm_next_hour_MAE_kWh']:.2f} kWh, R² {r['lstm_next_hour_R2']:.2f}   ·   day ahead: MAE {r['lstm_day_ahead_MAE_kWh']:.2f} kWh, R² {r['lstm_day_ahead_R2']:.2f}", fontsize=9.5, fontweight="bold", x=.01, ha="left")
        ax = fig.add_subplot(gs[0, :]); ax.plot(act.index, act, color="k", lw=.8, label="actual"); ax.plot(pnh.index, pnh, color="#0D9488", lw=.8, label="next-hour forecast"); ax.plot(pda.index, pda, color="#D97706", lw=.8, alpha=.85, label="day-ahead forecast")
        ax.set_ylabel("kWh per hour"); ax.set_title("3rd month (3 Sep to 2 Oct 2020), every hour (gaps = invalid hours)", loc="left", fontsize=9.5); ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper left"); ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
        w0, w1 = best_week(hours[m3h], act.values); z = slice(w0, w1 - pd.Timedelta(hours=1))
        ax = fig.add_subplot(gs[1, :]); ax.plot(act[z].index, act[z], color="k", lw=1.2, marker=".", ms=3, label="actual"); ax.plot(pnh[z].index, pnh[z], color="#0D9488", lw=1.2, label="next-hour forecast"); ax.plot(pda[z].index, pda[z], color="#D97706", lw=1.2, label="day-ahead forecast")
        ax.xaxis.set_major_locator(mdates.HourLocator(byhour=[0, 6, 12, 18])); ax.xaxis.set_major_formatter(mdates.DateFormatter("%a %Hh")); ax.tick_params(axis="x", labelsize=7, rotation=90)
        ax.set_ylabel("kWh per hour"); ax.set_title(f"Busiest week, hour by hour: {w0:%a %d %b} to {(w1 - pd.Timedelta(days=1)):%a %d %b}", loc="left", fontsize=9.5); ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper left")
        hh = pd.DataFrame(hist); ax = fig.add_subplot(gs[2, 0]); ax.plot(hh.epoch, hh.train_mse, marker="o", ms=3, color="#1F3A5F"); ax.set_title("Training error (MSE)", fontsize=9); ax.set_xlabel("epoch")
        ax = fig.add_subplot(gs[2, 1]); ax.plot(hh.epoch, hh.val_mae_plugs, marker="o", ms=3, color="#0D9488"); ax.axvline(r["best_epoch"], color="#DC4C4C", ls="--", lw=1); ax.set_title(f"Validation error (MAE, plugs); kept epoch {r['best_epoch']}" + (" = shared model" if r["best_epoch"] == 0 and not a.scratch else ""), fontsize=9); ax.set_xlabel("epoch")
        ax = fig.add_subplot(gs[2, 2]); prof_h = act.groupby(act.index.hour).mean(); ax.bar(prof_h.index, prof_h.values, color="#9CA3AF", label="actual"); ax.plot(pnh.groupby(pnh.index.hour).mean(), color="#0D9488", lw=1.5, label="next hour"); ax.set_title("Mean by hour of day, 3rd month", fontsize=9); ax.set_xlabel("hour"); ax.legend(frameon=False, fontsize=7)
        for axx in fig.axes: axx.grid(alpha=.25); [axx.spines[s].set_visible(False) for s in ("top", "right")]
        fig.tight_layout(rect=(0, 0, 1, .95)); pdf.savefig(fig); fig.savefig(os.path.join(a.out_dir, "station_plots", f"{sid}.png"), dpi=110); plt.close(fig)
        print(f"[{n}/{len(sel)}] {sid}: {len(t_tr)} training hours | next hour MAE {r['lstm_next_hour_MAE_kWh']:.2f} kWh R² {r['lstm_next_hour_R2']:.2f} | day ahead R² {r['lstm_day_ahead_R2']:.2f} | {time.time()-ts:.0f}s", flush=True)
    pdf.close()
    R = pd.DataFrame(rows); R.to_csv(os.path.join(a.out_dir, "per_station_metrics.csv"), index=False)
    if F:
        F = pd.concat(F); F.to_csv(os.path.join(a.out_dir, "month3_forecast_vs_actual_per_station.csv"), index=False)
        from sklearn.metrics import r2_score
        pooled = {c: dict(MAE_kWh=float(np.mean(np.abs(F.actual_kwh - F[c + "_kwh"]))), R2_plugs=float(r2_score(F.actual_plugs, F[c + "_plugs"]))) for c in ("next_hour", "day_ahead")}   # R² in plugs, comparable with the shared model
        json.dump(dict(pooled_month3=pooled, stations_trained=int(R.trained.sum()), stations_skipped=R[~R.trained].station_id.tolist(), dry_run=a.dry_run), open(os.path.join(a.out_dir, "summary.json"), "w"), indent=1)
        print(f"\nall stations together, 3rd month: next hour MAE {pooled['next_hour']['MAE_kWh']:.2f} kWh, R² {pooled['next_hour']['R2_plugs']:.3f} | day ahead MAE {pooled['day_ahead']['MAE_kWh']:.2f} kWh, R² {pooled['day_ahead']['R2_plugs']:.3f}  (shared model: next hour 3.28 kWh, R² 0.521)")
    print(f"done in {time.time()-t0:.0f}s | plots: {os.path.abspath(os.path.join(a.out_dir, 'station_plots'))}")


if __name__ == "__main__":
    main()
