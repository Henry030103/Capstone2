"""Stage 10 Part B: summarise the UAT results spreadsheet.

    python -m src.uat_analysis data\\uat\\uat_results.xlsx

Reads the filled-in copy of docs/uat/uat_results_template.xlsx, checks every entry, then writes
reports/uat/uat_summary.json and reports/uat/uat_summary.md with combined results only, for
the pilot and final rounds separately:

* task outcomes (success alone / with help / not completed) and median and range of task times;
* each rating item's median, range and distribution of answers 1-5 (proposal Section 3.5.4);
* System Usability Scale scores (Brooke, 1996): each participant's 0-100 score, then the
  median, mean and range, compared with the published average of 68 (Sauro, 2011) and the
  adjective scale of Bangor, Kortum and Miller (2009);
* written comments grouped by the theme assigned in the Comments sheet.

Participants whose Session type is blank are ignored (unused rows of the template).
"""

from collections import Counter
import json
from pathlib import Path
import statistics
import sys

from openpyxl import load_workbook

from config.datasets import PROJECT_ROOT
from config.uat import (BACKGROUND, COMMENT_THEMES, OPEN_QUESTIONS, OUTCOMES, RATING_ITEMS, SESSION_TYPES,
                        SUS_ITEMS, TASKS)

SUS_AVERAGE = 68.0
# Bangor, Kortum & Miller (2009): mean SUS score observed for each adjective rating.
SUS_ADJECTIVES = ((85.5, "Excellent"), (71.4, "Good"), (50.9, "OK"), (35.7, "Poor"), (0.0, "Awful"))


class UATDataError(ValueError):
    """The spreadsheet has a missing or invalid entry; the message says where."""


def _rows(book, sheet: str) -> list[dict]:
    if sheet not in book.sheetnames:
        raise UATDataError(f"The '{sheet}' sheet is missing.")
    values = list(book[sheet].iter_rows(values_only=True))
    header = [str(v).strip() if v is not None else "" for v in values[0]]
    return [dict(zip(header, row)) for row in values[1:] if any(v not in (None, "") for v in row)]


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def sus_score(answers: list[int]) -> float:
    """Odd items contribute (answer - 1), even items (5 - answer); the total is multiplied by 2.5."""
    if len(answers) != 10 or any(a not in (1, 2, 3, 4, 5) for a in answers):
        raise ValueError("SUS needs ten answers from 1 to 5.")
    return 2.5 * sum((a - 1) if index % 2 == 0 else (5 - a) for index, a in enumerate(answers))


def sus_adjective(score: float) -> str:
    return next(label for threshold, label in SUS_ADJECTIVES if score >= threshold)


def _spread(values: list[float]) -> dict:
    if not values:
        return {"n": 0}
    return {"n": len(values), "median": statistics.median(values), "min": min(values), "max": max(values)}


