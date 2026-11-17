"""Small synthetic Stage 4 checks; never fit or evaluate the research experiment."""

import warnings

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression

from config.features import FEATURE_COLUMNS
from src.modeling import (
    build_pipeline,
    bullish_probabilities,
    checked_features,
    classification_metrics,
    evaluate_pipeline,
    fit_pipeline,
    fitted_class_weights,
    majority_class,
    model_inputs,
    previous_direction,
    redundancy_audit,
    threshold_labels,
)


def synthetic_rows(count=24):
    """Artificial features, labels and metadata, unrelated to saved market data."""
    random = np.random.default_rng(123)
    frame = pd.DataFrame(random.normal(size=(count, len(FEATURE_COLUMNS))), columns=FEATURE_COLUMNS)
    frame["Ticker"] = np.resize(["AAPL", "MSFT"], count)
    frame["Label"] = np.resize([0, 0, 1], count)
    frame["Date"] = pd.date_range("2022-01-01", periods=count)
    frame["TargetDate"] = frame["Date"] + pd.Timedelta(days=1)
    frame["NextClose"] = frame["Label"] * 1_000_000
    frame["FutureReturn"] = frame["Label"]
    frame["Partition"] = "synthetic"
    return frame


def test_allowlist_excludes_targets_future_metadata_and_unapproved_numbers():
    frame = synthetic_rows()
    frame["FutureClose"] = frame["Label"] * 100
    frame["future_return"] = frame["Label"]
    frame["HistoryCount"] = 999
    frame["SMA20"] = 123.0
    frame["RowId"] = "unapproved-identifier"
    inputs = model_inputs(frame)
    assert inputs.columns.tolist() == [*FEATURE_COLUMNS, "Ticker"]
    for column in set(frame.columns) - set(inputs.columns):
        assert column not in inputs
    inputs.loc[0, FEATURE_COLUMNS[0]] = 999
    assert frame.loc[0, FEATURE_COLUMNS[0]] != 999


@pytest.mark.parametrize("features", [[], ["NextClose"], ["Label"], ["Date"], ["FutureReturn"],
                                    [FEATURE_COLUMNS[0], FEATURE_COLUMNS[0]], list(reversed(FEATURE_COLUMNS))])
def test_feature_configuration_rejects_unapproved_duplicate_and_reordered_inputs(features):
    with pytest.raises(ValueError, match="approved Stage 3"):
        checked_features(features)


def test_reduced_allowlist_preserves_approved_order_and_drops_other_approved_features():
    subset = [FEATURE_COLUMNS[0], FEATURE_COLUMNS[3], FEATURE_COLUMNS[8]]
    assert model_inputs(synthetic_rows(), subset).columns.tolist() == subset + ["Ticker"]


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "infinite"])
def test_ambiguous_missing_and_infinite_model_inputs_fail(mutation):
    frame = synthetic_rows()
    if mutation == "missing":
        frame = frame.drop(columns=FEATURE_COLUMNS[2])
    elif mutation == "duplicate":
        frame = pd.concat([frame, frame[[FEATURE_COLUMNS[2]]]], axis=1)
    else:
        frame.loc[0, FEATURE_COLUMNS[2]] = np.inf
    with pytest.raises(ValueError):
        model_inputs(frame)


@pytest.mark.parametrize("ticker", ["META", "aapl", "", None])
def test_unsupported_or_missing_ticker_is_not_silently_one_hot_encoded(ticker):
    frame = synthetic_rows()
    frame.loc[0, "Ticker"] = ticker
    with pytest.raises(ValueError, match="Unsupported ticker.*AAPL.*NVDA"):
        model_inputs(frame)


