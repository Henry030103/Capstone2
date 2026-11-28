"""Stage 10 Part B: write the printable UAT forms and the results spreadsheet from config/uat.py.

    python -m src.uat_materials            # writes docs/uat/*.docx and docs/uat/uat_results_template.xlsx

Placeholders in square brackets ([Your name] ...) are for the researcher to fill in before printing.
"""

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ROW_HEIGHT_RULE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from config.datasets import PROJECT_ROOT
from config.uat import (BACKGROUND, COMMENT_THEMES, LIKERT, OPEN_QUESTIONS, OUTCOMES, RATING_ITEMS, SESSION_TYPES,
                        STUDY_TITLE, SUS_ITEMS, TASK_TIME_LIMIT_SECONDS, TASKS)

FOLDER = PROJECT_ROOT / "docs" / "uat"
BOX = "☐"
MAX_PARTICIPANTS = 12


# --------------------------------------------------------------------------- Word helpers

def _document(landscape: bool = False) -> Document:
    document = Document()
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    section = document.sections[0]
    if landscape:
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = section.page_height, section.page_width
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, side, Cm(1.8))
    return document


def _code_line(document: Document, extra: str = "") -> None:
    paragraph = document.add_paragraph()
    paragraph.add_run("Participant code: ").bold = True
    paragraph.add_run("P____" + ("      " + extra if extra else ""))


def _table(document: Document, header: list[str], rows: list[list[str]], widths: list[float]):
    table = document.add_table(rows=1, cols=len(header))
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, header):
        cell.text = ""
        cell.paragraphs[0].add_run(text).bold = True
    for values in rows:
        cells = table.add_row().cells
        for cell, text in zip(cells, values):
            cell.text = text
    for row in table.rows:
        for cell, width in zip(row.cells, widths):
            cell.width = Cm(width)
    return table


def _writing_box(document: Document, lines: int, width_cm: float, line_height_cm: float = 0.8) -> None:
    """Ruled writing space that never wraps: a one-column table with fixed-height rows."""
    table = document.add_table(rows=lines, cols=1)
    table.style = "Table Grid"
    for row in table.rows:
        row.height = Cm(line_height_cm)
        row.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
        row.cells[0].width = Cm(width_cm)


def _bullets(document: Document, items: list[str]) -> None:
    for item in items:
        document.add_paragraph(item, style="List Bullet")


# --------------------------------------------------------------------------- 1. information and consent

def information_and_consent() -> Document:
    d = _document()
    d.styles["Normal"].font.size = Pt(10.5)        # the information sheet fits on one page
    d.add_heading("Participant information sheet", level=1)
    d.add_paragraph(STUDY_TITLE).runs[0].italic = True
    d.add_paragraph("Researcher: [Your name], [Programme], [University]. Supervisor: [Supervisor's name]. "
                    "Contact: [your university email]. Ethics reference: [reference, if required].")
    sections = [
        ("What is this study?",
         ["I am building a stock-market dashboard for my final-year project. It shows prices, a risk level, a "
          "next-day direction forecast with an explanation, and an AI assistant that answers questions about "
          "what is shown.",
          "This test checks whether people can understand and use the dashboard. It tests the dashboard, "
          "not you."]),
        ("What will I do?",
         ["Use the dashboard on my laptop for about 15–20 minutes and complete 11 short tasks, saying aloud what "
          "you are thinking.",
          "Fill in a short questionnaire (about 8 minutes). The whole session takes about 30–40 minutes."]),
        ("Do I have to take part?",
         ["No. Taking part is voluntary. You can stop at any time without giving a reason, and you can ask for "
          "your answers to be removed until the analysis begins.",
          "No risks beyond normal computer use are expected. You do not need any money, account or personal "
          "information to take part."]),
        ("What information is collected?",
         ["Your experience with stocks and technical indicators, whether you completed each task, how long it "
          "took, notes on any difficulties, your ratings and your written comments.",
          "Your forms carry a participant code (for example P03), not your name. Only this consent form has "
          "your name, and it is stored separately.",
          "I will NOT collect your email address, account details, trading history, investment amounts or "
          "brokerage information.",
          "If you agree below, the questions you type to the dashboard's assistant and its answers are saved "
          "without your name, so I can check the assistant's answers.",
          "The assistant uses Google's Gemini service (free tier). Your questions are sent to Google, which may use "
          "them to improve its products, and they may be read by Google's reviewers without your account details. "
          "Please do not type any personal information into the assistant."]),
        ("How will the results be used?",
         ["Only combined results (for example '7 of 8 participants completed this task') appear in my "
          "final-year report. No one can be identified from them.",
          "Forms and results are stored securely and deleted after the project has been marked."]),
        ("Is the dashboard giving financial advice?",
         ["No. It shows decision-support information only. Its forecasts are model estimates that are often "
          "wrong, and nothing in this study is a recommendation to buy or sell anything."]),
    ]
    for title, paragraphs in sections:
        d.add_heading(title, level=2)
        _bullets(d, paragraphs)
    d.add_heading("Consent form", level=1).paragraph_format.page_break_before = True
    d.add_paragraph(STUDY_TITLE).runs[0].italic = True
    d.add_paragraph("Please tick each box you agree with.")
    statements = [
        "I have read the information sheet and had the chance to ask questions.",
        "I am 18 years old or over.",
        "I understand that taking part is voluntary and that I can stop at any time, and ask for my answers to be "
        "removed until the analysis begins, without giving a reason.",
        "I understand that no names, contact details, account details, trading history or investment amounts "
        "will be collected on the study forms.",
        "I agree that my anonymous answers may be included in combined results in the researcher's final-year "
        "report.",
        "I understand that the dashboard gives decision-support information only, not financial advice.",
        "I understand that questions I type to the assistant are sent to Google's Gemini service, and I will not "
        "type personal information into it.",
        "(Optional) I agree that my questions to the dashboard's assistant and its answers may be saved without "
        "my name.",
    ]
    for statement in statements:
        d.add_paragraph(f"{BOX}  {statement}")
    d.add_paragraph()
    for label in ("Participant's name", "Signature", "Date", "Researcher's signature"):
        d.add_paragraph(f"{label}: ______________________________________________")
    note = d.add_paragraph("Researcher use only: participant code P____ (keep this form separate from the coded "
                           "forms).")
    note.runs[0].italic = True
    return d