def load(path: Path) -> dict:
    book = load_workbook(path, data_only=True)
    participants = {}
    for row in _rows(book, "Participants"):
        code, session = _text(row.get("Code")), _text(row.get("Session type"))
        if not session:
            continue
        if session not in SESSION_TYPES:
            raise UATDataError(f"Participants: {code} has session type '{session}' (use Pilot or Final).")
        if code in participants:
            raise UATDataError(f"Participants: {code} appears twice.")
        background = {item_id: _text(row.get(item_id)) for item_id, _, _ in BACKGROUND}
        for item_id, _, options in BACKGROUND:
            if background[item_id] and background[item_id] not in options:
                raise UATDataError(f"Participants: {code} {item_id} '{background[item_id]}' is not an option.")
        participants[code] = {"session": session, "background": background}
    if not participants:
        raise UATDataError("No participant has a Session type yet, so there is nothing to analyse.")

    tasks = {code: {} for code in participants}
    for row in _rows(book, "Tasks"):
        code, task = _text(row.get("Code")), _text(row.get("Task"))
        if code not in participants:
            continue
        outcome, seconds = _text(row.get("Outcome")), row.get("Seconds")
        if not outcome:
            raise UATDataError(f"Tasks: {code} {task} has no outcome.")
        if outcome not in OUTCOMES:
            raise UATDataError(f"Tasks: {code} {task} outcome '{outcome}' (use {', '.join(OUTCOMES)}).")
        if seconds not in (None, "") and (not isinstance(seconds, (int, float)) or seconds < 0):
            raise UATDataError(f"Tasks: {code} {task} seconds '{seconds}' must be a positive number.")
        tasks[code][task] = {"outcome": outcome, "seconds": None if seconds in (None, "") else float(seconds),
                             "notes": _text(row.get("Notes"))}
    for code, recorded in tasks.items():
        missing = [task_id for task_id, *_ in TASKS if task_id not in recorded]
        if missing:
            raise UATDataError(f"Tasks: {code} has no row for {', '.join(missing)}.")

    def scores(sheet: str, items) -> dict:
        result = {}
        for row in _rows(book, sheet):
            code = _text(row.get("Code"))
            if code not in participants:
                continue
            answers = {}
            for item_id, *_ in items:
                value = row.get(item_id)
                if value in (None, ""):
                    continue
                if not isinstance(value, (int, float)) or value != int(value) or not 1 <= value <= 5:
                    raise UATDataError(f"{sheet}: {code} {item_id} '{value}' must be a whole number from 1 to 5.")
                answers[item_id] = int(value)
            result[code] = answers
        return result

    comments = []
    for row in _rows(book, "Comments"):
        code, text = _text(row.get("Code")), _text(row.get("Comment"))
        if code in participants and text:
            theme = _text(row.get("Theme")) or "Not yet themed"
            if theme != "Not yet themed" and theme not in COMMENT_THEMES:
                raise UATDataError(f"Comments: {code} theme '{theme}' is not one of {', '.join(COMMENT_THEMES)}.")
            comments.append({"code": code, "question": _text(row.get("Question")), "comment": text, "theme": theme})
    return {"participants": participants, "tasks": tasks, "ratings": scores("Ratings", RATING_ITEMS),
            "sus": scores("SUS", SUS_ITEMS), "comments": comments}


def summarise(data: dict, session: str) -> dict:
    codes = [code for code, p in data["participants"].items() if p["session"] == session]
    if not codes:
        return {"participants": 0}
    result = {"participants": len(codes), "background": {}}
    for item_id, question, options in BACKGROUND:
        counts = Counter(data["participants"][code]["background"][item_id] or "No answer" for code in codes)
        result["background"][item_id] = {"question": question,
                                         "counts": {o: counts.get(o, 0) for o in (*options, "No answer")
                                                    if counts.get(o, 0) or o != "No answer"}}
    result["tasks"] = {}
    for task_id, text, _, requirement in TASKS:
        entries = [data["tasks"][code][task_id] for code in codes]
        outcomes = Counter(e["outcome"] for e in entries)
        times = [e["seconds"] for e in entries if e["seconds"] is not None]
        result["tasks"][task_id] = {
            "task": text, "requirement": requirement,
            "outcomes": {o: outcomes.get(o, 0) for o in OUTCOMES},
            "success_alone_percent": round(100 * outcomes.get("Success", 0) / len(entries), 1),
            "completed_percent": round(100 * (outcomes.get("Success", 0) + outcomes.get("With help", 0))
                                       / len(entries), 1),
            "seconds": _spread(times),
            "notes": [f"{code}: {data['tasks'][code][task_id]['notes']}" for code in codes
                      if data["tasks"][code][task_id]["notes"]],
        }
    result["ratings"] = {}
    for item_id, statement, label in RATING_ITEMS:
        values = [data["ratings"].get(code, {}).get(item_id) for code in codes]
        values = [v for v in values if v is not None]
        counts = Counter(values)
        result["ratings"][item_id] = {"statement": statement, "measures": label, **_spread(values),
                                      "distribution": {str(score): counts.get(score, 0) for score in range(1, 6)}}
    sus = {}
    for code in codes:
        answers = data["sus"].get(code, {})
        if len(answers) == len(SUS_ITEMS):
            sus[code] = sus_score([answers[item_id] for item_id, _ in SUS_ITEMS])
    scores = sorted(sus.values())
    result["sus"] = {"complete_questionnaires": len(scores), "incomplete": len(codes) - len(scores),
                     "scores": scores, **_spread(scores)}
    if scores:
        mean = statistics.mean(scores)
        result["sus"].update(mean=round(mean, 1), adjective_of_mean=sus_adjective(mean),
                             above_average_68=sum(s > SUS_AVERAGE for s in scores))
    themes = Counter(c["theme"] for c in data["comments"] if c["code"] in codes)
    result["comments"] = {theme: [c["comment"] for c in data["comments"] if c["code"] in codes and c["theme"] == theme]
                          for theme, _ in themes.most_common()}
    return result