@pytest.mark.parametrize("model_type,parameters", [
    ("LogisticRegression", {"C": 0.1}),
    ("RandomForest", {"n_estimators": 8, "max_depth": 2, "min_samples_leaf": 2}),
])
def test_medians_scaling_and_encoding_fit_training_rows_only(model_type, parameters):
    training = synthetic_rows(6)
    feature = FEATURE_COLUMNS[0]
    training[feature] = [0.0, 2.0, 4.0, np.nan, 6.0, 8.0]
    pipeline, audit = fit_pipeline(build_pipeline(model_type, parameters), training)
    preprocessing = pipeline.named_steps["preprocessing"]
    numeric = preprocessing.named_transformers_["numeric"]
    imputer = numeric.named_steps["imputer"]
    scaler = numeric.named_steps["scaler"]
    encoder = preprocessing.named_transformers_["ticker"]
    assert imputer.statistics_[0] == 4.0
    expected = np.array([0, 2, 4, 4, 6, 8], dtype=float)
    assert scaler.mean_[0] == pytest.approx(expected.mean())
    assert scaler.var_[0] == pytest.approx(expected.var(ddof=0))
    assert scaler.n_samples_seen_ == 6
    assert encoder.categories_[0].tolist() == ["AAPL", "MSFT"]
    before = (imputer.statistics_.copy(), scaler.mean_.copy(), scaler.var_.copy())
    later = synthetic_rows(9)
    later[feature] = 1_000_000.0
    later["Ticker"] = "AMZN"  # Supported stock absent from this synthetic training fold.
    evaluate_pipeline(pipeline, later)
    for actual, saved in zip((imputer.statistics_, scaler.mean_, scaler.var_), before):
        np.testing.assert_array_equal(actual, saved)
    assert encoder.categories_[0].tolist() == ["AAPL", "MSFT"]
    assert audit["rows"] == len(training)


def test_future_columns_cannot_affect_learned_transformation_or_probability():
    training = synthetic_rows()
    pipeline, _ = fit_pipeline(build_pipeline("LogisticRegression", {"C": 0.1}), training)
    original = model_inputs(training)
    adversarial = training.copy()
    for column in ["Label", "NextClose", "FutureReturn", "Partition", "TargetDate"]:
        adversarial[column] = "deliberately-invalid-and-future-derived"
    probability = bullish_probabilities(pipeline, model_inputs(adversarial))
    np.testing.assert_array_equal(probability, bullish_probabilities(pipeline, original))
    assert pipeline.feature_names_in_.tolist() == [*FEATURE_COLUMNS, "Ticker"]
    transformed_names = pipeline.named_steps["preprocessing"].get_feature_names_out().tolist()
    assert len(transformed_names) == len(FEATURE_COLUMNS) + 2
    assert not any("Label" in name or "Future" in name or "Date" in name for name in transformed_names)


def test_balanced_weights_and_classifier_fit_use_only_the_relevant_training_subset(monkeypatch):
    training = synthetic_rows(12)
    training["Label"] = [0] * 9 + [1] * 3
    later = synthetic_rows(30)
    later["Label"] = [0, 0] + [1] * 28
    captured = []
    original_fit = LogisticRegression.fit

    def capture_fit(estimator, inputs, labels, *args, **kwargs):
        captured.append((np.asarray(labels).copy(), estimator.class_weight))
        return original_fit(estimator, inputs, labels, *args, **kwargs)

    monkeypatch.setattr(LogisticRegression, "fit", capture_fit)
    pipeline, audit = fit_pipeline(build_pipeline("LogisticRegression", {"class_weight": "balanced"}), training)
    assert audit["effective_class_weights"] == {"0": pytest.approx(12 / 18), "1": 2.0}
    assert len(captured) == 1 and captured[0][1] == "balanced"
    np.testing.assert_array_equal(captured[0][0], training["Label"])
    evaluate_pipeline(pipeline, later)
    assert len(captured) == 1  # Evaluation cannot refit class weighting or preprocessing.
    assert fitted_class_weights(training["Label"], "balanced") != fitted_class_weights(later["Label"], "balanced")
    assert fitted_class_weights(training["Label"], None) == {"0": 1.0, "1": 1.0}


