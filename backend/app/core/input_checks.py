import unicodedata

INVISIBLE = frozenset("\u200b\u200c\u200d\u2060\ufeff")
DIRECTION = frozenset(chr(code) for code in [*range(0x202A, 0x202F), *range(0x2066, 0x206A)])
ALLOWED_CONTROL = frozenset("\n\t")


def problem_with(question: str, max_length: int, what: str = "question") -> str | None:
    if any(char in INVISIBLE for char in question):
        return f"The {what} has invisible characters. Type it again without them."
    if any(char in DIRECTION for char in question):
        return f"The {what} has characters that change the text's direction. Remove them."
    if any(
        unicodedata.category(char) == "Cc" and char not in ALLOWED_CONTROL for char in question
    ):
        return f"The {what} has control characters. Remove them."
    if not any(char.isalpha() for char in question):
        return f"Write the {what} in words."
    if len(clean(question)) > max_length:
        return f"The {what} is too long. Keep it to {max_length} characters."
    return None


def clean(question: str) -> str:
    return unicodedata.normalize("NFKC", question).strip()


def visible(question: str) -> str:
    return question.encode("unicode_escape").decode("ascii")
