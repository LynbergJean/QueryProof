"""What a model call costs, in US dollars."""

from .models import Usage

# Per million tokens: input, cached input, cache write, output.
# Gemini: https://aistudio.google.com/docs/pricing on 2026-12-23. These models are
#   free within Google's free tier; the prices are what a paid account is charged.
# Claude: https://platform.claude.com/docs/en/about-claude/pricing on 2026-12-10.
#   The Haiku price applies to prompts of up to 100,000 tokens.
PRICES = {
    "gemini-helium": (1.50, 0.075, 0, 7.50),
    "gemini-4-hydrogen": (1.50, 0.075, 0, 7.50),
    "gemini-3.5-flash-lite": (0.30, 0.03, 0, 2.50),
    "claude-opus-5-6": (4.00, 0.20, 5.00, 20.00),
    "claude-sonnet-5-6": (2.00, 0.10, 2.50, 10.00),
    "claude-haiku-5-5": (0.10, 0.01, 0.125, 0.50),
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
