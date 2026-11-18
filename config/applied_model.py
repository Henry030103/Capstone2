"""Evidence for applying the evaluated Stage 4 model to other listed US stocks (Stage 9, Option B).

The saved model was trained and evaluated (locked final test) on five stocks.
A separate generalisation experiment applied the unchanged model to 50 randomly
chosen US stocks it never saw, on January–November 2026 data no model had seen.
These figures are copied from that saved report and are checked by a test.
"""

REPORT = "reports/generalisation_20261118T150706Z/report.json"

EVALUATED_LABEL = "⭐ Evaluated"
APPLIED_LABEL = "Applied model"

EVIDENCE = {
    "holdout_stocks": 50,
    "holdout_rows": 10_629,
    "test_period": "January–November 2026",
    "accuracy": 0.5211214601561766,
    "macro_f1": 0.521097615848793,
    "balanced_accuracy": 0.5215160851480415,
    "baseline_previous_direction_accuracy": 0.47765547088155047,
    "confidence_reliable": False,
}


def evidence_sentence() -> str:
    return (f"Model trained on 5 large US tech stocks; tested on {EVIDENCE['holdout_stocks']} other US stocks in "
            f"{EVIDENCE['test_period']}: {EVIDENCE['accuracy']:.1%} correct (simple baseline "
            f"{EVIDENCE['baseline_previous_direction_accuracy']:.1%}). Close to chance; not validated for this "
            "specific stock.")


# Input-range check. An input is "extreme" when its standardised value (using the
# saved model's own training scaler) is more than EXTREME_Z standard deviations
# from the training mean. On the 50 holdout stocks, 8.0% of 2026 forecasts had an
# extreme input (mostly very volatile small companies); their direction accuracy
# was similar (51.5% versus 52.2%), but the displayed probability is exaggerated.
EXTREME_Z = 8.0
EXTREME_EVIDENCE = {"share_of_holdout_rows": 0.080, "accuracy_extreme": 0.515, "accuracy_other": 0.522}
