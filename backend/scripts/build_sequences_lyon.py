"""
Simplified, Lyon-focused dataset: filters the demand data down to just
Auvergne-Rhône-Alpes (Lyon's region), and adds two new REAL features:

  - temp_norm: real hourly Lyon temperature (Open-Meteo archive API,
    2026-06-01 to 2026-07-31, matching the demand data's exact date
    range), normalized 0-1
  - is_peak_hour: real French TOU schedule — heures pleines (peak)
    06:00-22:00, heures creuses (off-peak) 22:00-06:00. Standard
    nationwide schedule per Enedis/EDF (Tempo option; most HP/HC
    contracts use the same window).

Dropping the region/demographic features entirely since this dataset
is now single-region by construction — replaced with the domain
one-hot (still real, from Advenir) plus the two new real signals.
"""
import numpy as np
import pandas as pd
import holidays

SEQ_LEN = 24 * 7
TEST_DAYS = 14
fr_holidays = holidays.France(years=[2026])


def build_features(ts, weather):
    ts = ts.copy()
    ts['horodatage'] = pd.to_datetime(ts['horodatage'])
    ts['hour'] = ts['horodatage'].dt.hour
    ts['dow'] = ts['horodatage'].dt.dayofweek
    ts['is_weekend'] = (ts['dow'] >= 5).astype(np.float32)
    ts['is_holiday'] = ts['horodatage'].dt.date.isin(fr_holidays).astype(np.float32)
    ts['hour_sin'] = np.sin(2 * np.pi * ts['hour'] / 24)
    ts['hour_cos'] = np.cos(2 * np.pi * ts['hour'] / 24)
    ts['dow_sin'] = np.sin(2 * np.pi * ts['dow'] / 7)
    ts['dow_cos'] = np.cos(2 * np.pi * ts['dow'] / 7)

    ts['group_id'] = ts['domain']  # single region now, group by domain only
    group_max = ts.groupby('group_id')['active_sessions'].transform('max').clip(lower=1)
    ts['demand_norm'] = ts['active_sessions'] / group_max

    domain_dummies = pd.get_dummies(ts['domain'], prefix='domain').astype(float)
    ts = pd.concat([ts, domain_dummies], axis=1)

    # real TOU schedule: heures creuses 22:00-06:00, heures pleines 06:00-22:00
    ts['is_peak_hour'] = (~ts['hour'].between(22, 23) & ~ts['hour'].between(0, 5)).astype(np.float32)
    # (hour >= 6 and hour < 22) -> peak; else off-peak — equivalent, written explicitly:
    ts['is_peak_hour'] = ((ts['hour'] >= 6) & (ts['hour'] < 22)).astype(np.float32)

    # real Lyon temperature, merged on exact hourly match
    ts = ts.merge(weather, on='horodatage', how='left')
    ts['temp_norm'] = (ts['temperature_2m'] - weather['temperature_2m'].min()) / \
                       (weather['temperature_2m'].max() - weather['temperature_2m'].min())

    return ts


def make_sequences(df, feature_cols, target_col='demand_norm', stride=3):
    X_list, y_list, t_list = [], [], []
    for gid, g in df.groupby('group_id'):
        g = g.sort_values('horodatage').reset_index(drop=True)
        vals = g[feature_cols].values.astype(np.float32)
        targets = g[target_col].values.astype(np.float32)
        times = g['horodatage'].values
        for i in range(SEQ_LEN, len(g), stride):
            X_list.append(vals[i - SEQ_LEN:i])
            y_list.append(targets[i])
            t_list.append(times[i])
    X = np.stack(X_list)
    y = np.array(y_list)
    t = pd.to_datetime(t_list)
    return X, y, t


def main():
    ts = pd.read_csv('/home/claude/fyp595_ai/real_demand_timeseries.csv')
    ts = ts[ts['region'] == 'Auvergne-Rhône-Alpes'].copy()
    print(f"Filtered to Auvergne-Rhône-Alpes (Lyon's region): {len(ts)} rows, "
          f"domains: {ts['domain'].unique()}")

    weather = pd.read_csv('/home/claude/fyp595_ai/lyon_weather.csv')
    weather['horodatage'] = pd.to_datetime(weather['horodatage'])

    merged = build_features(ts, weather)
    print("Rows with missing weather (should be 0):", merged['temperature_2m'].isna().sum())

    feature_cols = ['demand_norm', 'hour_sin', 'hour_cos', 'dow_sin', 'dow_cos',
                     'is_weekend', 'is_holiday', 'is_peak_hour', 'temp_norm'] + \
                    [c for c in merged.columns if c.startswith('domain_')]
    print("Feature columns:", feature_cols, f"({len(feature_cols)} total)")

    X, y, t = make_sequences(merged, feature_cols, stride=3)
    print("X shape:", X.shape, "y shape:", y.shape)

    cutoff = t.max() - pd.Timedelta(days=TEST_DAYS)
    train_mask = t < cutoff
    test_mask = ~train_mask

    np.savez_compressed('/home/claude/fyp595_ai/lstm_dataset_lyon.npz',
                         X_train=X[train_mask], y_train=y[train_mask],
                         X_test=X[test_mask], y_test=y[test_mask],
                         feature_cols=np.array(feature_cols))
    print(f"Train: {train_mask.sum()} | Test: {test_mask.sum()}")


if __name__ == "__main__":
    main()
