"""Tests for the Google Form questionnaire summary (src/uat_form_analysis.py)."""

import csv

import pytest

from src import uat_form_analysis as uat


def test_sus_all_best_answers_is_100():
    assert uat.sus_score([5, 1, 5, 1, 5, 1, 5, 1, 5, 1]) == 100


def test_sus_all_neutral_is_50():
    assert uat.sus_score([3] * 10) == 50


def test_sus_all_worst_answers_is_0():
    assert uat.sus_score([1, 5, 1, 5, 1, 5, 1, 5, 1, 5]) == 0


def test_sus_known_worked_example():
    # Odd items minus 1: 4+4+3+1+1 = 13; even items 5 minus answer: 3+1+3+4+2 = 13; 26 * 2.5 = 65.
    assert uat.sus_score([5, 2, 5, 4, 4, 2, 2, 1, 2, 3]) == 65


@pytest.mark.parametrize("bad", [[3] * 9, [3] * 11, [0] + [3] * 9, [6] + [3] * 9])
def test_sus_rejects_wrong_input(bad):
    with pytest.raises(ValueError):
        uat.sus_score(bad)


def _write_csv(path, rows):
    header = ["Timestamp", "Name or nickname", "Email address", "Age group",
              "How much experience do you have with stocks or share trading?",
              "How familiar are you with technical indicators such as RSI or MACD?"]
    header += [f"{uat.TASK_PREFIX} [{t}]" for t in ("1. one", "2. two")]
    header += [f"{uat.GRID_PREFIX} [{s}]" for s in uat.SUS_STATEMENTS]
    header += [f"{uat.GRID_PREFIX} [{s}]" for s in uat.FEATURE_STATEMENTS]
    header += list(uat.OVERALL_QUESTIONS.values()) + [uat.USEFUL_QUESTION + " (tick up to 2)"]
    header += uat.COMMENT_QUESTIONS
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def _row(timestamp, name, sus, task="Done easily"):
    return ([timestamp, name, f"{name}@example.com", "18–24", "Beginner", "Heard of them", task, task]
            + [f"{a} – x" for a in sus] + ["4 – Agree"] * 6 + ["5", "4", "Watchlist, Risk outlook",
                                                              "likes", "", "idea"])


def test_analyse_scores_codes_and_hides_names(tmp_path):
    path = tmp_path / "r.csv"
    _write_csv(path, [
        _row("12/18/2026 14:00:00", "Quincy", [3] * 10),                       # second by time
        _row("12/18/2026 09:00:00", "Zorro", [5, 1, 5, 1, 5, 1, 5, 1, 5, 1]),  # first by time
    ])
    summary, comments = uat.analyse(path)
    assert summary["respondents"] == 2
    assert summary["sus"]["per_participant"] == {"P01": 100, "P02": 50}
    assert summary["sus"]["mean"] == 75 and summary["sus"]["above_average_68"] == 1
    assert summary["tasks"]["1. one"]["Done easily"] == 2
    assert summary["most_useful_features"] == {"Watchlist": 2, "Risk outlook": 2}
    assert summary["feature_statements"][uat.FEATURE_STATEMENTS[0]]["agree_or_strongly_agree"] == 2
    text = uat.to_markdown(summary) + uat.comments_markdown(comments)
    assert "Quincy" not in text and "Zorro" not in text and "example.com" not in text


def test_analyse_rejects_empty_file(tmp_path):
    path = tmp_path / "empty.csv"
    _write_csv(path, [])
    with pytest.raises(ValueError):
        uat.analyse(path)