def test_convergence_warning_is_an_error_to_investigate(monkeypatch):
    pipeline = build_pipeline("LogisticRegression", {})

    def unconverged_fit(*args, **kwargs):
        warnings.warn("synthetic solver did not converge", ConvergenceWarning)

    monkeypatch.setattr(pipeline, "fit", unconverged_fit)
    with pytest.raises(ConvergenceWarning, match="did not converge"):
        fit_pipeline(pipeline, synthetic_rows())


class ProbabilityStub:
    def __init__(self, classes, probabilities):
        self.classes_ = np.asarray(classes)
        self.probabilities = np.asarray(probabilities)

    def predict_proba(self, inputs):
        return self.probabilities


def test_bullish_probability_uses_class_identity_even_when_class_order_is_reversed():
    inputs = pd.DataFrame({"synthetic": [1, 2, 3]})
    reversed_model = ProbabilityStub([1, 0], [[0.7, 0.3], [0.1, 0.9], [0.5, 0.5]])
    np.testing.assert_array_equal(bullish_probabilities(reversed_model, inputs), [0.7, 0.1, 0.5])
    np.testing.assert_array_equal(threshold_labels(bullish_probabilities(reversed_model, inputs)), [1, 0, 1])


@pytest.mark.parametrize("classes,probabilities", [
    ([0], [[1.0]]),
    ([0, 2], [[0.2, 0.8]]),
    ([0, 1], [[0.2, np.nan]]),
    ([0, 1], [[0.2, 0.9]]),
    ([0, 1], [[-0.1, 1.1]]),
    ([0, 1], [[0.2, 0.8], [0.4, 0.6]]),
])
def test_invalid_class_mapping_and_probability_output_fail(classes, probabilities):
    with pytest.raises(ValueError):
        bullish_probabilities(ProbabilityStub(classes, probabilities), pd.DataFrame({"x": [1]}))


def test_fixed_threshold_includes_exact_half_in_bullish_class():
    values = [0, np.nextafter(0.5, 0), 0.5, np.nextafter(0.5, 1), 1]
    np.testing.assert_array_equal(threshold_labels(values), [0, 0, 1, 1, 1])


@pytest.mark.parametrize("values", [[np.nan], [np.inf], [-0.01], [1.01]])
def test_invalid_threshold_probability_is_rejected(values):
    with pytest.raises(ValueError, match="finite values"):
        threshold_labels(values)


def test_majority_uses_training_labels_with_predeclared_bullish_tie():
    assert majority_class(pd.DataFrame({"Label": [0, 0, 1]})) == 0
    assert majority_class(pd.DataFrame({"Label": [0, 1, 1]})) == 1
    assert majority_class(pd.DataFrame({"Label": [0, 1]})) == 1
    assert majority_class(pd.DataFrame({"Label": [0, 0]})) == 0
    assert majority_class(pd.DataFrame({"Label": [1, 1]})) == 1


@pytest.mark.parametrize("labels", [[], [np.nan], [0, 2], [0, 0.5], ["0", "1"]])
def test_majority_rejects_empty_missing_or_nonbinary_training_labels(labels):
    with pytest.raises(ValueError, match="nonempty binary training labels"):
        majority_class(pd.DataFrame({"Label": labels}))


def test_previous_direction_uses_feature_date_return_with_bullish_flat_tie():
    rows = pd.DataFrame({
        "return_1d": [-0.01, 0, 0.01, -0.0],
        "Label": [1, 0, 0, 0],
        "NextClose": [999, 0, 0, 0],
        "FutureReturn": [1, -1, -1, -1],
    })
    np.testing.assert_array_equal(previous_direction(rows), [0, 1, 1, 1])
    rows["Label"] = 1 - rows["Label"]
    rows["NextClose"] = 999_999
    np.testing.assert_array_equal(previous_direction(rows), [0, 1, 1, 1])


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
def test_previous_direction_rejects_unavailable_feature_returns(value):
    with pytest.raises(ValueError, match="finite feature-date returns"):
        previous_direction(pd.DataFrame({"return_1d": [value]}))


