"""The applied-model evidence shown on the website must match the saved experiment reports."""

import json

from config.applied_model import EVIDENCE, EXTREME_EVIDENCE, REPORT, evidence_sentence
from config.datasets import PROJECT_ROOT


def test_evidence_matches_saved_generalisation_report():
    report = json.loads((PROJECT_ROOT / REPORT).read_text(encoding="utf-8"))
    holdout = report["results"]["holdout_stocks_2026"]
    assert holdout["stocks"] == EVIDENCE["holdout_stocks"]
    current = holdout["overall"]["B_current_model"]
    assert current["rows"] == EVIDENCE["holdout_rows"]
    assert current["accuracy"] == EVIDENCE["accuracy"] and current["macro_f1"] == EVIDENCE["macro_f1"]
    assert holdout["overall"]["baseline_previous_direction"]["accuracy"] == EVIDENCE["baseline_previous_direction_accuracy"]
    assert report["protected_files"]["unchanged"] is True


def test_confidence_finding_matches_saved_check():
    check = json.loads((PROJECT_ROOT / REPORT).with_name("confidence_check.json").read_text(encoding="utf-8"))
    correlations = [group["correlation_confidence_correct"] for group in check["groups"].values()]
    assert max(abs(value) for value in correlations) < 0.05 and EVIDENCE["confidence_reliable"] is False


def test_evidence_sentence_and_extreme_figures_are_plain():
    sentence = evidence_sentence()
    assert "52.1% correct" in sentence and "47.8%" in sentence and "not validated" in sentence
    assert 0 < EXTREME_EVIDENCE["share_of_holdout_rows"] < 0.2
