"""What a model call costs, in US dollars."""

from .models import Usage

PRICES = {
    "gemini-helium": (1.50, 0.075, 0, 7.50),
    "gemini-4-hydrogen": (1.50, 0.075, 0, 7.50),
    "gemini-3.5-flash-lite": (0.30, 0.03, 0, 2.50),
    "gemini-3.1-flash-lite": (0.25, 0.025, 0, 1.50),
    "gemini-3.8-flash": (0.75, 0.075, 0, 3.75),
    "gemini-4-neon": (3.00, 0.15, 0, 15.00),
    "gemini-4-carbon": (4.00, 0.20, 0, 20.00),
}


def cost(model: str, usage: Usage) -> float:
    if model not in PRICES:
        raise ValueError(f"No price for {model}. Add it to queryproof/pricing.py.")
    fresh, cached, write, output = PRICES[model]
    return (
        usage.fresh_input * fresh
        + usage.cached_input * cached
        + usage.cache_write * write
        + usage.output * output
    ) / 1_000_000
