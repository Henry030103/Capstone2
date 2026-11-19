"""Stage 10 Part B: UAT forms, results template and analysis (made-up sample answers only)."""

import json

import pytest

# Optional testing tools (requirements-dev.txt); a plain install skips these tests.
Document = pytest.importorskip("docx").Document
load_workbook = pytest.importorskip("openpyxl").load_workbook

from config.uat import OPEN_QUESTIONS, RATING_ITEMS, SUS_ITEMS, TASKS  # noqa: E402
from src import uat_analysis, uat_materials  # noqa: E402


def _fill(path, participants):
    """participants: {code: (session, B1, B2, outcomes list, seconds list, ratings list, sus list, comments)}"""
    book = uat_materials.results_template()
    sheets = {name: book[name] for name in ("Participants", "Tasks", "Ratings", "SUS", "Comments")}

    def row_for(sheet, code, key=None, key_column=2):
        for row in sheet.iter_rows(min_row=2):
            if row[0].value == code and (key is None or row[key_column - 1].value == key):
                return row
        raise KeyError(code)

    for code, (session, b1, b2, outcomes, seconds, ratings, sus, comments) in participants.items():
        row = row_for(sheets["Participants"], code)
        row[1].value, row[3].value, row[4].value = session, b1, b2
        for (task_id, *_), outcome, time in zip(TASKS, outcomes, seconds):
            row = row_for(sheets["Tasks"], code, task_id)
            row[2].value, row[3].value = outcome, time
        row = row_for(sheets["Ratings"], code)
        for cell, value in zip(row[1:], ratings):
            cell.value = value
        row = row_for(sheets["SUS"], code)
        for cell, value in zip(row[1:], sus):
            cell.value = value
        for (question_id, _), (text, theme) in zip(OPEN_QUESTIONS, comments):
            row = row_for(sheets["Comments"], code, question_id)
            row[2].value, row[3].value = text, theme
    book.save(path)
    return path


ALL_SUCCESS = ["Success"] * len(TASKS)
SAMPLE = {
    "P01": ("Pilot", "Beginner", "Heard of them", ALL_SUCCESS, [30] * 11, [4] * 10, [3] * 10,
            [("Charts", "Interface clarity"), ("", ""), ("", "")]),
    "P02": ("Final", "Beginner", "Heard of them", ["Success"] * 5 + ["With help"] + ["Success"] * 5,
            [20, 25, 40, 35, 30, 200, 15, 10, 60, 45, 50], [5, 4, 3, 4, 5, 5, 4, 4, 5, 3], [4, 2, 4, 1, 4, 2, 5, 1, 4, 2],
            [("The risk level", "Interface clarity"), ("SHAP chart labels", "Explanation quality"), ("", "")]),
    "P03": ("Final", "Experienced", "Use them often", ["Success"] * 10 + ["Not completed"],
            [10, 15, 30, 25, 20, 60, 10, 8, 40, 35, 180], [4, 4, 2, 3, 5, 5, 5, 3, 4, 2], [5, 1, 5, 1, 5, 1, 5, 1, 5, 1],
            [("The assistant", "Assistant"), ("", ""), ("More stocks in the watchlist", "Other")]),
}


def test_sus_scoring_matches_brookes_method():
    assert uat_analysis.sus_score([3] * 10) == 50.0
    assert uat_analysis.sus_score([5, 1] * 5) == 100.0
    assert uat_analysis.sus_score([1, 5] * 5) == 0.0
    assert uat_analysis.sus_score([4, 2, 4, 1, 4, 2, 5, 1, 4, 2]) == 82.5     # (16 + 17) x 2.5
    assert [uat_analysis.sus_adjective(s) for s in (90, 75, 60, 40, 10)] == ["Excellent", "Good", "OK", "Poor",
                                                                              "Awful"]
    with pytest.raises(ValueError):
        uat_analysis.sus_score([3] * 9)


