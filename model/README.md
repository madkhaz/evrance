# Model: per-station attention LSTM

Forecasts the number of plugs charging at each station in the next hour (divided by 3), from the previous
168 hours.

![Attention LSTM](../docs/figures/attention_lstm.png)

## Files

| File | Purpose |
|---|---|
| `train_station_lstm.py` | Baselines, ridge regression and the **shared** attention LSTM trained on all 71 stations |
| `train_per_station.py` | One copy of the shared model **fine-tuned per station**, with a page of plots per station |
| `export_app_forecast.py` | Turns the per-station forecasts into the typical-week table the backend reads |
| `requirements.txt` | numpy, pandas, scikit-learn, matplotlib, torch |

## Run

From the repository root:

```bash
pip install -r model/requirements.txt
python model/train_station_lstm.py --data-dir data/processed --out-dir results_station_lstm
python model/train_per_station.py  --data-dir data/processed --out-dir results_per_station \
       --base results_station_lstm/station_attention_lstm.pt
python model/export_app_forecast.py \
       --forecast results_per_station/month3_forecast_vs_actual_per_station.csv \
       --data-dir data/processed \
       --out backend/data/station_demand_forecast.csv \
       --stations-out backend/data/paris_model_stations.csv
```

Useful options:

- `train_station_lstm.py --skip-lstm`: only the baselines and ridge regression (no PyTorch needed).
- `train_per_station.py --stations S016 S061`: only some stations.
- `train_per_station.py --dry-run`: tests the whole pipeline with persistence instead of the network (no PyTorch).
- `train_per_station.py --scratch`: train each station from zero instead of fine-tuning (collapses to flat forecasts; kept to show why fine-tuning is used).

On a laptop CPU the shared model takes a few minutes per epoch, and each station 10 to 30 seconds.

## Architecture (same as the application's model)

- 2 LSTM layers, 32 units, dropout 0.2 (Eq. 3.6)
- Attention over the 168 hidden states, context concatenated with the last hidden state (Eq. 3.7)
- Head: Linear(64, 32), ReLU, Dropout, Linear(32, 1) (Eq. 3.8)

## Inputs (16 features per hour)

| # | Feature | Source |
|---|---|---|
| 1 | `demand_norm`: plugs charging ÷ 3 | Belib' occupancy |
| 2–5 | `hour_sin`, `hour_cos`, `dow_sin`, `dow_cos` | calendar |
| 6 | `is_weekend` | calendar |
| 7 | `is_holiday`: French public holidays in the period (14 July, 15 August) | calendar |
| 8 | `is_peak_hour` (06:00–22:00) | tariff period |
| 9 | `temp_norm` | Paris-Le Bourget weather |
| 10 | `rated_power_norm` | IRVE registry |
| 11 | `in_service_norm`: plugs in service ÷ 3 | Belib' occupancy |
| 12–15 | `area_north`, `area_south`, `area_east`, `area_west` | Belib' metadata |
| 16 | `filled_in`: hour replaced by the station's weekly profile because it was invalid | cleaning |

Invalid hours are never used as targets.

## Split

| Set | Dates (2020) | Days |
|---|---|---|
| Training | 3 July – 14 August | 43 |
| Validation | 15 – 23 August | 9 |
| Test | 24 August – 2 September | 10 |
| Unseen third month | 3 September – 2 October | 30 |

## Training settings

| Setting | Shared model | Per-station fine-tuning |
|---|---|---|
| Data | 43 training days of 71 stations (about 60,000 windows) | one station (750 to 1,000 windows) |
| Start | random, seed 42 | weights of the shared model |
| Optimiser | Adam, learning rate 0.001 | Adam, 0.0003 |
| Batch | 128 | 32 |
| Epochs | 15, best on validation kept | up to 40, early stop after 8; epoch 0 = shared model |
| Loss | MSE on valid targets | same |

## Outputs

`results_station_lstm/`: `metrics.csv` (every method on validation, test and the third month),
`station_attention_lstm.pt`, `lstm_training_history.csv`, plots, `run_info.json`.

`results_per_station/`: `per_station_metrics.csv`, `month3_forecast_vs_actual_per_station.csv`, `summary.json`,
`per_station_hourly_demand.pdf` and `station_plots/S###.png` (one page per station).

The files reported in the thesis are in [`../results/`](../results/).

## Checks done before release

- `train_station_lstm.py --skip-lstm` on `data/processed` gives exactly the baseline and ridge figures of
  `results/shared_model_metrics.csv` (persistence R² 0.4359, ridge R² 0.5380 on the third month).
- `train_per_station.py --dry-run` gives S016 persistence R² 0.28 and MAE 5.17 kWh, as in `results/per_station_metrics.csv`.
- `export_app_forecast.py` on `results/month3_forecast_vs_actual_per_station.csv` reproduces
  `backend/data/station_demand_forecast.csv` and `backend/data/paris_model_stations.csv` byte for byte.
- The LSTM figures come from the training run on the author's laptop (PyTorch, CPU).
