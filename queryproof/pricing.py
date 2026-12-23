"""What a model call costs, in US dollars."""

# Per million tokens: input, output, cache read, cache write (5 minutes).
# From https://platform.claude.com/docs/en/about-claude/pricing on 2026-12-10.
# The Haiku price applies to prompts of up to 100,000 tokens.
PRICES = {
    "claude-opus-5-6": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-6": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}


def cost(model: str, usage: dict[str, int]) -> float:
    if model not in PRICES:
        raise ValueError(f"No price for {model}. Add it to queryproof/pricing.py.")
    fresh, output, read, write = PRICES[model]
    return (
        usage["input_tokens"] * fresh
        + usage["output_tokens"] * output
        + usage["cache_read_input_tokens"] * read
        + usage["cache_creation_input_tokens"] * write
    ) / 1_000_000
