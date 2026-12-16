"""Tool: delete_history_entry — undo a cook registration."""

import logging
from datetime import date

from .. import data_lock
from ..repositories import alias_repo, fridge_repo, history_repo
from ._common import (
    MAX_PORTION_COUNT,
    normalize_dish_name,
    parse_cook_date,
    require_arg,
    tool_handler,
)

logger = logging.getLogger(__name__)

NAME = "delete_history_entry"

SCHEMA = {
    "description": (
        "Retract the most recent cook of a dish. This is the undo for "
        "register_cooked_meal: use it when the user registered a meal by "
        "mistake or wants to reset the recency cooldown for a dish. It takes "
        "back one cook, not the dish's whole history — earlier cooks stay on "
        "record, and the retracted one remains visible through "
        "list_cooking_history. Call it again to take back the one before it. "
        "Pass date to take back the cook of that day instead, such as a past "
        "meal the user just recorded while a newer cook of the dish is on "
        "record. Pass restore_fridge when the meal didn't happen, to put back "
        "in the fridge what that cook used."
    ),
    "type": "object",
    "properties": {
        "dish_name": {
            "type": "string",
            "description": "exact dish name whose cook should be retracted",
        },
        "date": {
            "type": "string",
            "description": (
                "ISO date (YYYY-MM-DD) of the cook to take back, when the user "
                "means one other than the most recent. Leave it out to take "
                "back the most recent cook."
            ),
        },
        "restore_fridge": {
            "type": "boolean",
            "description": (
                "true when the meal didn't actually happen: also puts back the "
                "fridge portions that cook used. Leave it out when the user did "
                "cook it and only wants the dish suggested again sooner."
            ),
        },
    },
    "required": ["dish_name"],
}


def _describe_restored(restored: dict) -> str:
    return ", ".join(
        f"{ing} ({'not in the fridge' if before is None else before} -> {after})"
        for ing, (before, after) in sorted(restored.items())
    )


# How many days with a cook a "no cook that day" reply names, latest first.
_DAYS_NAMED = 5


def _nothing_to_take_back(name: str, raw_name: str, cooked_on: str | None) -> LookupError:
    """Say why there was no cook to retract, as precisely as the log allows."""
    if history_repo.damaged():
        # Otherwise the user hears that the cook was never recorded, when it
        # may well be in the file that could not be read.
        return LookupError(
            "The cooking history file (history.json) is damaged and could "
            f"not be read, so there is no cook of '{name}' to take back. "
            "Tell the user."
        )
    if cooked_on is not None:
        cooks = [e for e in history_repo.load_events() if e.dish_name == name]
        if any(e.cooked_on == cooked_on for e in cooks):
            # Retraction would have found it if it still counted.
            return LookupError(f"The cook of '{name}' on {cooked_on} was already taken back.")
        on_record = sorted({e.cooked_on for e in cooks if e.active}, reverse=True)
        if on_record:
            # Most likely a day off ("the day before yesterday"): naming the
            # latest days on record lets the agent pick the cook the user meant.
            earlier = len(on_record) - _DAYS_NAMED
            more = f", and {earlier} earlier day{'s' if earlier > 1 else ''}" if earlier > 0 else ""
            return LookupError(
                f"No cook of '{name}' on {cooked_on} is on record. Its cooks on "
                f"record are from: {', '.join(on_record[:_DAYS_NAMED])}{more}."
            )
    return LookupError(f"'{raw_name}' not found in cooking history.")


@tool_handler(NAME, SCHEMA)
def HANDLER(args: dict, **kwargs):
    raw_name = require_arg(args, "dish_name")
    name = normalize_dish_name(raw_name)
    restore = args.get("restore_fridge", False)
    if not isinstance(restore, bool):
        raise ValueError("restore_fridge must be true or false")
    day = parse_cook_date(args.get("date"))
    cooked_on = None if day is None else day.isoformat()

    # With restore_fridge this touches two repositories, so one window covers
    # both, as in register_cooked_meal: nothing can observe a cook taken back
    # whose portions are not back yet.
    with data_lock:
        event = history_repo.retract_latest_for_dish(name, cooked_on=cooked_on)
        if event is None:
            raise _nothing_to_take_back(name, raw_name, cooked_on)

        restored: dict = {}
        if restore and event.consumed:
            # A name on record may have been merged into another since the cook.
            # Put back under the retired one, the portion would be out of reach:
            # every tool reads that name as the one the merge kept.
            names = [alias_repo.resolve(name) for name in event.consumed]
            try:
                restored = fridge_repo.restore(names, max_count=MAX_PORTION_COUNT)
            except Exception:
                # A take-back whose fridge half failed did not happen: the cook
                # must keep counting, as before.
                try:
                    history_repo.reinstate_event(event.id)
                except Exception:
                    logger.exception("delete_history_entry rollback failed")
                raise
        # What the cooldown counts from now that this cook is gone.
        still_counts = history_repo.load().get(name)

    message = f"Retracted the cook of '{name}' recorded for {event.cooked_on}."
    if still_counts is not None and (
        date.fromisoformat(still_counts) >= date.fromisoformat(event.cooked_on)
    ):
        # A past meal taken back by its date, or one of two cooks of one day:
        # the cook the cooldown counts from is still on record.
        message += (
            f" Cooking history still shows {still_counts}, so the recency"
            " cooldown is unchanged."
        )
    else:
        message += " It no longer counts toward the recency cooldown."
    if not restore:
        return message
    if event.consumed is None:
        return message + (
            " Nothing was put back in the fridge: this cook was recorded before"
            " the plugin noted what each cook used."
        )
    if not event.consumed:
        return message + (
            " That cook used no fridge portions, so there was nothing to put back."
        )
    if not restored:
        return message + (
            " Nothing was put back: what that cook used is no longer counted, or"
            " already at the maximum count."
        )
    return message + f" Put back in the fridge: {_describe_restored(restored)}."
