"""Keep the research universe fixed while allowing dashboard coverage to grow."""

from types import MappingProxyType


RESEARCH_STOCKS = MappingProxyType({
    "AAPL": "Apple",
    "MSFT": "Microsoft",
    "AMZN": "Amazon",
    "GOOGL": "Alphabet",
    "NVDA": "NVIDIA",
})

# Add future validated Nasdaq stocks here, without editing RESEARCH_STOCKS.
DASHBOARD_STOCKS: dict[str, str] = {
    **RESEARCH_STOCKS,
    # "META": "Meta Platforms",
}

# Preserve the Stage 1 import for existing local code.
DEFAULT_STOCKS = DASHBOARD_STOCKS