# --------------------------------------------------------------------------- 2. participant tasks

def participant_tasks() -> Document:
    d = _document()
    d.add_heading("Dashboard tasks", level=1)
    d.add_paragraph("Please read each task aloud, then do it on the dashboard while saying what you are looking "
                    "at and thinking. Tell the researcher your answer when you have finished. There are no wrong "
                    "answers: this tests the dashboard, not you.")
    for task_id, text, _, _ in TASKS:
        paragraph = d.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(14)
        paragraph.add_run(f"{task_id}.  ").bold = True
        run = paragraph.add_run(text)
        run.font.size = Pt(13)
    return d


# --------------------------------------------------------------------------- 3. observer sheet

def observer_sheet() -> Document:
    d = _document(landscape=True)
    d.add_heading("Observer sheet", level=1)
    paragraph = d.add_paragraph()
    paragraph.add_run("Participant code: ").bold = True
    paragraph.add_run("P____      ")
    paragraph.add_run("Date: ").bold = True
    paragraph.add_run("__________      ")
    paragraph.add_run("Session: ").bold = True
    paragraph.add_run(f"{BOX} Pilot   {BOX} Final      ")
    paragraph.add_run("Start time: ").bold = True
    paragraph.add_run("______")
    d.add_paragraph(f"Outcome: S = Success (no help) · H = With help (hint after {TASK_TIME_LIMIT_SECONDS // 60} "
                    "minutes or a second request) · N = Not completed. Time from finishing reading the task to "
                    "the answer, in seconds.").runs[0].font.size = Pt(9)
    rows = [[task_id, text, rule, "S   H   N", "", ""] for task_id, text, rule, _ in TASKS]
    table = _table(d, ["Task", "Task", "Counts as success", "Outcome", "Time (s)", "Errors, wrong turns, comments"],
                   rows, [1.2, 6.0, 6.5, 1.8, 1.5, 8.0])
    for row in table.rows[1:]:
        for cell in row.cells:
            for p in cell.paragraphs:
                for run in p.runs:
                    run.font.size = Pt(8.5)
    d.add_paragraph("General observations (navigation, misunderstandings, software problems, notable quotes):")
    _writing_box(d, 3, 25.0, 0.75)
    return d


# --------------------------------------------------------------------------- 4. questionnaire

def _scale_table(d: Document, items, first_header: str) -> None:
    header = [first_header] + [f"{index}\n{label}" for index, label in enumerate(LIKERT, start=1)]
    rows = [[f"{item_id}. {text}"] + [BOX] * 5 for item_id, text, *_ in items]
    table = _table(d, header, rows, [8.6, 1.7, 1.6, 1.6, 1.6, 1.7])
    for row in table.rows:
        for cell in row.cells[1:]:
            for p in cell.paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for cell in row.cells:
            for p in cell.paragraphs:
                for run in p.runs:
                    run.font.size = Pt(9.5)


def questionnaire() -> Document:
    d = _document()
    d.add_heading("Questionnaire", level=1)
    _code_line(d)
    d.add_heading("Part A — About you", level=2)
    for item_id, question, options in BACKGROUND:
        d.add_paragraph(f"{item_id}. {question}")
        d.add_paragraph("     " + "     ".join(f"{BOX} {option}" for option in options))
    d.add_heading("Part B — The dashboard", level=2)
    d.add_paragraph("Tick one box for each statement.")
    _scale_table(d, RATING_ITEMS, "Statement")
    d.add_heading("Part C — Overall ease of use", level=2).paragraph_format.page_break_before = True
    d.add_paragraph("Tick one box for each statement, even if you are unsure. Answer quickly with your first "
                    "reaction.")
    _scale_table(d, SUS_ITEMS, "Statement")
    d.add_heading("Part D — Your comments", level=2)
    for item_id, question in OPEN_QUESTIONS:
        d.add_paragraph(f"{item_id}. {question}")
        _writing_box(d, 3, 17.0, 0.75)
    d.add_paragraph("Thank you for taking part.").runs[0].bold = True
    return d


