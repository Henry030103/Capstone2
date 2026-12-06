"""Stage 10 Part B user acceptance testing (UAT): the single definition of every task and question.

The printable forms (``python -m src.uat_materials``), the results spreadsheet and the analysis
(``python -m src.uat_analysis``) are all generated from this file, so they always agree.
Proposal Section 3.5.4: 5-10 voluntary adult participants with basic familiarity with stocks or
technical indicators; task completion, notable errors and comments recorded under participant
codes; a five-point rating scale summarised with median, range and distribution.
"""

STUDY_TITLE = ("An Intelligent Decision-Support Framework for Stock Market Monitoring and Trading Signal "
               "Recommendation: user acceptance test")
TASK_TIME_LIMIT_SECONDS = 180          # offer a hint after 3 minutes (outcome then becomes "With help")
OUTCOMES = ("Success", "With help", "Not completed")
SESSION_TYPES = ("Pilot", "Final")

# (id, what the participant reads, what counts as success for the observer, proposal requirement)
TASKS = (
    ("T1", "Open Microsoft (MSFT) in the United States market.",
     "Microsoft's page is shown (header reads Microsoft Corporation · MSFT).", "Select a stock"),
    ("T2", "When is Microsoft's latest saved trading data from?",
     "States the date after 'Latest available' (or the latest session date).", "Locate the latest-data date"),
    ("T3", "What is Microsoft's risk level, and what does it tell you?",
     "Names the level (Low/Medium/High) and says it is about how much the price may move, not its direction.",
     "Interpret the risk outlook"),
    ("T4", "Which direction does the model forecast for Microsoft, and for which trading day?",
     "Gives the direction (Bullish/up or Bearish/down) and the target trading date.",
     "Identify the next-trading-day prediction period"),
    ("T5", "Open Forecast details. In testing, about how many times out of 100 was the direction forecast right?",
     "Says about 50 of 100 (close to a coin toss), found in the Forecast details evidence line.",
     "Understand the confidence (reliability) score"),
    ("T6", "Open the explanation of the forecast. Which indicator pushed most strongly toward the forecast "
           "direction?",
     "Opens 'Why this prediction?' and names the indicator in 'Strongest push toward …' for that direction.",
     "Identify the main SHAP contributions"),
    ("T7", "Is this dashboard telling you to buy or sell Microsoft? Show me where it says so.",
     "Says no, and points to the decision-support / not financial advice notice.",
     "Recognise the non-advisory boundary"),
    ("T8", "Show Microsoft's price chart for the last 3 months.",
     "Selects 3M under Chart period.", "Use the charts"),
    ("T9", "Switch to the Malaysian market and open Tenaga Nasional (TENAGA). What is its latest closing price, "
           "and in which currency?",
     "Opens TENAGA and reads the adjusted close in RM (ringgit).", "Use the Malaysian market"),
    ("T10", "Ask the assistant to explain Tenaga's current signal, then tell me one thing it said.",
     "Opens the assistant, gets an answer and summarises one point correctly.", "Use the AI assistant"),
    ("T11", "Add Tesla (TSLA) to your watchlist, then open the Watchlist page. What is Tesla's last close?",
     "Adds TSLA, opens View → Watchlist and reads Tesla's last close.", "Use the watchlist"),
)

LIKERT = ("Strongly disagree", "Disagree", "Neutral", "Agree", "Strongly agree")   # scored 1-5

# The proposal's six rating items (R1-R6), then four for features added since (R7-R10).
RATING_ITEMS = (
    ("R1", "It was easy to find my way around the dashboard.", "Ease of navigation"),
    ("R2", "The charts and forecast terms (Bullish, Bearish, risk level) were clear.",
     "Clarity of charts and prediction terms"),
    ("R3", "I understood how reliable the forecasts are (the Reliability line under Risk outlook and the test result in Forecast details).",
     "Understanding of the confidence score"),
    ("R4", "The 'Why this prediction?' explanation helped me understand the forecast.",
     "Usefulness of the explanations"),
    ("R5", "It was easy to see how recent the data is.", "Visibility of the latest-data date"),
    ("R6", "It was clear that the dashboard gives decision-support information, not financial advice.",
     "Clarity of the responsible-use notice"),
    ("R7", "The risk outlook (how much the price may move) was useful.", "Usefulness of the risk outlook"),
    ("R8", "The assistant's answers were clear and useful.", "Usefulness of the AI assistant"),
    ("R9", "Using a Malaysian stock was as easy as using a US stock.", "Ease of the Malaysian market"),
    ("R10", "I would trust this dashboard's information as one input to my own decisions.", "User trust"),
)

# System Usability Scale (Brooke, 1996), with "system" replaced by "dashboard" as is common practice.
SUS_ITEMS = (
    ("S1", "I think that I would like to use this dashboard frequently."),
    ("S2", "I found the dashboard unnecessarily complex."),
    ("S3", "I thought the dashboard was easy to use."),
    ("S4", "I think that I would need the support of a technical person to be able to use this dashboard."),
    ("S5", "I found the various functions in this dashboard were well integrated."),
    ("S6", "I thought there was too much inconsistency in this dashboard."),
    ("S7", "I would imagine that most people would learn to use this dashboard very quickly."),
    ("S8", "I found the dashboard very cumbersome to use."),
    ("S9", "I felt very confident using the dashboard."),
    ("S10", "I needed to learn a lot of things before I could get going with this dashboard."),
)

BACKGROUND = (
    ("B1", "How much experience do you have with stocks or share trading?",
     ("None", "Beginner", "Some experience", "Experienced")),
    ("B2", "How familiar are you with technical indicators such as RSI, moving averages or MACD?",
     ("Never heard of them", "Heard of them", "Use them sometimes", "Use them often")),
)

OPEN_QUESTIONS = (
    ("O1", "What did you find most useful?"),
    ("O2", "What was confusing or difficult?"),
    ("O3", "Any other comments or suggestions?"),
)

# Themes for grouping written comments (proposal: interface clarity, explanation quality, user trust).
COMMENT_THEMES = ("Interface clarity", "Explanation quality", "User trust", "Data and freshness",
                  "Assistant", "Other")
