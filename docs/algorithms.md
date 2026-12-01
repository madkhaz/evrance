# Equations and where they are in the code

This page lists the equations of Chapter 3 of the thesis, with the file that implements each one and its source.
Numbers in brackets are the thesis references.

## Data (Section 3.3)

| Eq. | What | Formula | Code | Source |
|---|---|---|---|---|
| 3.1 | Hourly plugs charging | n_s(h) = mean of the four 15-minute readings of hour h | `data_pipeline/build_station_demand.py` (step 2) | Belib' dataset [14] |
| 3.2 | Energy and its upper bound | E_s(h) = n_s(h) · P_s · 1 h; E_s^up(h) = (n_s(h) + n_s^pl(h)) · P_s · 1 h | `build_station_demand.py` (step 4) | [6], [7]; supervisor's method |
| 3.3 | Demand weight | w_s(h) = n_s(h) / (3 − n_s^out(h)), between 0 and 1 | `build_station_demand.py`, `model/export_app_forecast.py` | [14] |
| 3.4 | Demand index and level | δ = rank of the typical-week weight among all station-hours; low < 0.03 ≤ mid < 0.12 ≤ high (tertiles) | `model/export_app_forecast.py`, `backend/app/inference/station_demand.py` | [16] |

Cleaning rules (Section 3.3.2), in `build_station_demand.py`:

| Rule | Threshold | Result on the data |
|---|---|---|
| Gap filling | a missing reading is copied from the last one for at most 1 hour | 960,596 of 960,960 readings present |
| Frozen feed | every plug of the network unchanged for 2 hours or more | hours marked invalid |
| Charging not reported | network shows at most 1 plug charging for 3 hours or more | 301 invalid hours in total (11.4 %) with the rule above |
| Stuck station | same non-zero charging count for 24 h or more, or every working plug charging for 12 h or more | 3,634 station-hours at 33 stations |

## Forecasting model (Section 3.4)

| Eq. | What | Code | Source |
|---|---|---|---|
| 3.5 | Persistence and weekly-profile baselines | `model/train_station_lstm.py` | [17] |
| 3.6 | Two stacked LSTM layers, 32 units, dropout 0.2 | `AttentionLSTM` in `model/train_station_lstm.py` (`make_model`) | [18], [19], [20] |
| 3.7 | Attention over the 168 hidden states: e_t = wᵀh_t + b, α = softmax(e), c = Σ α_t h_t | same class | [21], [11] |
| 3.8 | Head: ŷ = W₂ ReLU(W₁ [c ; h₁₆₈] + b₁) + b₂ | same class | [22], [23] |
| 3.9 | MAE, RMSE, R² | `metrics()` in `model/train_station_lstm.py` | [24], [17] |

The 16 input features, the split (train 43 days, validation 9, test 10, unseen third month) and the training
settings are in [`model/README.md`](../model/README.md).

## Charging time (Section 3.5) — `backend/app/services/charging_time.py`

| Eq. | Formula | Source |
|---|---|---|
| 3.10 | E = C_batt · (SOC_target − SOC_now) / 100 | [6] |
| 3.11 | P(s) = P_rated up to 80 %; then P_rated · [1 − 0.75 (s − 80)/20] | [6], [7] |
| 3.12 | t = 60 · E₁ / P_rated + 60 · E₂ / ((P(s_a) + P(s_b))/2) minutes | [6] |

The vehicle's own maximum charging power is not in the vehicle table, so the estimate assumes the car accepts the
connector's full power (a best case).

## Pricing (Section 3.6)

| Eq. | Formula | Code | Source |
|---|---|---|---|
| 3.13 | p_eff = p_base at peak (06:00–22:00); p_base × 0.1507/0.1966 off-peak | `backend/app/services/tou_pricing.py` | EDF Zen Fixe grid of 1 Aug 2026 [25] |
| 3.14 | p_base = p_min + (p_max − p_min) · d̂ | `backend/app/services/dynamic_pricing.py`, `pricing_resolver.py` | [26], [27], [4] |

Price bands by connector power (Table 3.11): up to 22 kW 0.30–0.50, 22–50 kW 0.35–0.55, 50–150 kW 0.50–0.65,
above 150 kW 0.65–0.85 EUR per kWh. Order of resolution: free station → 0; price published by the operator → used
as is; otherwise the band price above. d̂ is the station's demand index at the booking hour, or 0.5 without a forecast.

## Recommendation, priority and queueing (Section 3.7)

| Eq. | Formula | Code | Source |
|---|---|---|---|
| 3.15 | Haversine distance, R = 6,371 km | `backend/app/services/geo.py` (same formula in `app/lib/services/app_state.dart`) | [28] |
| 3.16 | w = max(0, t_free − t_now) minutes; candidate if w ≤ 60 | `backend/app/services/availability.py`, `MAX_WAIT_MINUTES` in `priority.py` | [6], [7], [9] |
| 3.17 | D̃ = D / max D, P̃ = p / max p, W̃ = w / 60 | `backend/app/api/suggestions.py` | [29] |
| 3.18 | S = w_d D̃ + w_p P̃ + 0.4 W̃ (lower is better) | `suggestions.py` (`WAIT_PENALTY_WEIGHT = 0.4`) | [30] |
| 3.19 | (w_d, w_p) = (0.7, 0.3) with a priority category or battery < 20 %; (0.3, 0.7) at ≥ 70 %; else (0.5, 0.5) | `backend/app/services/priority.py` | [30] |
| 3.20 | A queued booking that has not started is replaced only by a strictly higher rank | `backend/app/api/reservations.py` (status `bumped`) | [31], [13] |

Priority ranks (Table 3.13): 3 emergency or healthcare service vehicle, 2 healthcare worker on duty,
1 senior driver or accessibility need, 0 none. A driver with a category, or with a battery below 20 % for that
booking, may queue for a connector that frees within 60 minutes.

## OCPP (Section 3.8)

| Eq. | Formula | Code | Source |
|---|---|---|---|
| 3.21 | P_limit [W] = 0.5 × 1000 × P_rated [kW] (22 kW → 11,000 W) | `backend/app/ocpp_csms/csms.py` | [32] |

See [`ocpp.md`](ocpp.md).
