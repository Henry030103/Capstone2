"""The Watchlist risk summary: counts, plain sentences and escaped, readable HTML."""
from src import watchlist_summary as ws


def entries(*items):
    return [(label, level, move) for label, level, move in items]


def test_counts_levels_and_names_the_most_volatile_stock():
    result = ws.summarise(entries(("AAPL", "Low", 1.3), ("MSFT", "Low", 1.1), ("GOOGL", "Low", 1.6),
                                  ("AMZN", "Medium", 2.1), ("NVDA", "High", 3.8)))
    assert result["counts"] == {"Low": 3, "Medium": 1, "High": 1}
    assert result["total"] == 5 and result["left_out"] == 0
    assert result["sentence"] == ("Most of your stocks are on the calmer side. "
                                  "The most volatile is NVDA (High, about 3.8% a day).")


def test_every_stock_high_gets_the_balancing_sentence():
    result = ws.summarise(entries(("NVDA", "High", 3.8), ("TSLA", "High", 4.2)))
    assert result["sentence"] == "All of your stocks are high risk. A calmer stock would balance this."


def test_every_stock_low_or_medium_has_its_own_sentence_and_no_volatile_line():
    assert ws.summarise(entries(("A", "Low", 1.0), ("B", "Low", 1.2)))["sentence"] == \
        "All of your stocks are on the calmer side."
    assert ws.summarise(entries(("A", "Medium", 2.0), ("B", "Medium", 2.4)))["sentence"] == \
        "All of your stocks have medium risk."


def test_a_balanced_mix_and_a_mostly_high_list():
    mix = ws.summarise(entries(("A", "Low", 1.0), ("B", "Medium", 2.0), ("C", "High", 4.0), ("D", "Medium", 2.5)))
    assert mix["sentence"].startswith("Your stocks are a mix of calmer and more volatile ones.")
    mostly_high = ws.summarise(entries(("A", "Low", 1.0), ("B", "High", 4.0), ("C", "High", 3.9)))
    assert mostly_high["sentence"].startswith("Most of your stocks are on the more volatile side.")


def test_one_counted_stock_is_described_directly():
    result = ws.summarise(entries(("NVDA", "High", 3.8)))
    assert result["sentence"] == "NVDA has high risk (about 3.8% a day)."


def test_stocks_without_a_level_are_left_out_and_counted_separately():
    result = ws.summarise(entries(("AAPL", "Low", 1.3), ("NEW", None, None), ("ODD", "Unavailable", None),
                                  ("MSFT", "Low", 1.1)))
    assert result["total"] == 2 and result["left_out"] == 2
    html = ws.summary_html(result)
    assert "2 stocks without a risk level yet are not counted." in html


def test_no_stock_with_a_level_means_no_card():
    assert ws.summarise([]) is None
    assert ws.summarise(entries(("A", None, None), ("B", "Unavailable", None))) is None


def test_the_card_shows_counts_a_described_bar_and_the_note_with_escaped_text():
    result = ws.summarise(entries(("<b>X</b>", "High", 3.9), ("AAPL", "Low", 1.3), ("MSFT", "Low", 1.1)))
    html = ws.summary_html(result)
    assert "Your watchlist at a glance" in html
    assert "2 stocks" in html and "1 stock<" in html and "0 stocks" in html
    assert 'aria-label="Risk levels: 2 low, 1 high"' in html
    assert "not which way" in html and "Not investment advice." in html
    assert "<b>X</b>" not in html and "&lt;b&gt;X&lt;/b&gt;" in html
