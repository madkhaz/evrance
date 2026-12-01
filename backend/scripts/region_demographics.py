"""
Real INSEE 2023 population and density figures for the 6 regions
present in the demand dataset. Sourced from INSEE regional population
releases (Insee Flash / Insee Focus, 1 January 2023 reference
population) and INSEE's territory comparator for density.
"""
REGION_DEMOGRAPHICS = {
    "Île-de-France":              {"population": 12_463_067, "density_per_km2": 1030.7},
    "Auvergne-Rhône-Alpes":       {"population": 8_206_000,  "density_per_km2": 117.7},
    "Nouvelle-Aquitaine":         {"population": 6_150_451,  "density_per_km2": 73.2},
    "Occitanie":                  {"population": 6_124_653,  "density_per_km2": 84.2},
    "Grand Est":                  {"population": 5_563_400,  "density_per_km2": 96.9},
    "Provence-Alpes-Côte d'Azur": {"population": 5_218_960,  "density_per_km2": 166.2},
}
