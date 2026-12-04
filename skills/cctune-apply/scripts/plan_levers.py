"""The optional plan field `levers`: the items with the biggest effect, biggest first.

`["P1-02", "P0-01"]` names up to five item ids. The plan page lists them under "Start here",
and the audit report's lever table uses the same order.
"""
MAX_LEVERS = 5


def validate_levers(plan: dict, ids: set[str]) -> list[str]:
    """Problems with `levers`, as `levers: ...` lines; none when the field is absent."""
    levers = plan.get("levers")
    if levers is None:
        return []
    if not isinstance(levers, list) or not all(isinstance(x, str) for x in levers):
        return ["levers: must be a list of item ids"]
    errs = [f"levers: {x} is not an item" for x in levers if x not in ids]
    if len(levers) > MAX_LEVERS:
        errs.append(f"levers: at most {MAX_LEVERS} ids")
    return errs