def markdown(summary: dict) -> str:
    lines = ["# UAT results summary", "",
             "Combined results only. With few participants, medians, ranges and distributions are reported and the "
             "results are not generalised to all investors.", ""]
    for session in SESSION_TYPES:
        part = summary[session.lower()]
        lines += [f"## {session} round", ""]
        if not part["participants"]:
            lines += ["No participants yet.", ""]
            continue
        lines += [f"Participants: **{part['participants']}**.", ""]
        for item_id, entry in part["background"].items():
            lines.append(f"- {entry['question']} " + ", ".join(f"{k}: {v}" for k, v in entry["counts"].items()))
        lines += ["", "### Tasks", "", "| Task | Requirement | Success alone | With help | Not completed | "
                  "Median time (s) | Range (s) |", "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
        for task_id, t in part["tasks"].items():
            s = t["seconds"]
            lines.append(f"| {task_id} | {t['requirement']} | {t['outcomes']['Success']} | "
                         f"{t['outcomes']['With help']} | {t['outcomes']['Not completed']} | "
                         f"{s.get('median', '—')} | {s.get('min', '—')}–{s.get('max', '—')} |")
        lines += ["", "### Ratings (1 = strongly disagree, 5 = strongly agree)", "",
                  "| Item | Measures | n | Median | Range | 1 | 2 | 3 | 4 | 5 |",
                  "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for item_id, r in part["ratings"].items():
            d = r["distribution"]
            lines.append(f"| {item_id} | {r['measures']} | {r['n']} | {r.get('median', '—')} | "
                         f"{r.get('min', '—')}–{r.get('max', '—')} | {d['1']} | {d['2']} | {d['3']} | {d['4']} | "
                         f"{d['5']} |")
        sus = part["sus"]
        lines += ["", "### System Usability Scale", ""]
        if sus["complete_questionnaires"]:
            lines += [f"- Complete questionnaires: {sus['complete_questionnaires']} (incomplete: {sus['incomplete']}).",
                      f"- Scores: {', '.join(f'{s:g}' for s in sus['scores'])}.",
                      f"- Median {sus['median']:g}, mean {sus['mean']:g} ({sus['adjective_of_mean']}), "
                      f"range {sus['min']:g}–{sus['max']:g}.",
                      f"- {sus['above_average_68']} of {sus['complete_questionnaires']} above the published "
                      f"average of {SUS_AVERAGE:g}."]
        else:
            lines.append("No complete SUS questionnaires.")
        lines += ["", "### Comments by theme", ""]
        for theme, comments in part["comments"].items():
            lines.append(f"**{theme}** ({len(comments)})")
            lines += [f"- {c}" for c in comments] + [""]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    path = Path(argv[0]) if argv else PROJECT_ROOT / "data" / "uat" / "uat_results.xlsx"
    if not path.exists():
        print(f"{path} not found. Copy docs/uat/uat_results_template.xlsx there and fill it in first.")
        return 2
    try:
        data = load(path)
    except UATDataError as error:
        print(f"Please fix the spreadsheet: {error}")
        return 1
    summary = {session.lower(): summarise(data, session) for session in SESSION_TYPES}
    folder = PROJECT_ROOT / "reports" / "uat"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "uat_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    (folder / "uat_summary.md").write_text(markdown(summary), encoding="utf-8")
    print(f"Wrote {folder / 'uat_summary.md'} and uat_summary.json")
    for session in SESSION_TYPES:
        part = summary[session.lower()]
        if part["participants"] and part["sus"]["complete_questionnaires"]:
            print(f"{session}: {part['participants']} participants, SUS mean {part['sus']['mean']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
