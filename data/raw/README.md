# Raw data (not committed)

Download these files into this folder to rebuild `../processed/` with the data pipeline.

| File | Source | Licence |
|---|---|---|
| `train.rds` | Belib' occupancy, 15-minute plug states of 91 stations, 3 July 2020 to 2021. Smarter Mobility Data Challenge, EDF R&D, Zenodo record 8280566: https://doi.org/10.5281/zenodo.8280566 (inside `data.zip`) | ODbL 1.0 |
| `meteo_train.rds` | Paris-Le Bourget weather (UTC, °F), same record | ODbL 1.0 |
| `consolidation_transport_irve_statique.csv` | National consolidated IRVE charge-point registry, data.gouv.fr: https://www.data.gouv.fr/fr/datasets/fichier-consolide-des-bornes-de-recharge-pour-vehicules-electriques/ | Licence Ouverte 2.0 |

The registry changes over time. The committed `stations.csv` used the 2026 version; a later version may give a
different rated power for some stations.

Dataset paper: Y. Amara-Ouali et al., "Forecasting electric vehicle charging station occupancy: Smarter Mobility
Data Challenge," *Journal of Data-centric Machine Learning Research*, 2024.
