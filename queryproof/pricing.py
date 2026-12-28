"""What a model call costs, in US dollars."""

from .models import Usage

PRICES = {
    "gemini-helium": (1.50, 0.075, 0, 7.50),
    "gemini-4-hydrogen": (1.50, 0.075, 0, 7.50),
    "gemini-3.5-flash-lite": (0.30, 0.03, 0, 2.50),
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
