"""Predeclared Stage 4 experiment. Changes require a new research experiment."""

from config.datasets import PROJECT_ROOT

STAGE3_ID = "stage3_daily-ten-v1_56df41c9f9659bac"
STAGE3_DIRECTORY = PROJECT_ROOT / "data" / "research_derived" / STAGE3_ID
MODEL_ROOT = PROJECT_ROOT / "models"
SEED = 42
CPU_JOBS = 2
THRESHOLD = 0.50
CLASS_MAPPING = {"Bearish": 0, "Bullish": 1}
LR_GRID = {"C": [0.01, 0.1, 1.0, 10.0], "class_weight": [None, "balanced"]}
RF_SPACE = {
    "n_estimators": [100, 200],
    "max_depth": [3, 6, 12, None],
    "min_samples_leaf": [5, 20, 50],
    "min_samples_split": [2, 10],
    "max_features": ["sqrt", 0.5, 1.0],
    "class_weight": [None, "balanced"],
}
RF_COMBINATIONS = 20
