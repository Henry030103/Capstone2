# StockInsight poster text

## Project Description (about 150 words, limit 200)

StockInsight is an explainable decision-support web application that helps investors judge how far to trust a market signal, instead of telling them what to buy or sell. It monitors about 5,900 US and 1,060 Bursa Malaysia stocks using validated daily prices from Yahoo Finance. A Logistic Regression model, trained with time-ordered splits and purged boundaries, forecasts the next-day Bullish or Bearish direction. A volatility-based risk outlook predicts next-month risk and was correct for 67 of 100 stocks it had never seen. Every forecast is explained with SHAP, shown with a reliability label, and saved before the target day in an append-only signal history, so its real track record is visible. A grounded AI assistant answers only from page facts and refuses investment advice. Optional sign-in adds a watchlist and personal desk. The app is deployed on Streamlit Cloud. Direction accuracy is only slightly above chance, and the page says so openly.

## Diagram labels
Data -> Intelligence -> Dashboard -> User (see system-architecture.svg)
