# Results reported in the thesis

| File | Content |
|---|---|
| `shared_model_metrics.csv` | Every method on the validation days, the test days and the unseen third month: MAE and RMSE in plugs, R², MAE in kWh, number of station-hours. Includes the shared attention LSTM, next hour and day ahead |
| `per_station_metrics.csv` | For each of the 71 stations: training hours, third-month hours, rated power, next-hour and day-ahead MAE (kWh) and R² of the per-station LSTM, persistence, best epoch (0 = shared model kept), flat-forecast flag |
| `summary.json` | All stations together, per-station LSTM, third month: next hour MAE 3.22 kWh, R² 0.525; day ahead MAE 4.33 kWh, R² 0.159 |
| `month3_forecast_vs_actual_per_station.csv` | Every station and hour of the third month: actual plugs and kWh, next-hour and day-ahead forecasts |
| `figures/station_S016_month3.png` | Example station page: the whole month, the busiest week, training curves, mean by hour of day |

## Third month, next hour (3 September to 2 October 2020, 37,747 station-hours)

| Model | MAE (plugs) | RMSE (plugs) | R² | MAE (kWh) |
|---|---|---|---|---|
| Same hour last week | 0.363 | 0.590 | −0.360 | 5.51 |
| Station weekly profile | 0.341 | 0.511 | −0.017 | 5.24 |
| Persistence (last hour) | 0.189 | 0.380 | 0.436 | 2.92 |
| Ridge regression | 0.218 | 0.344 | 0.538 | 3.34 |
| Attention LSTM, shared | 0.215 | 0.351 | 0.521 | 3.28 |
| Attention LSTM, per station | 0.210 | 0.349 | 0.525 | 3.22 |

R² is computed on plugs; MAE in kWh uses each station's rated power. Persistence has the lowest MAE because the
signal is zero three hours out of four, but the learned models explain more of the variance (R²).

## Station by station

- The per-station LSTM beats persistence (R²) at 62 of the 69 stations whose demand varies in the third month.
- Median station R² 0.40, best 0.74 (S061).
- Fine-tuning improved 41 stations; 30 kept the shared model (epoch 0); 3 forecasts are nearly flat and flagged.

![S016](figures/station_S016_month3.png)
