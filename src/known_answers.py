"""Stage 10: write a spreadsheet that recalculates the ten features with ordinary Excel formulas.

    python -m src.known_answers            # AAPL -> reports/stage10/known_answers_AAPL.xlsx
    python -m src.known_answers MY.1155

The sheet holds the stock's latest uninterrupted saved history. Columns F-W recalculate every
feature with Excel formulas (AVERAGE, STDEV.P, Wilder's recursive averages, recursive EMAs).
Columns Y-AH hold the dashboard's own values, and AJ-AS the absolute differences; row 2 shows
the largest difference for each feature. Open the file in Excel to see the formulas evaluated.
The file is read-only evidence: nothing in the dashboard reads it.
"""

import math
import sys

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter as col

from config.datasets import PROJECT_ROOT
from src import market_data, storage

FEATURES = ["return_1d", "price_range", "volume_change", "sma5_distance", "sma20_distance",
            "momentum_5d", "volatility_10d", "rsi14", "macd", "bb_position"]
FORMULA_COLUMNS = {"return_1d": "F", "price_range": "G", "volume_change": "H", "sma5_distance": "K",
                   "sma20_distance": "L", "momentum_5d": "M", "volatility_10d": "N", "rsi14": "S",
                   "macd": "V", "bb_position": "W"}
FIRST = 4   # first data row (row 2: largest differences, row 3: headings)


def _formulas(r: int, i: int) -> dict[str, str]:
    """Excel formulas for data row r, which is history position i (0-based)."""
    p = r - 1
    f = {"G": f"=(B{r}-C{r})/D{r}", "T": f"=D{r}" if i == 0 else f"=2/13*D{r}+(1-2/13)*T{p}",
         "U": f"=D{r}" if i == 0 else f"=2/27*D{r}+(1-2/27)*U{p}"}
    if i >= 1:
        f.update(F=f"=D{r}/D{p}-1", H=f'=IF(E{p}=0,"",E{r}/E{p}-1)',
                 O=f"=MAX(D{r}-D{p},0)", P=f"=MAX(D{p}-D{r},0)")
    if i >= 4:
        f.update(I=f"=AVERAGE(D{r-4}:D{r})", K=f"=(D{r}-I{r})/I{r}")
    if i >= 5:
        f["M"] = f"=D{r}/D{r-5}-1"
    if i >= 10:
        f["N"] = f"=_xlfn.STDEV.P(F{r-9}:F{r})"
    if i >= 19:
        f.update(J=f"=AVERAGE(D{r-19}:D{r})", L=f"=(D{r}-J{r})/J{r}", X=f"=_xlfn.STDEV.P(D{r-19}:D{r})",
                 W=f'=IF(X{r}=0,"",(D{r}-(J{r}-2*X{r}))/(4*X{r}))')
    if i == 14:
        f.update(Q=f"=AVERAGE(O{r-13}:O{r})", R=f"=AVERAGE(P{r-13}:P{r})")
    elif i > 14:
        f.update(Q=f"=(13*Q{p}+O{r})/14", R=f"=(13*R{p}+P{r})/14")
    if i >= 14:
        f["S"] = f"=IF(R{r}=0,IF(Q{r}=0,50,100),IF(Q{r}=0,0,100-100/(1+Q{r}/R{r})))"
    if i >= 25:
        f["V"] = f"=T{r}-U{r}"
    return f


def build(ticker: str = "AAPL"):
    clean, _ = storage.load_monitoring(ticker)
    computed = market_data.compute_features(clean, ticker)
    history = computed.loc[computed["SegmentId"] == computed["SegmentId"].max()].reset_index(drop=True)
    book = Workbook()
    sheet = book.active
    sheet.title = "Known answers"
    headings = {"A": "Date", "B": "High", "C": "Low", "D": "Adjusted close", "E": "Volume",
                "F": "return_1d", "G": "price_range", "H": "volume_change", "I": "SMA5", "J": "SMA20",
                "K": "sma5_distance", "L": "sma20_distance", "M": "momentum_5d", "N": "volatility_10d",
                "O": "Gain", "P": "Loss", "Q": "Wilder avg gain", "R": "Wilder avg loss", "S": "rsi14",
                "T": "EMA12", "U": "EMA26", "V": "macd", "W": "bb_position", "X": "20-day st. dev."}
    for offset, name in enumerate(FEATURES):
        headings[col(25 + offset)] = f"Dashboard {name}"
        headings[col(36 + offset)] = f"|Difference| {name}"
    sheet["A1"] = (f"{ticker}: the ten features recalculated with Excel formulas (F–W) beside the dashboard's "
                   "values (Y–AH). Row 2 shows the largest absolute difference for each feature.")
    sheet["A1"].font = Font(bold=True)
    for letter, text in headings.items():
        sheet[f"{letter}3"] = text
        sheet[f"{letter}3"].font = Font(bold=True)
    last = FIRST + len(history) - 1
    for i, row in history.iterrows():
        r = FIRST + i
        sheet[f"A{r}"] = row["Date"].date()
        for letter, column in zip("BCDE", ("High", "Low", "Close", "Volume")):
            sheet[f"{letter}{r}"] = float(row[column])
        for letter, formula in _formulas(r, i).items():
            sheet[f"{letter}{r}"] = formula
        for offset, name in enumerate(FEATURES):
            value = row[name]
            if value is not None and math.isfinite(value):
                sheet[f"{col(25 + offset)}{r}"] = float(value)
                sheet[f"{col(36 + offset)}{r}"] = (f'=IF(OR({FORMULA_COLUMNS[name]}{r}="",{col(25 + offset)}{r}=""),"",'
                                                    f'ABS({FORMULA_COLUMNS[name]}{r}-{col(25 + offset)}{r}))')
    for offset in range(len(FEATURES)):
        letter = col(36 + offset)
        sheet[f"{letter}2"] = f"=MAX({letter}{FIRST}:{letter}{last})"
        sheet[f"{letter}2"].font = Font(bold=True)
    sheet.freeze_panes = f"B{FIRST}"
    folder = PROJECT_ROOT / "reports" / "stage10"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"known_answers_{ticker.replace('.', '_')}.xlsx"
    book.save(path)
    return path, len(history)


if __name__ == "__main__":
    output, rows = build(sys.argv[1] if len(sys.argv) > 1 else "AAPL")
    print(f"Wrote {output} ({rows} sessions)")