def test_independent_confusion_matrix_and_class_metrics_have_explicit_order():
    metrics = classification_metrics([0, 0, 0, 1, 1], [0, 1, 1, 0, 1])
    assert metrics["sample_count"] == 5
    assert metrics["class_order"] == ["Bearish (0)", "Bullish (1)"]
    assert metrics["confusion_matrix"] == [[1, 2], [1, 1]]
    assert metrics["macro_f1"] == pytest.approx(0.4)
    assert metrics["balanced_accuracy"] == pytest.approx((1 / 3 + 1 / 2) / 2)
    assert metrics["per_class"]["Bearish"]["precision"] == 0.5
    assert metrics["per_class"]["Bearish"]["recall"] == pytest.approx(1 / 3)
    assert metrics["per_class"]["Bullish"]["precision"] == pytest.approx(1 / 3)
    assert metrics["per_class"]["Bullish"]["recall"] == 0.5


@pytest.mark.parametrize("model_type,parameters", [
    ("LogisticRegression", {"C": 0.1, "class_weight": "balanced"}),
    ("RandomForest", {"n_estimators": 8, "max_depth": 2, "class_weight": "balanced"}),
])
def test_complete_pipeline_save_load_reproduces_probabilities_and_predictions(tmp_path, model_type, parameters):
    training, evaluation = synthetic_rows(24), synthetic_rows(9)
    pipeline, _ = fit_pipeline(build_pipeline(model_type, parameters), training)
    expected_report, expected_labels, expected_probabilities = evaluate_pipeline(pipeline, evaluation)
    trusted_path = tmp_path / "synthetic-project-generated-pipeline.joblib"
    joblib.dump(pipeline, trusted_path)
    restored = joblib.load(trusted_path)
    actual_report, actual_labels, actual_probabilities = evaluate_pipeline(restored, evaluation)
    np.testing.assert_array_equal(actual_labels, expected_labels)
    # Parallel forest tree accumulation may differ at machine precision after
    # reload; probabilities must agree to 1e-14 and labels remain exactly equal.
    np.testing.assert_allclose(actual_probabilities, expected_probabilities, rtol=0, atol=1e-14)
    assert actual_report["overall"] == expected_report["overall"]
    assert sum(stock["sample_count"] for stock in actual_report["per_stock"].values()) == len(evaluation)
    assert set(actual_report["per_stock"]) == {"AAPL", "MSFT"}


def test_training_redundancy_flags_spearman_duplication_but_keeps_candidate_comparison_small():
    training = synthetic_rows(60)
    training["sma20_distance"] = np.arange(60, dtype=float)
    training["bb_position"] = training["sma20_distance"] ** 3  # Monotonic nonlinear duplication.
    training["volume_change"] = 7.0
    training["FutureReturn"] = training["rsi14"]
    audit = redundancy_audit(training)
    assert audit["constants"] == ["volume_change"]
    assert audit["candidate_sets"]["full"] == [f for f in FEATURE_COLUMNS if f != "volume_change"]
    assert audit["candidate_sets"]["reduced"] == [f for f in FEATURE_COLUMNS if f not in {"volume_change", "bb_position"}]
    assert set(audit["spearman_matrix"]) == set(FEATURE_COLUMNS)
    assert any(pair["first"] == "sma20_distance" and pair["second"] == "bb_position"
               and pair["spearman"] == pytest.approx(1) for pair in audit["flagged_pairs"])
    assert "rsi14" in audit["candidate_sets"]["reduced"]


def test_flagged_correlation_does_not_automatically_discard_every_pair():
    training = synthetic_rows(80)
    training["momentum_5d"] = training["return_1d"] * -4
    audit = redundancy_audit(training)
    assert any(pair["first"] == "return_1d" and pair["second"] == "momentum_5d"
               for pair in audit["flagged_pairs"])
    assert audit["candidate_sets"] == {"full": list(FEATURE_COLUMNS)}

