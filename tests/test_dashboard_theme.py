"""The stylesheet must keep table downloads hidden: the data-use statement says nothing is offered for download
(Yahoo Finance data is for personal use only)."""

from src import dashboard_theme


def test_the_csv_download_button_of_every_table_is_hidden():
    assert 'button[aria-label^="Download as CSV"]' in dashboard_theme.STYLES
    rule = [line for line in dashboard_theme.STYLES.splitlines() if "Download as CSV" in line][0]
    assert rule.rstrip().endswith("{display:none;}")


def test_all_palette_tokens_are_replaced_in_the_stylesheet():
    assert "@" not in dashboard_theme.STYLES.replace("@media", "")
