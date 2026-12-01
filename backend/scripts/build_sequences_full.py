"""
The complete feature set across all 6 regions: real demand +
real INSEE demographics + real per-region weather + real TOU schedule
+ real domain one-hot. This is the union of every real data source
gathered so far, applied at full (6-region) scale rather than the
Lyon-only scope.
"""
import numpy as np
import pandas as pd
import holidays
from region_demographics import REGION_DEMOGRAPHICS

SEQ_LEN = 24 * 7
TEST_DAYS = 14
fr_holidays = holidays.France(years=[2026])

MAX_POP = max(v["population"] for v in REGION_DEMOGRAPHICS.values())
MAX_DENSITY = max(v["density_per_km2"] for v in REGION_DEMOGRAPHICS.values())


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

    ts['group_id'] = ts['region'] + ' | ' + ts['domain']
    group_max = ts.groupby('group_id')['active_sessions'].transform('max').clip(lower=1)
    ts['demand_norm'] = ts['active_sessions'] / group_max

    domain_dummies = pd.get_dummies(ts['domain'], prefix='domain').astype(float)
    ts = pd.concat([ts, domain_dummies], axis=1)

    ts['region_pop_norm'] = ts['region'].map(
        lambda r: REGION_DEMOGRAPHICS.get(r, {}).get('population', 0) / MAX_POP)
    ts['region_density_norm'] = ts['region'].map(
        lambda r: REGION_DEMOGRAPHICS.get(r, {}).get('density_per_km2', 0) / MAX_DENSITY)

    # real TOU schedule: heures pleines 06:00-22:00
    ts['is_peak_hour'] = ((ts['hour'] >= 6) & (ts['hour'] < 22)).astype(np.float32)

    # real per-region weather, merged on (region, exact hour)
    ts = ts.merge(weather, on=['region', 'horodatage'], how='left')
    global_min, global_max = weather['temperature_2m'].min(), weather['temperature_2m'].max()
    ts['temp_norm'] = (ts['temperature_2m'] - global_min) / (global_max - global_min)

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
    weather = pd.read_csv('/home/claude/fyp595_ai/weather_6regions.csv')
    weather['horodatage'] = pd.to_datetime(weather['horodatage'])

    merged = build_features(ts, weather)
    print("Rows with missing weather (should be 0):", merged['temperature_2m'].isna().sum())

    feature_cols = ['demand_norm', 'hour_sin', 'hour_cos', 'dow_sin', 'dow_cos',
                     'is_weekend', 'is_holiday', 'is_peak_hour', 'temp_norm',
                     'region_pop_norm', 'region_density_norm'] + \
                    [c for c in merged.columns if c.startswith('domain_')]
    print("Feature columns:", feature_cols, f"({len(feature_cols)} total)")

    X, y, t = make_sequences(merged, feature_cols, stride=3)
    print("X shape:", X.shape, "y shape:", y.shape)

    cutoff = t.max() - pd.Timedelta(days=TEST_DAYS)
    train_mask = t < cutoff
    test_mask = ~train_mask

    np.savez_compressed('/home/claude/fyp595_ai/lstm_dataset_full.npz',
                         X_train=X[train_mask], y_train=y[train_mask],
                         X_test=X[test_mask], y_test=y[test_mask],
                         feature_cols=np.array(feature_cols))
    print(f"Train: {train_mask.sum()} | Test: {test_mask.sum()}")


if __name__ == "__main__":
    main()