def test_summary_separates_rounds_and_reports_medians_ranges_and_distributions(tmp_path):
    data = uat_analysis.load(_fill(tmp_path / "results.xlsx", SAMPLE))
    assert set(data["participants"]) == {"P01", "P02", "P03"}           # unused template codes ignored
    final = uat_analysis.summarise(data, "Final")
    pilot = uat_analysis.summarise(data, "Pilot")
    assert final["participants"] == 2 and pilot["participants"] == 1
    t6 = final["tasks"]["T6"]
    assert t6["outcomes"] == {"Success": 1, "With help": 1, "Not completed": 0}
    assert t6["success_alone_percent"] == 50.0 and t6["completed_percent"] == 100.0
    assert t6["seconds"] == {"n": 2, "median": 130.0, "min": 60.0, "max": 200.0}
    assert final["tasks"]["T11"]["outcomes"]["Not completed"] == 1
    r3 = final["ratings"]["R3"]
    assert (r3["median"], r3["min"], r3["max"]) == (2.5, 2, 3)
    assert r3["distribution"] == {"1": 0, "2": 1, "3": 1, "4": 0, "5": 0}
    assert final["sus"]["scores"] == [82.5, 100.0] and final["sus"]["mean"] == 91.2
    assert final["sus"]["adjective_of_mean"] == "Excellent" and final["sus"]["above_average_68"] == 2
    assert final["comments"]["Interface clarity"] == ["The risk level"]
    assert final["background"]["B1"]["counts"] == {"None": 0, "Beginner": 1, "Some experience": 0, "Experienced": 1}
    text = uat_analysis.markdown({"pilot": pilot, "final": final})
    assert "## Final round" in text and "| T6 |" in text and "mean 91.2 (Excellent)" in text


@pytest.mark.parametrize("change, message", [
    (lambda s: s.__setitem__("P02", (*s["P02"][:5], [9] + [4] * 9, *s["P02"][6:])), "whole number from 1 to 5"),
    (lambda s: s.__setitem__("P02", (*s["P02"][:3], [None] + ALL_SUCCESS[1:], *s["P02"][4:])), "has no outcome"),
    (lambda s: s.__setitem__("P02", ("Main", *s["P02"][1:])), "session type"),
    (lambda s: s.__setitem__("P02", (*s["P02"][:7], [("x", "Mood")] * 3)), "theme"),
])
def test_invalid_entries_are_reported_with_their_location(tmp_path, change, message):
    sample = dict(SAMPLE)
    change(sample)
    with pytest.raises(uat_analysis.UATDataError, match=message):
        uat_analysis.load(_fill(tmp_path / "results.xlsx", sample))


def test_command_writes_combined_reports_only(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(uat_analysis, "PROJECT_ROOT", tmp_path)
    path = _fill(tmp_path / "results.xlsx", SAMPLE)
    assert uat_analysis.main([str(path)]) == 0
    summary = json.loads((tmp_path / "reports" / "uat" / "uat_summary.json").read_text(encoding="utf-8"))
    assert summary["final"]["participants"] == 2
    assert "P02" not in json.dumps(summary["final"]["ratings"])              # no individual rating rows
    assert uat_analysis.main([str(tmp_path / "missing.xlsx")]) == 2


def test_empty_template_is_explained_not_crashed(tmp_path, capsys):
    path = tmp_path / "empty.xlsx"
    uat_materials.results_template().save(path)
    assert uat_analysis.main([str(path)]) == 1
    assert "nothing to analyse" in capsys.readouterr().out


def test_forms_and_template_match_the_shared_definitions(tmp_path, monkeypatch):
    monkeypatch.setattr(uat_materials, "FOLDER", tmp_path)
    assert uat_materials.main() == 0
    tasks = "\n".join(p.text for p in Document(tmp_path / "2-participant-tasks.docx").paragraphs)
    assert all(text in tasks for _, text, _, _ in TASKS)
    questionnaire = Document(tmp_path / "4-questionnaire.docx")
    cells = " ".join(cell.text for table in questionnaire.tables for row in table.rows for cell in row.cells)
    assert all(text in cells for _, text, _ in RATING_ITEMS) and all(text in cells for _, text in SUS_ITEMS)
    consent = "\n".join(p.text for p in Document(tmp_path / "1-information-and-consent.docx").paragraphs)
    assert "18 years old or over" in consent and "not financial advice" in consent
    book = load_workbook(tmp_path / "uat_results_template.xlsx")
    assert book.sheetnames == ["Read me", "Participants", "Tasks", "Ratings", "SUS", "Comments"]
    assert [c.value for c in book["Ratings"][1]][1:] == [item[0] for item in RATING_ITEMS]
