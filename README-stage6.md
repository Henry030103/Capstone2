# Stage 6 — install and verify manually

This package was prepared specifically from the source and model metadata you uploaded on 17 November 2026. It explains the existing Stage 4 classifier; it does not retrain or repeat final evaluation. You can use it entirely through VS Code's editor and terminal without sending a Codex prompt.

## 1. Extract and stop the app

Extract this ZIP into `C:\Final Year Project\Stage6_Manual_Package` (a separate folder beside Capstone 2). If Windows creates an extra nested folder, move the contents so `Install-Stage6.ps1` is directly in that folder.

In VS Code, save existing editor changes. Turn off Intraday auto-refresh. In the terminal running Streamlit, press Ctrl+C. If a different/background process owns the server, identify it before stopping it; do not kill every Python process. Run verification while other project refresh/collection processes are stopped.

## 2. Install the source files

Open VS Code → Terminal → New Terminal. Choose PowerShell. Run:

```powershell
& 'C:\Final Year Project\Stage6_Manual_Package\Install-Stage6.ps1'
```

The installer checks that the two replacement files exactly match the uploaded versions, checks that new Stage 6 files do not already exist, and creates a timestamped backup before copying files. It does not change `data`, `models`, `app.py`, `dashboard.py`, or the Intraday code. It backs up `requirements.txt` but does not replace it.

If PowerShell blocks the script, use `PASTE_GUIDE.md` instead: it contains the complete source for each new file and the exact two integration edits. You can also copy only the listed new files manually after backing up the two existing files. Do not weaken machine-wide execution settings.

If the installer says an existing file differs, STOP: do not blindly overwrite it. Review the exact edits in PASTE_GUIDE.md against the current source, or send the current file for help.

## 3. Install the dependency

Run each block separately and stop if it reports an error:

```powershell
cd 'C:\Final Year Project\Capstone 2'
.\.venv\Scripts\python.exe -m pip install -r requirements-stage6.txt
```

This requests SHAP 0.54.1 and uses your existing requirements.txt as constraints, so the resolver cannot silently upgrade its pinned packages. If it cannot resolve compatible dependencies, send the error rather than removing the constraints or upgrading NumPy/scikit-learn yourself.

```powershell
.\.venv\Scripts\python.exe -m pip check
```

Expected: `No broken requirements found.` Windows Python 3.13 compatibility and loading your actual model must still be verified locally. The package's synthetic checks ran on Linux Python 3.12; that is not a substitute for your local checks.

## 4. Run focused tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_explanations.py tests/test_dashboard_prediction.py tests/test_dashboard_intraday.py -q
```

If `tests/test_dashboard_prediction.py` is absent, run the two known files first:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_explanations.py tests/test_dashboard_intraday.py -q
```

Use the actual results. Any fixture tests fit only tiny synthetic classifiers, not your research model. Existing tests that use mocked predictions without the new explanation_input/model_revision fields may show an explanation-unavailable message; do not weaken the validation checks to make a test pass.

## 5. Verify the real saved model and five stocks

With the app stopped:

```powershell
.\.venv\Scripts\python.exe -m src.verify_stage6
```

This reads the frozen original training partition and existing monitoring data. It does not download prices or access test labels to compute metrics. It computes explanation reconstruction for all five stocks and writes a new directory under `reports\stage6_<timestamp>\` containing:

- `verification.json`: per-stock status, actual dates, reconstruction, protected-file comparison.
- `background-provenance.json`: source hashes, exact sampled row IDs and values, transformed names and means, package versions.
- `environment-freeze.txt`: the environment used for this run.

Expected summary: `status: passed`, all five stocks passed, and `protected_files.unchanged: true`. Historical predictions may still pass reconstruction; their old dates must remain visible. A passed verification does not mean predictions are current or accurate.

If this command reports incomplete, send verification.json and the terminal error. Do not edit it to passed. Source/model changes or concurrent monitoring updates need investigation.

## 6. Pin and document the successful environment

After pip check and the tests/real-model checks succeed:

```powershell
.\.venv\Scripts\python.exe -m pip freeze | Set-Content -Encoding utf8 requirements.txt
```

The installer saved the previous requirements.txt in its timestamped backup. The new freeze records the versions actually verified on your machine. For manual installation, back up requirements.txt before running this step.

Append the short README and roadmap snippets at the end of this guide. Complete docs/stage6-results.md with actual local evidence and any limitations; the provided file deliberately starts as pending.

## 7. Start the app and inspect

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

Open http://127.0.0.1:8501 and keep the terminal running. Under the daily prediction, open **Why this prediction?**.

Check:
1. The stock, input date, target date and model version match the prediction above it.
2. Green means a positive push toward Bullish; red means a push toward Bearish. Neither guarantees the final direction.
3. Bars are in log-odds; original values use percentages, RSI points or USD as appropriate.
4. Switch all five stocks. Check historical/outdated messages, hover, and narrow layout.
5. Open Intraday, enable eligible auto-refresh, then Pause. Confirm the daily prediction/explanation dates and model version do not change due to intraday refresh. This is a manual behavior check; measuring execution counts would require additional instrumentation.
6. Model information still shows the original weak research-performance figures.

Stage 6 is complete only after the actual-model checks and application checks have passed and outstanding limitations are documented. No upload or deployment is included.

## README snippet

```markdown
### Daily prediction explanations (Stage 6)

Open “Why this prediction?” beneath the daily prediction to inspect SHAP contributions toward Bullish/Bearish. These explain the fixed model's output in log-odds, not causes of price movement or probability percentage-point changes. The original training partition supplies the reference background; intraday prices are not model inputs.

Install with `.venv\Scripts\python.exe -m pip install -r requirements-stage6.txt`.
Verify with `.venv\Scripts\python.exe -m src.verify_stage6`.
Read `docs/stage6-methodology.md` and `docs/stage6-results.md` for provenance, checks and limitations.
```

## Roadmap snippet

```markdown
- Stage 6: saved-model SHAP explanation code added. Local model/application verification pending; record completion only after the checks pass.
```

## Rollback

Stop Streamlit. Restore src/prediction.py and src/dashboard_prediction.py from the timestamped stage6-backup folder. Leave the new modules unused; they do not run without the integration call. Do not alter data or models. The old requirements.txt is in the same backup if dependency investigation is needed.
