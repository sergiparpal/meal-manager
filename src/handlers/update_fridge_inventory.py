"""Tool: update_fridge_inventory — add, remove, or set fridge portion counts."""

from ..repositories import dish_repo, fridge_repo
from ..repositories.json_fridge import is_available, is_uncounted, recount
from ._common import (
    MAX_FRIDGE_UPDATE,
    MAX_PORTION_COUNT,
    normalize_ingredient_entries,
    normalize_ingredient_names,
    refuse_similar_names,
    require_arg,
    stored_names_index,
    tool_handler,
)

NAME = "update_fridge_inventory"

SCHEMA = {
    "description": (
        "Add, remove, or set ingredients in the fridge inventory. The fridge "
        "tracks approximate portion counts — how many dishes' worth of an "
        "ingredient is on hand. Use when the user mentions buying groceries, "
        "restocking, running out, or correcting an estimate. A new name that "
        "is a stored ingredient in another form (singular or plural, a "
        "missing accent) is turned down and nothing is saved: send it again "
        "with the stored name."
    ),
    "type": "object",
    "properties": {
        "action": {
            "type": "string",
            "enum": ["add", "remove", "set"],
            "description": (
                "'add' increases the portion count (creating the entry if new), "
                "'remove' deletes the ingredient entirely, 'set' overwrites the "
                "count — use 'set' to re-inventory after the estimates drift."
            ),
        },
        "ingredients": {
            "description": (
                "Either a list of names (each counts as one portion) or an "
                "object mapping name -> portion count. Use null as the count for "
                "food that is not counted, because dishes take a little of it at "
                "a time (salt, oil, spices, flour, sugar): it stays in stock "
                "until the user says it has run out. Set it to 0 then; adding it "
                "again later makes it not counted again, whatever count you "
                "send. To record an expiry date, map the name to an object "
                "instead: "
                '{\"milk\": {\"count\": 2, \"expires_on\": \"2026-08-01\"}}. '
                "Omitting expires_on leaves any stored date alone, except when "
                "adding food that had run out: its old date is forgotten. "
                "Passing null clears the date."
            ),
            "oneOf": [
                {"type": "array", "items": {"type": "string"}},
                {"type": "object"},
            ],
        },
    },
    "required": ["action", "ingredients"],
}


# Distinguishes "not in the fridge at all" from "in the fridge at zero". They
# are different facts, and reporting a brand-new entry as "(0 -> 4)" read as a
# correction to a stock level the user had told us about.
_ABSENT = object()

# Ends the replies about food that is not counted. The agent had sent a number,
# and without a reason it took the "not counted" for a slip and set the number.
_KEEP_UNCOUNTED = "Don't set a number unless the user asks you to count it."


def _fmt(value):
    if value is _ABSENT:
        return "new"
    return "not counted" if value is None else str(value)


def _remove(names: list[str]) -> str:
    if len(names) > MAX_FRIDGE_UPDATE:
        raise ValueError(f"Too many ingredients (max {MAX_FRIDGE_UPDATE})")
    if not names:
        return "No changes — no valid ingredients provided."

    with fridge_repo.lock:
        fridge = fridge_repo.load()
        removed = [ing for ing in names if ing in fridge]
        not_found = [ing for ing in names if ing not in fridge]
        if not removed:
            return f"No changes — {', '.join(names)} not found in the fridge."
        for ing in removed:
            del fridge[ing]
        fridge_repo.save(fridge)

    msg = f"Removed {', '.join(sorted(removed))} from the fridge."
    if not_found:
        msg += f" Not found: {', '.join(sorted(not_found))}."
    return msg


@tool_handler(NAME, SCHEMA)
def HANDLER(args: dict, **kwargs):
    action = require_arg(args, "action")
    raw_items = require_arg(args, "ingredients")

    if action not in ("add", "remove", "set"):
        raise ValueError(f"action must be 'add', 'remove' or 'set', got '{action}'")

    if action == "remove":
        # Removal deletes the entry outright, so a count attached to the name is
        # meaningless here and must not be validated against MAX_PORTION_COUNT.
        return _remove(normalize_ingredient_names(raw_items))

    specs = normalize_ingredient_entries(raw_items)
    if len(specs) > MAX_FRIDGE_UPDATE:
        raise ValueError(f"Too many ingredients (max {MAX_FRIDGE_UPDATE})")
    if not specs:
        return "No changes — no valid ingredients provided."

    with fridge_repo.lock:
        entries = fridge_repo.load_entries()
        # Before anything is written, so a turned-down call changes nothing.
        refuse_similar_names(specs, stored_names_index(dish_repo.load(), entries))

        changes = []
        unchanged = []
        dated = []
        back = []
        for ing, spec in specs.items():
            count = spec["count"]
            existing = entries.get(ing)
            before = existing["count"] if existing is not None else _ABSENT
            has_expiry = "expires_on" in spec
            is_dated = False

            if action == "set":
                new_count = count
            elif count is None:
                new_count = None            # not counted from now on
            elif before is None:
                # Not counted, so there is no count to raise. An expiry sent
                # alongside it is still a real change, though, and dropping it
                # here silently discarded a date the user had just given us.
                if not has_expiry:
                    unchanged.append(ing)
                    continue
                new_count = None
                is_dated = True
            elif before is _ABSENT:
                new_count = min(count, MAX_PORTION_COUNT)
            elif count > 0 and is_uncounted(existing):
                # It had run out, and it is not counted: there is some again,
                # and the count sent is a guess, or the one portion a list
                # stands for, which the next dish would use up.
                new_count = None
                back.append(ing)
            else:
                # The input count is capped, but the running total was not, so
                # two adds of the maximum stored well past it.
                new_count = min(before + count, MAX_PORTION_COUNT)

            # An omitted expires_on leaves whatever is stored alone, so a
            # routine restock does not quietly erase a date the user gave us.
            entry = recount(existing, new_count)
            if has_expiry:
                entry["expires_on"] = spec["expires_on"]
            elif action == "add" and before == 0 and is_available(new_count):
                # Except when buying food that had run out: the date was for what
                # ran out, and it showed the new food as expired. 'set' corrects
                # the count of the same food, so there it stays.
                entry["expires_on"] = None
            entries[ing] = entry
            if is_dated:
                # A local flag, not a membership test against the accumulating
                # ``dated`` list: the list only ever holds this iteration's name
                # in that branch, so the scan was O(n^2) for no information.
                dated.append(ing)
            else:
                changes.append((ing, before, new_count))

        if changes or dated:
            fridge_repo.save_entries(entries)

    parts = []
    if changes:
        detail = ", ".join(f"{ing} ({_fmt(before)} -> {_fmt(after)})"
                           for ing, before, after in sorted(changes))
        verb = "Set" if action == "set" else "Added"
        parts.append(f"{verb} in the fridge: {detail}.")
    if back:
        parts.append(f"Still not counted, as before running out: {', '.join(sorted(back))}. "
                     f"{_KEEP_UNCOUNTED}")
    if dated:
        # Reported separately: the count genuinely did not move, so folding
        # these into the "(before -> after)" detail would read as a no-op.
        parts.append(f"Expiry recorded for: {', '.join(sorted(dated))}.")
    if unchanged:
        already = f"{', '.join(sorted(unchanged))} already in stock and not counted."
        parts.append(f"No changes — {already}" if not parts
                     else f"Already in stock and not counted: {', '.join(sorted(unchanged))}.")
        parts.append(_KEEP_UNCOUNTED)
    return " ".join(parts)