# --------------------------------------------------------------------------- results spreadsheet

HEADER = Font(bold=True, color="FFFFFF")
FILL = PatternFill("solid", fgColor="1F4E79")


def _sheet(book, title: str, header: list[str], widths: list[int]):
    sheet = book.create_sheet(title)
    sheet.append(header)
    for cell in sheet[1]:
        cell.font, cell.fill = HEADER, FILL
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[sheet.cell(1, index).column_letter].width = width
    sheet.freeze_panes = "B2"
    return sheet


def _choices(sheet, values, cell_range: str) -> None:
    validation = DataValidation(type="list", formula1='"' + ",".join(values) + '"', allow_blank=True)
    validation.error, validation.errorTitle = "Please choose a value from the list.", "Invalid entry"
    sheet.add_data_validation(validation)
    validation.add(cell_range)


def results_template() -> Workbook:
    book = Workbook()
    readme = book.active
    readme.title = "Read me"
    lines = [
        "UAT results: one row per participant (or per participant and task/question).",
        "Save your own copy as data/uat/uat_results.xlsx (never uploaded to GitHub), then run:",
        "    .venv\\Scripts\\python.exe -m src.uat_analysis data\\uat\\uat_results.xlsx",
        "",
        "Participants: fill Session type (Pilot or Final) for every code you use; codes left blank are ignored.",
        "Tasks: Outcome = Success / With help / Not completed; Seconds = time to answer.",
        "Ratings and SUS: 1 = Strongly disagree ... 5 = Strongly agree. Hover over a heading to see its statement.",
        "Comments: copy each written answer; choose a Theme to group it.",
        "Use participant codes only. Never type names here.",
    ]
    for line in lines:
        readme.append([line])
    readme.column_dimensions["A"].width = 110
    codes = [f"P{number:02d}" for number in range(1, MAX_PARTICIPANTS + 1)]
    last = MAX_PARTICIPANTS + 1

    sheet = _sheet(book, "Participants", ["Code", "Session type", "Date", "B1", "B2", "Notes"],
                   [8, 14, 12, 18, 22, 50])
    for code in codes:
        sheet.append([code])
    _choices(sheet, SESSION_TYPES, f"B2:B{last}")
    _choices(sheet, BACKGROUND[0][2], f"D2:D{last}")
    _choices(sheet, BACKGROUND[1][2], f"E2:E{last}")
    sheet["D1"].comment = Comment(BACKGROUND[0][1], "UAT")
    sheet["E1"].comment = Comment(BACKGROUND[1][1], "UAT")

    sheet = _sheet(book, "Tasks", ["Code", "Task", "Outcome", "Seconds", "Notes"], [8, 8, 16, 10, 60])
    for code in codes:
        for task_id, *_ in TASKS:
            sheet.append([code, task_id])
    _choices(sheet, OUTCOMES, f"C2:C{len(codes) * len(TASKS) + 1}")

    for title, items in (("Ratings", RATING_ITEMS), ("SUS", SUS_ITEMS)):
        sheet = _sheet(book, title, ["Code"] + [item[0] for item in items], [8] + [6] * len(items))
        for code in codes:
            sheet.append([code])
        for column, item in enumerate(items, start=2):
            sheet.cell(1, column).comment = Comment(item[1], "UAT")
        validation = DataValidation(type="whole", operator="between", formula1="1", formula2="5", allow_blank=True)
        validation.error = "Enter a whole number from 1 to 5."
        sheet.add_data_validation(validation)
        validation.add(f"B2:{sheet.cell(1, len(items) + 1).column_letter}{last}")

    sheet = _sheet(book, "Comments", ["Code", "Question", "Comment", "Theme"], [8, 10, 90, 20])
    for code in codes:
        for question_id, _ in OPEN_QUESTIONS:
            sheet.append([code, question_id])
    _choices(sheet, COMMENT_THEMES, f"D2:D{len(codes) * len(OPEN_QUESTIONS) + 1}")
    return book


def main() -> int:
    FOLDER.mkdir(parents=True, exist_ok=True)
    outputs = {
        "1-information-and-consent.docx": information_and_consent(),
        "2-participant-tasks.docx": participant_tasks(),
        "3-observer-sheet.docx": observer_sheet(),
        "4-questionnaire.docx": questionnaire(),
    }
    for name, document in outputs.items():
        document.save(FOLDER / name)
        print("wrote", FOLDER / name)
    results_template().save(FOLDER / "uat_results_template.xlsx")
    print("wrote", FOLDER / "uat_results_template.xlsx")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
