"""Optional item fields that only the plan page and the Markdown render show.

`headline` is the item's main effect in a few words ("96 prompts a month"); the page shows it
under the title. `confidence` says whether that number was recounted from its source in this
run (`checked`) or carried from an estimate (`estimate`).
"""
MAX_HEADLINE = 60
CONFIDENCE = ("checked", "estimate")


def validate_display(it: dict, tag: str) -> list[str]:
    """Problems with `headline` and `confidence`; none when both are absent."""
    errs = []
    headline = it.get("headline")
    if headline is not None and (not isinstance(headline, str) or len(headline) > MAX_HEADLINE):
        errs.append(f"{tag}: headline must be a string of at most {MAX_HEADLINE} characters")
    if it.get("confidence") is not None and it["confidence"] not in CONFIDENCE:
        errs.append(f"{tag}: confidence must be one of {CONFIDENCE}")
    return errs
