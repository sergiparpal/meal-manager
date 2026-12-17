"""Tool: merge_ingredient_alias — collapse two spellings of one ingredient."""

from .. import data_lock
from ..repositories import alias_repo, dish_repo, fridge_repo
from ..repositories.json_fridge import is_available, is_uncounted, make_entry
from ._common import (
    MAX_PORTION_COUNT,
    normalize_ingredient_name,
    require_arg,
    tool_handler,
)

NAME = "merge_ingredient_alias"

SCHEMA = {
    "description": (
        "Declare that two ingredient names mean the same thing and merge them. "
        "Rewrites every recipe and the fridge to use the canonical name, then "
        "remembers the alias so future input canonicalizes itself. Use when "
        "the user says two entries are the same ('tomates and tomate are the "
        "same thing'), or when you notice near-duplicate spellings in the "
        "fridge or catalog. Where a recipe lists both, essential wins over "
        "optional; where the fridge holds both, portion counts are added, "
        "unless either is not counted: then the merged one isn't either. If a "
        "name merged before still shows up in the fridge or a recipe, merge it "
        "again: what is left under it moves to the canonical name."
    ),
    "type": "object",
    "properties": {
        "from_name": {
            "type": "string",
            "description": "the duplicate spelling to retire",
        },
        "to_name": {
            "type": "string",
            "description": "the canonical spelling to keep",
        },
    },
    "required": ["from_name", "to_name"],
}


def _merge_expiry(entries: list[dict]):
    """Earliest known date wins; an absent date means unknown, not "never".

    Merging through the count-only view dropped the retired name's date
    entirely, so collapsing the only stocked spelling onto a canonical name
    that was not in the fridge silently lost an expiry the user had recorded.
    Canonical ISO dates sort chronologically, so ``min`` is the earliest — the
    conservative choice, since the merged entry should warn on whichever batch
    goes off first.

    A name that had run out brings no date when there is some under the other
    one: its date was for food that is gone, and being the earlier it showed
    the food in stock as expired. With none under either name the date stays,
    because taking back a cook can still put a portion back.
    """
    in_stock = [entry for entry in entries if is_available(entry["count"])]
    known = [
        entry["expires_on"] for entry in in_stock or entries
        if entry["expires_on"] is not None
    ]
    return min(known) if known else None


@tool_handler(NAME, SCHEMA)
def HANDLER(args: dict, **kwargs):
    # Normalize before entering the data-lock window: this reads the alias map,
    # and the window should cover only the mutations. Resolving `to_name` here
    # also means merging onto an already-aliased name lands on its canonical
    # form.
    from_name = normalize_ingredient_name(require_arg(args, "from_name"))
    to_name = normalize_ingredient_name(require_arg(args, "to_name"))

    dishes_updated = []
    fridge_merged = False
    resulting_count = None
    resulting_expiry = None

    # One exclusive window over the catalog, the fridge and the alias map. The
    # lock is the same reentrant object for all three, so nesting is free — and
    # a merge that rewrote the catalog, then let another process interleave
    # before the fridge caught up, was observable as half-merged data.
    with data_lock:
        dishes = dish_repo.load()
        # The entries view, not the count-only one: the merge has to decide what
        # happens to both expiry dates rather than discard them by omission.
        entries = fridge_repo.load_entries()

        # `from_name`, and whatever is still stored under a name merged before
        # into either of the two. An older version or a hand edit can leave one
        # there, and only a merge can move it: the other tools read it as the
        # name that was kept.
        merged_before = {
            alias for alias, kept in alias_repo.load().items()
            if kept in (from_name, to_name)
        }
        stored = set(entries).union(*(dish.ingredients for dish in dishes))
        names = sorted(({from_name} | (merged_before & stored)) - {to_name})
        if not names:
            raise ValueError(
                f"'{to_name}' is already the canonical name — nothing to merge."
            )

        for dish in dishes:
            flags = [dish.ingredients.pop(name) for name in names if name in dish.ingredients]
            if not flags:
                continue
            # Essential wins. Demoting an essential to optional would let
            # can_cook_with approve a dish the user cannot actually make.
            dish.ingredients[to_name] = dish.ingredients.get(to_name, False) or any(flags)
            dishes_updated.append(dish.name)
        if dishes_updated:
            dish_repo.save(dishes)

        merged_entries = [entries.pop(name) for name in names if name in entries]
        if merged_entries:
            if to_name in entries:
                merged_entries.append(entries[to_name])
            counts = [entry["count"] for entry in merged_entries]
            # Not counted wins over a count, also when it had run out under that
            # name: there is some under the other one.
            uncounted = any(is_uncounted(entry) for entry in merged_entries)
            if uncounted and any(is_available(count) for count in counts):
                resulting_count = None
            else:
                # Clamp once, on the way out, so that a single hand-edited
                # out-of-band count does not survive the merge either.
                resulting_count = min(sum(counts), MAX_PORTION_COUNT)
            resulting_expiry = _merge_expiry(merged_entries)
            entries[to_name] = make_entry(
                resulting_count, resulting_expiry, uncounted=uncounted
            )
            fridge_repo.save_entries(entries)
            fridge_merged = True
        elif to_name in entries:
            resulting_count = entries[to_name]["count"]
            resulting_expiry = entries[to_name]["expires_on"]

        # Recorded last on purpose. If a step above fails, the alias is absent,
        # so every tool still reads `from_name` as itself, and the whole
        # operation is safely repeatable. Merging again, it is already there.
        if from_name != to_name:
            alias_repo.add(from_name, to_name)

    return {
        "from": ", ".join(names),
        "to": to_name,
        "dishes_updated": sorted(set(dishes_updated)),
        "fridge_merged": fridge_merged,
        "resulting_count": resulting_count,
        # As in list_fridge: with none left, there is no date to report.
        "resulting_expiry": None if resulting_count == 0 else resulting_expiry,
    }
