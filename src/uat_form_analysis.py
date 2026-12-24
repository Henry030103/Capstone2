"""Summarise the StockInsight Google Form usability questionnaire.

    python -m src.uat_form_analysis data\\uat\\uat_responses.csv

Reads the CSV exported from the Google Form (Responses > Link to Sheets > File > Download > CSV).
Names and emails are never copied into the output: respondents become P01, P02 ... in the order of
their timestamps. Writes, under reports/uat/:

* uat_form_summary.md / .json   combined results only (profile, task ease, SUS, feature ratings)
* uat_form_comments.md          the free-text answers by participant code, for theming by hand

The System Usability Scale (SUS) follows Brooke (1996): for items 1, 3, 5, 7 and 9 the score is the
answer minus 1; for items 2, 4, 6, 8 and 10 it is 5 minus the answer; the ten values are added and
multiplied by 2.5, giving 0 to 100. The published average, used for comparison, is 68.
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "reports" / "uat"

SUS_AVERAGE = 68.0
TASK_OUTCOMES = ["Done easily", "Done with some difficulty", "Could not do it"]
AGREE_WORDS = {"1": "Strongly disagree", "2": "Disagree", "3": "Neutral", "4": "Agree", "5": "Strongly agree"}

# The question text in the export is "<grid title> [<row>]"; rows are matched by their start.
TASK_PREFIX = "How did each task go?"
GRID_PREFIX = "How strongly do you agree or disagree with each statement?"
SUS_STATEMENTS = [
    "I think I would like to use this website frequently",
    "I found the website unnecessarily complex",
    "I thought the website was easy to use",
    "I think I would need a technical person's help to use it",
    "I found the various functions well integrated",
    "I thought there was too much inconsistency",
    "Most people would learn to use it very quickly",
    "I found the website very cumbersome to use",
    "I felt very confident using the website",
    "I needed to learn a lot before I could get going",
]
FEATURE_STATEMENTS = [
    "It was easy to find my way around the website",
    "The terms Bullish, Bearish and Low, Medium, High risk were clear",
    'The "Why this prediction?" explanation helped me understand the forecast',
    'The "What if I had bought?" feature was easy to use and useful',
    "It was clear that the website gives information, not financial advice",
    "I would trust this website as one input to my own decisions",
]
PROFILE_QUESTIONS = {
    "age": "Age group",
    "experience": "How much experience do you have with stocks or share trading?",
    "indicators": "How familiar are you with technical indicators",
}
OVERALL_QUESTIONS = {
    "satisfaction": "Overall, how satisfied are you with the website?",
    "reuse": "How likely are you to use this website again?",
}
USEFUL_QUESTION = "Which features did you find most useful?"
COMMENT_QUESTIONS = [
    "What did you like most about the website?",
    "What was confusing or difficult, or did anything look wrong?",
    "Any suggestions or other comments?",
]


def sus_score(answers: list[int]) -> float:
    """SUS score (0-100) from the ten answers (1-5), in the standard item order."""
    if len(answers) != 10 or any(a not in (1, 2, 3, 4, 5) for a in answers):
        raise ValueError("SUS needs ten answers, each from 1 to 5")
    total = sum((a - 1) if i % 2 == 0 else (5 - a) for i, a in enumerate(answers))
    return total * 2.5


def _number(text: str) -> int:
    """'4 – Agree' -> 4 ; '5' -> 5."""
    return int(text.strip()[0])


def _column(header: list[str], start: str) -> str:
    matches = [h for h in header if h.startswith(start)]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one column starting with {start!r}, found {len(matches)}")
    return matches[0]


def _grid_column(header: list[str], prefix: str, row: str) -> str:
    wanted = f"{prefix} [{row}"
    matches = [h for h in header if h.startswith(wanted)]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one column for {row!r}, found {len(matches)}")
    return matches[0]


def _distribution(values: list[int]) -> dict[str, int]:
    counts = Counter(values)
    return {str(k): counts.get(k, 0) for k in range(1, 6)}


def _describe(values: list[float]) -> dict:
    return {
        "n": len(values),
        "mean": round(statistics.fmean(values), 2),
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
        "sd": round(statistics.stdev(values), 2) if len(values) > 1 else None,
    }


def read_rows(path: Path) -> tuple[list[str], list[dict]]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        header = list(reader.fieldnames or [])
        rows = [row for row in reader if any((v or "").strip() for v in row.values())]
    return header, rows


def _timestamp(row: dict) -> datetime:
    text = row["Timestamp"].strip()
    for fmt in ("%m/%d/%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"cannot read the timestamp {text!r}")


def analyse(path: Path) -> tuple[dict, list[dict]]:
    header, rows = read_rows(path)
    if not rows:
        raise ValueError("the file has no responses")
    rows.sort(key=_timestamp)
    codes = [f"P{i:02d}" for i in range(1, len(rows) + 1)]
    n = len(rows)

    profile = {}
    for key, start in PROFILE_QUESTIONS.items():
        column = _column(header, start)
        profile[key] = dict(Counter(row[column].strip() for row in rows))

    tasks = {}
    task_columns = [h for h in header if h.startswith(f"{TASK_PREFIX} [")]
    for column in task_columns:
        label = column[len(TASK_PREFIX) + 2:-1]
        counts = Counter(row[column].strip() for row in rows)
        tasks[label] = {outcome: counts.get(outcome, 0) for outcome in TASK_OUTCOMES}
    all_easy = sum(
        all(row[c].strip() == TASK_OUTCOMES[0] for c in task_columns) for row in rows)

    sus_columns = [_grid_column(header, GRID_PREFIX, s) for s in SUS_STATEMENTS]
    sus_per_person = []
    for row in rows:
        sus_per_person.append(sus_score([_number(row[c]) for c in sus_columns]))
    sus = _describe(sus_per_person)
    sus["above_average_68"] = sum(s > SUS_AVERAGE for s in sus_per_person)
    sus["per_participant"] = dict(zip(codes, sus_per_person))

    features = {}
    for statement in FEATURE_STATEMENTS:
        values = [_number(row[_grid_column(header, GRID_PREFIX, statement)]) for row in rows]
        features[statement] = {
            **_describe(values),
            "distribution_1_to_5": _distribution(values),
            "agree_or_strongly_agree": sum(v >= 4 for v in values),
        }

    overall = {}
    for key, question in OVERALL_QUESTIONS.items():
        values = [_number(row[_column(header, question)]) for row in rows]
        overall[key] = {**_describe(values), "distribution_1_to_5": _distribution(values)}

    useful_column = _column(header, USEFUL_QUESTION)
    useful = Counter()
    for row in rows:
        for item in row[useful_column].split(", "):
            if item.strip():
                useful[item.strip()] += 1

    summary = {
        "respondents": n,
        "first_response": _timestamp(rows[0]).isoformat(),
        "last_response": _timestamp(rows[-1]).isoformat(),
        "profile": profile,
        "tasks": tasks,
        "participants_who_did_every_task_easily": all_easy,
        "sus": sus,
        "sus_published_average": SUS_AVERAGE,
        "feature_statements": features,
        "overall": overall,
        "most_useful_features": dict(useful.most_common()),
    }

    comments = []
    for code, row in zip(codes, rows):
        entry = {"code": code}
        for question in COMMENT_QUESTIONS:
            entry[question] = row[_column(header, question)].strip()
        comments.append(entry)
    return summary, comments


def _dist_text(distribution: dict[str, int]) -> str:
    return ", ".join(f"{k}: {v}" for k, v in distribution.items())


def to_markdown(summary: dict) -> str:
    n = summary["respondents"]
    lines = [
        "# StockInsight usability questionnaire: combined results",
        "",
        f"Respondents: **{n}** ({summary['first_response'][:10]} to {summary['last_response'][:10]}). "
        "Names and emails are not included. Self-reported answers from a small, self-selected group; "
        "not representative of all investors.",
        "",
        "## Who took part",
        "",
    ]
    for key, label in (("age", "Age group"), ("experience", "Stock experience"),
                       ("indicators", "Familiarity with technical indicators")):
        parts = ", ".join(f"{k}: {v}" for k, v in summary["profile"][key].items())
        lines.append(f"- **{label}:** {parts}")
    lines += ["", "## Task ease (self-reported)", "",
              "| Task | Done easily | Some difficulty | Could not do it |", "| --- | ---: | ---: | ---: |"]
    for label, counts in summary["tasks"].items():
        lines.append(f"| {label} | {counts[TASK_OUTCOMES[0]]} | {counts[TASK_OUTCOMES[1]]} | {counts[TASK_OUTCOMES[2]]} |")
    lines += ["", f"{summary['participants_who_did_every_task_easily']} of {n} did every task easily.", ""]

    sus = summary["sus"]
    lines += ["## System Usability Scale (0-100)", "",
              f"Mean **{sus['mean']}**, median **{sus['median']}**, range {sus['min']} to {sus['max']}"
              + (f", SD {sus['sd']}" if sus["sd"] is not None else "")
              + f". Published average: {SUS_AVERAGE:.0f}. "
              f"{sus['above_average_68']} of {n} scored above it.", ""]
    lines += ["| Code | SUS |", "| --- | ---: |"]
    for code, score in sus["per_participant"].items():
        lines.append(f"| {code} | {score:g} |")

    lines += ["", "## Views on the features (1 = strongly disagree, 5 = strongly agree)", "",
              "| Statement | Median | Mean | Agree or strongly agree | Distribution |",
              "| --- | ---: | ---: | ---: | --- |"]
    for statement, stats in summary["feature_statements"].items():
        lines.append(f"| {statement} | {stats['median']:g} | {stats['mean']} | "
                     f"{stats['agree_or_strongly_agree']} of {n} | {_dist_text(stats['distribution_1_to_5'])} |")

    lines += ["", "## Overall", "", "| Question | Median | Mean | Distribution |", "| --- | ---: | ---: | --- |"]
    labels = {"satisfaction": "Overall satisfaction (1-5)", "reuse": "Likely to use again (1-5)"}
    for key, stats in summary["overall"].items():
        lines.append(f"| {labels[key]} | {stats['median']:g} | {stats['mean']} | {_dist_text(stats['distribution_1_to_5'])} |")

    lines += ["", "## Features chosen as most useful (up to two each)", "", "| Feature | Times chosen |", "| --- | ---: |"]
    for feature, count in summary["most_useful_features"].items():
        lines.append(f"| {feature} | {count} |")
    return "\n".join(lines) + "\n"


def comments_markdown(comments: list[dict]) -> str:
    lines = ["# Free-text answers by participant code (for theming by hand)", "",
             "Check each answer for anything that identifies a person before quoting it.", ""]
    for entry in comments:
        lines.append(f"## {entry['code']}")
        for question in COMMENT_QUESTIONS:
            lines += [f"**{question}**", "", entry[question] or "(no answer)", ""]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: python -m src.uat_form_analysis data\\uat\\uat_responses.csv")
        return 2
    summary, comments = analyse(Path(argv[1]))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "uat_form_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    markdown = to_markdown(summary)
    (OUTPUT_DIR / "uat_form_summary.md").write_text(markdown, encoding="utf-8")
    (OUTPUT_DIR / "uat_form_comments.md").write_text(comments_markdown(comments), encoding="utf-8")
    print(markdown)
    print(f"Written to {OUTPUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
