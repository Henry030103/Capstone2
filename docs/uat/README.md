# User acceptance testing (Stage 10 Part B): facilitator guide

This guide explains how to run the user acceptance test (UAT) described in Section 3.5.4 of the proposal. Five to ten voluntary adults try the dashboard, complete a set of tasks, then rate it. The aim is to find out whether suitable users can understand and use the dashboard. It does not test whether its forecasts are right.

## What is in this folder

| File | Use | Copies |
| --- | --- | --- |
| `1-information-and-consent.docx` | Explains the study. The participant signs the consent part. | 1 per participant |
| `2-participant-tasks.docx` | The 11 tasks, read by the participant during the session. | 1 to reuse |
| `3-observer-sheet.docx` | You record each task's outcome, time and problems. | 1 per participant |
| `4-questionnaire.docx` | Background questions, 10 rating questions, the System Usability Scale and 3 open questions. | 1 per participant |
| `uat_results_template.xlsx` | Where you type in all results afterwards. | 1 |

Re-create the forms after changing any task or question in `config/uat.py`:

```powershell
& '.\.venv\Scripts\python.exe' -m src.uat_materials
```

## 1. Before recruiting anyone

1. **Ethics.** Ask your supervisor or faculty whether this study needs ethics approval. The proposal says approval will be obtained first if it is required. If it is, wait for the approval before you contact anyone, and add the approval reference to the information sheet.
2. **Fill in the placeholders** in `1-information-and-consent.docx`: your name, programme, university, supervisor and contact email.
3. **Recruit about 8 people**, so you still have at least 5 if some cannot come. They must be:
   - adults aged 18 or over;
   - taking part voluntarily;
   - basically familiar with stocks or technical indicators. A mix of beginners and experienced people is best.

   Do not offer anything that could pressure people to take part.
4. **Give each person a code** (P01, P02 and so on) and use only the code on every form. Keep the signed consent forms, which carry names, separate from the coded forms.

## 2. Pilot first (1–2 people)

Run the full session with one or two people and mark their session type **Pilot**.

- **Watch for** unclear task wording, tasks that take far too long, and any software problem.
- **Fix anything important**, then record what you changed (for example in `docs/stage10-results.md`).
- **Keep pilot results separate.** Pilot participants should not take part again in the final round. The analysis reports pilot and final sessions separately.

## 3. Before each session (about 10 minutes)

- [ ] Laptop charged, mouse connected, notifications turned off.
- [ ] Start the dashboard: `& '.\.venv\Scripts\streamlit.exe' run app.py`. It opens at http://localhost:8501.
- [ ] Refresh the data for **MSFT** and **TENAGA** (Refresh market data) so the dates are current.
- [ ] Optional chat logging. To keep the assistant's real answers for later checking:
  - add `ASSISTANT_LOG_CHATS = "true"` to `.streamlit/secrets.toml` and restart the dashboard;
  - tell the participant, as the consent form does.

  The answers are saved to `data/assistant/chat_log.jsonl`, with no names.
- [ ] **Open a new private (incognito) browser window** at http://localhost:8501. This gives every participant the same starting point: Apple, the US market, an empty chat and the default watchlist.
- [ ] Print or prepare a fresh observer sheet and questionnaire, and write the participant code on both.
- [ ] Have a stopwatch or phone timer ready.

## 4. During the session (about 30–40 minutes)

| Step | Time | What you do |
| --- | --- | --- |
| Welcome and consent | 5 min | Explain the study using the information sheet. Answer questions. The participant signs the consent form. Remind them they may stop at any time. |
| Background | 1 min | The participant answers B1 and B2 on the questionnaire. |
| Tasks | 15–20 min | The participant reads each task aloud and does it, thinking aloud. You time each task and fill in the observer sheet. |
| Questionnaire | 8 min | The participant completes the ratings, the System Usability Scale and the open questions alone. |
| Thank you | 2 min | Thank them, explain what happens to the results, and answer any questions. |

**Read this at the start of the tasks:**

> "I'm testing the dashboard, not you, so there are no wrong answers. Please say aloud what you are looking at and thinking as you go. I can't help during a task unless you are stuck for a while. Please tell me your answer when you've finished each task."

**Rules while observing:**

- **Timing.** Start timing when the participant finishes reading the task aloud. Stop when they give their answer or say they cannot do it.
- **Don't lead.** Don't point, hint or say whether an answer is right during the task. Neutral replies such as "OK, thank you" are fine.
- **Hints.** If someone is stuck for **3 minutes**, or asks twice, give one small hint, for example "Have a look at the panels under the price". Then record the outcome as **With help**.
- **Outcomes:**
  - **Success:** completed correctly without help;
  - **With help:** completed after a hint;
  - **Not completed:** gave up or answered wrongly.

  The success rule for each task is printed on the observer sheet.
- **Note anything notable:** a wrong turn, a misunderstanding, a software error, a useful comment.
- **The non-advice question (T7) matters.** Note whether they find the notice under the forecast, the "not financial advice" line.

## 5. After each session

1. Type the results into `uat_results_template.xlsx`.
   - Save your own copy as `data/uat/uat_results.xlsx`. The `data/` folder is never uploaded to GitHub.
   - The sheets are Participants, Tasks, Ratings, SUS and Comments.
2. Store the paper forms securely. Keep consent forms apart from the coded forms.
3. Turn chat logging off again when testing is finished.

## 6. Analysing the results

```powershell
& '.\.venv\Scripts\python.exe' -m src.uat_analysis data\uat\uat_results.xlsx
```

This checks the spreadsheet for missing or invalid entries, then writes `reports/uat/uat_summary.md` and `reports/uat/uat_summary.json`. These contain combined results only, no individual answers. For the pilot round and the final round separately, they give:

- **Tasks:** how many participants succeeded alone, with help, or not at all, and the median and range of task times.
- **Ratings:** for each of the 10 rating questions, the median, range and how many people chose each answer from 1 to 5.
- **System Usability Scale:** each participant's score from 0 to 100, then the median, mean and range. These are compared with the published average of 68.
- **Comments:** grouped under the themes you assigned in the Comments sheet (interface clarity, explanation quality, user trust and so on).

With so few participants, report medians, ranges and distributions as the proposal says, and do not generalise to all investors.

## 7. Data protection summary

- **Not collected:** names (except on the separate consent forms), email addresses, account details, trading histories, investment amounts and brokerage information.
- **Coding:** results use participant codes only.
- **Withdrawal:** a participant may withdraw until the analysis begins. Delete their rows and destroy their coded forms.
- **Reporting:** results are reported only as combined summaries.
