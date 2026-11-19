"""Stage 10: error analysis of the locked Stage 4 final test (proposal Section 3.5.3).

    python -m src.error_analysis

Reads the saved final-test predictions (``final_test_predictions.parquet``, written once when
the test was run) and joins them with the Stage 3 model-ready rows. It answers the proposal's
three questions: are errors more common for one direction, for one stock, or in highly volatile
periods? It also checks whether errors are concentrated on very small price moves, and whether
a higher model score meant a more reliable forecast.

Nothing is re-predicted, re-trained or re-tuned, and the final-test guard is not touched: this
only describes results that already exist. Output: reports/stage10/error_analysis.json.
"""

import json

import numpy as np
import pandas as pd

from config.datasets import PROJECT_ROOT

MODEL = PROJECT_ROOT / "models" / "stage4_daily-v1_68147cd646af7d04"
STAGE3 = PROJECT_ROOT / "data" / "research_derived" / "stage3_daily-ten-v1_56df41c9f9659bac"
NAMES = {0: "Bearish", 1: "Bullish"}


def _rate(group: pd.DataFrame) -> dict:
    return {"rows": int(len(group)), "correct_percent": round(100 * group["correct"].mean(), 1),
            "predicted_bullish_percent": round(100 * group["Prediction"].mean(), 1),
            "actual_bullish_percent": round(100 * group["TrueLabel"].mean(), 1)}


def _by(frame: pd.DataFrame, column: str) -> dict:
    return {str(key): _rate(group) for key, group in frame.groupby(column, observed=True)}


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    predictions = pd.read_parquet(MODEL / "final_test_predictions.parquet")
    rows = pd.read_parquet(STAGE3 / "model_ready.parquet")
    test = predictions.merge(rows, on="RowId", how="left", validate="one_to_one")
    if test["Ticker"].isna().any() or (test["TrueLabel"] != test["Label"]).any():
        raise ValueError("Saved predictions do not match the Stage 3 rows.")
    test["correct"] = test["TrueLabel"] == test["Prediction"]
    test["next_move_percent"] = 100 * (test["NextClose"] / test["CurrentClose"] - 1)
    test["score_distance"] = (test["P_Bullish"] - 0.5).abs()
    training = rows.loc[rows["Partition"].str.contains("train", case=False)]
    return test, training


def analyse() -> dict:
    test, training = load()
    # Volatility bands are fixed from the TRAINING rows, so the test data never chooses the bins.
    cuts = training["volatility_10d"].quantile([1 / 3, 2 / 3]).to_numpy()
    test["volatility_band"] = pd.cut(test["volatility_10d"], [-np.inf, cuts[0], cuts[1], np.inf],
                                     labels=["calm (lowest third)", "middle third", "volatile (highest third)"])
    size_cuts = [0, 0.25, 0.5, 1.0, 2.0, np.inf]
    test["move_size"] = pd.cut(test["next_move_percent"].abs(), size_cuts, right=False,
                               labels=["under 0.25%", "0.25–0.5%", "0.5–1%", "1–2%", "2% or more"])
    test["score_band"] = pd.cut(test["score_distance"], [0, 0.01, 0.02, 0.05, 1], right=False,
                                labels=["within 1 point of 50%", "1–2 points", "2–5 points", "over 5 points"])
    test["quarter"] = pd.to_datetime(test["Date"]).dt.to_period("Q").astype(str)
    confusion = pd.crosstab(test["TrueLabel"].map(NAMES), test["Prediction"].map(NAMES))
    wrong = test.loc[~test["correct"]]
    examples = (wrong.assign(abs_move=wrong["next_move_percent"].abs())
                .nlargest(10, "abs_move")[["Ticker", "Date", "TargetDate", "P_Bullish", "Prediction", "TrueLabel",
                                           "next_move_percent", "volatility_10d", "rsi14"]])
    examples["Date"] = pd.to_datetime(examples["Date"]).dt.date.astype(str)
    examples["TargetDate"] = pd.to_datetime(examples["TargetDate"]).dt.date.astype(str)
    examples["Prediction"] = examples["Prediction"].map(NAMES)
    examples["TrueLabel"] = examples["TrueLabel"].map(NAMES)
    return {
        "source": {"predictions": str((MODEL / "final_test_predictions.parquet").relative_to(PROJECT_ROOT)),
                   "rows": str((STAGE3 / "model_ready.parquet").relative_to(PROJECT_ROOT)),
                   "note": "Descriptive only; the model was not changed and the final-test guard was not used."},
        "test_period": [str(pd.Timestamp(test["Date"].min()).date()), str(pd.Timestamp(test["Date"].max()).date())],
        "overall": _rate(test),
        "confusion_matrix_rows_actual_columns_predicted": confusion.to_dict(orient="index"),
        "by_actual_direction": _by(test.assign(actual=test["TrueLabel"].map(NAMES)), "actual"),
        "by_predicted_direction": _by(test.assign(predicted=test["Prediction"].map(NAMES)), "predicted"),
        "by_stock": _by(test, "Ticker"),
        "by_volatility_band": _by(test, "volatility_band"),
        "volatility_cut_points_from_training": [round(float(c), 5) for c in cuts],
        "by_next_day_move_size": _by(test, "move_size"),
        "by_model_score_distance_from_50_percent": _by(test, "score_band"),
        "by_quarter": _by(test, "quarter"),
        "largest_moves_predicted_wrongly": examples.round(4).to_dict(orient="records"),
    }


def main() -> int:
    result = analyse()
    folder = PROJECT_ROOT / "reports" / "stage10"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "error_analysis.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    for key in ("overall", "by_actual_direction", "by_predicted_direction", "by_stock", "by_volatility_band",
                "by_next_day_move_size", "by_model_score_distance_from_50_percent", "by_quarter"):
        print(key, json.dumps(result[key], ensure_ascii=False))
    print("confusion", result["confusion_matrix_rows_actual_columns_predicted"])
    for example in result["largest_moves_predicted_wrongly"][:5]:
        print(example)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
