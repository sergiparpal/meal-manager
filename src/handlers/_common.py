"""Shared helpers for tool handlers.

Validation, normalization, and the common ``@tool_handler`` decorator live
here so each individual handler module stays focused on its own tool's logic.
"""

import functools
import json
import logging
from collections.abc import Iterable
from datetime import date

from ..dish import Dish, clean_label
from ..filelock import DataLockTimeout
from ..repositories import alias_repo, history_repo
from ..similar_names import NameIndex

logger = logging.getLogger(__name__)

# tool_handler creates loggers under the hardcoded ``meal_manager.handlers``
# namespace (independent of how the package is imported). Attach a NullHandler
# there once so library users without logging configured don't see noise.
logging.getLogger("meal_manager.handlers").addHandler(logging.NullHandler())

# ---------------------------------------------------------------------------
# Input limits (safety net for LLM-generated arguments)
# ---------------------------------------------------------------------------

MAX_NAME_LEN = 200
MAX_INGREDIENTS = 100
MAX_BATCH_SIZE = 50
MAX_FRIDGE_UPDATE = 200
MAX_PORTION_COUNT = 99


# ---------------------------------------------------------------------------
# Handler decorator
# ---------------------------------------------------------------------------
# Centralizes the boilerplate every tool used to repeat: JSON serialization
# of the success result, logging + structured error envelope on failure.
# Handlers return Python objects and raise on validation/business errors.

def _safe_error_message(exc: BaseException) -> str:
    """Map an exception to the text that may leave the process.

    Handlers raise ``ValueError`` / ``LookupError`` deliberately, with wording
    written for the user, so those pass through verbatim. Everything else is
    replaced: an ``OSError`` carries absolute filesystem paths and a
    ``JSONDecodeError`` carries byte offsets into file contents, and both end up
    in the model's context and the user's chat. The catch-all default is the
    point — an unanticipated exception type is exactly the case where
    ``str(exc)`` is most likely to publish something we did not mean to.

    Whatever this replaces still reaches the log in full: the caller logs it
    with ``logger.exception``.
    """
    # JSONDecodeError subclasses ValueError, so it must be tested first or it
    # would never match.
    if isinstance(exc, json.JSONDecodeError):
        return "Stored data could not be read"
    # DataLockTimeout is a TimeoutError and therefore an OSError, so it too has
    # to be tested before the generic OSError branch. Its message is written
    # for the user and carries no path, and "the data is busy" is far more
    # actionable than "storage is temporarily unavailable".
    if isinstance(exc, DataLockTimeout):
        return str(exc)
    if isinstance(exc, (ValueError, LookupError)):
        return str(exc)
    if isinstance(exc, OSError):
        return "Storage is temporarily unavailable"
    return "An internal error occurred"


def _is_deliberate_error(exc: BaseException) -> bool:
    """Whether a handler raised *exc* on purpose, to turn the call down.

    Handlers raise ``ValueError`` and ``LookupError`` with wording written for
    the user: an argument they cannot accept, a dish that is not in the
    catalog, an alias that is already the canonical name. Only those exact
    types count, because their subclasses mean something else: a
    ``JSONDecodeError`` or a ``HistoryDataError`` is a data file that could not
    be read, and a ``KeyError`` or an ``IndexError``, which nothing in the
    plugin raises on purpose, is a failed lookup in the code: a bug.
    """
    return type(exc) in (ValueError, LookupError)


def reject_unknown_args(args: dict, allowed: set[str]) -> None:
    """Raise unless every key in *args* is declared in *allowed*.

    An unknown key means the caller's mental model of the tool is wrong
    (``name`` for ``dish_name``, ``qty`` for a count). Silently ignoring it
    either surfaces as a confusing "missing argument" error about a different
    key, or lets the handler run with defaults the caller never asked for.
    """
    if not isinstance(args, dict):
        raise ValueError("tool arguments must be an object")
    unknown = set(args) - allowed
    if unknown:
        raise ValueError(f"unknown arguments: {sorted(unknown)}")


def tool_handler(name: str, schema: dict | None = None, *, extra_args: set | None = None):
    """Wrap a tool function with JSON serialization and a unified error envelope.

    The wrapped function returns a Python object (dict, list, str, ...). On
    success it is encoded with ``json.dumps(..., ensure_ascii=False)``. Any
    exception is surfaced as ``{"error": ...}`` so all tool errors share one
    shape; the message itself goes through :func:`_safe_error_message`.

    A deliberate error (:func:`_is_deliberate_error`) is logged as one WARNING
    line: the tool turned the call down and said why, which is the tool
    working, not failing. Anything else is logged with ``logger.exception``,
    traceback included.

    When *schema* is supplied, incoming ``args`` keys are validated against
    ``schema["properties"]`` (widened by *extra_args*) before the handler runs.
    Deriving the allowed set from the schema itself means the check can never
    drift from the tool's declared interface. ``schema=None`` keeps the
    unvalidated behaviour.
    """
    log = logging.getLogger(f"meal_manager.handlers.{name}")
    allowed = None
    if schema is not None:
        allowed = set(schema.get("properties", {})) | (extra_args or set())

    def decorate(fn):
        @functools.wraps(fn)
        def runner(args, **kwargs):
            try:
                # Inside the try on purpose: a rejected argument must come back
                # through the normal error envelope, not escape the wrapper.
                if allowed is not None:
                    reject_unknown_args(args, allowed)
                return json.dumps(fn(args, **kwargs), ensure_ascii=False)
            except Exception as exc:
                if _is_deliberate_error(exc):
                    # Its message says everything, and a traceback would only
                    # point at the raise. Hermes keeps WARNING and up in
                    # errors.log, so the line still shows there, but no longer
                    # as one of the plugin's faults. The traceback stays
                    # available to debug logging.
                    log.warning("%s returned an error: %s", name, exc)
                    log.debug("%s error traceback", name, exc_info=True)
                else:
                    log.exception("%s failed", name)
                return json.dumps(
                    {"error": _safe_error_message(exc)}, ensure_ascii=False
                )

        return runner

    return decorate


def require_arg(args: dict, key: str):
    """Fetch a required argument, raising a clear message if it is absent.

    Handlers used to index ``args[key]`` directly, so a missing field surfaced
    as a bare ``KeyError`` (``{"error": "'key'"}``). This yields an explicit
    "required argument" message instead.
    """
    if not isinstance(args, dict) or key not in args:
        raise ValueError(f"'{key}' is a required argument")
    return args[key]


def maybe_parse_json_arg(value):
    """Coerce a possibly-JSON-string argument to its parsed form.

    Some LLMs serialize array/object arguments as JSON strings. Returns the
    parsed value on success, or the original string unchanged if it is not valid
    JSON, leaving type validation to the caller. Shared by every handler that
    accepts array/object arguments so the coercion behaves identically.
    """
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _normalize_label(value: str, *, label: str) -> str:
    normalized = clean_label(value, label=label.lower())
    if not normalized:
        raise ValueError(f"{label} cannot be empty")
    if len(normalized) > MAX_NAME_LEN:
        raise ValueError(f"{label} too long (max {MAX_NAME_LEN} chars)")
    return normalized


def normalize_dish_name(name: str) -> str:
    return _normalize_label(name, label="Dish name")


def normalize_ingredient_name(name: str) -> str:
    """Normalize an ingredient name and collapse it onto its canonical spelling.

    Alias resolution lives here, at the tool boundary, and deliberately *not*
    in ``Dish.normalize_ingredient``: the domain layer stays pure and I/O-free.
    That asymmetry is intentional — do not "fix" it by pushing the lookup down.

    Because this reads the alias map, handlers normalize their arguments
    **before** entering their data-lock window. Not for lock ordering — every
    repository shares one reentrant lock over the whole data directory, so
    there is no order to get wrong — but to keep the exclusive window down to
    the work that actually mutates state.
    """
    return alias_repo.resolve(_normalize_label(name, label="Ingredient name"))


def normalize_ingredients(ingredients) -> dict:
    """Accept ingredients as dict {name: bool} or list [name, ...] (all essential).
    Also handles JSON strings (some LLMs serialize the argument).
    Raises ValueError if the input cannot be parsed."""
    ingredients = maybe_parse_json_arg(ingredients)
    if isinstance(ingredients, str):
        raise ValueError(f"Cannot parse ingredients string: {ingredients!r}")
    if isinstance(ingredients, list):
        # Every list entry means the same thing (essential), so repeats collapse
        # without losing information.
        result = {}
        for ing in ingredients:
            result[normalize_ingredient_name(ing)] = True
    elif isinstance(ingredients, dict):
        result = {}
        for key, value in ingredients.items():
            if not isinstance(value, bool):
                raise ValueError(f"ingredient '{key}' must be true or false")
            name = normalize_ingredient_name(key)
            # Unlike a list, two dict keys that collide after normalization can
            # disagree ({"Rice": true, "rice": false}). Reject rather than let
            # one flag silently win.
            if name in result:
                raise ValueError(f"duplicate ingredient '{name}' after normalization")
            result[name] = value
    else:
        raise ValueError(f"ingredients must be a dict or list, got {type(ingredients).__name__}")
    if not result:
        raise ValueError("ingredients cannot be empty")
    # Enforce the cap on the de-duplicated result, so a list containing repeats
    # that collapses under the limit is still accepted.
    if len(result) > MAX_INGREDIENTS:
        raise ValueError(f"Too many ingredients (max {MAX_INGREDIENTS})")
    return result


def normalize_ingredient_names(ingredients) -> list[str]:
    """Accept ``["a", "b"]`` or ``{"a": 3}`` -> ``["a", "b"]`` (order preserved).

    For paths where a portion count is meaningless — fridge removal deletes the
    entry outright — so a count that happens to be present is ignored rather
    than validated. Without this, echoing back a count seen in ``list_fridge``
    would fail a removal on a limit that does not apply to it.
    """
    ingredients = maybe_parse_json_arg(ingredients)
    if isinstance(ingredients, str):
        raise ValueError(f"Cannot parse ingredients string: {ingredients!r}")
    if isinstance(ingredients, dict):
        raw_names = list(ingredients.keys())
    elif isinstance(ingredients, list):
        raw_names = ingredients
    else:
        raise ValueError(
            f"ingredients must be a dict or list, got {type(ingredients).__name__}"
        )
    return list(dict.fromkeys(normalize_ingredient_name(name) for name in raw_names))


def _normalize_expiry(raw, *, name: str) -> str:
    """Validate an ISO expiry date supplied by the caller.

    Strict, unlike ``JsonFridgeRepository`` on load: a value arriving through a
    tool call can still be corrected, whereas one already on disk would only be
    lost. The codebase applies that asymmetry elsewhere too.
    """
    if not isinstance(raw, str):
        raise ValueError(f"expires_on for '{name}' must be an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(raw).isoformat()
    except ValueError as exc:
        raise ValueError(f"invalid expires_on {raw!r} for '{name}': {exc}") from exc


def normalize_ingredient_entries(ingredients) -> dict:
    """Accept the fridge's full input grammar -> ``{name: spec}``.

    Handles ``["a", "b"]`` (one portion each), ``{"a": 3, "salt": None}``
    (counts, ``None`` = not counted), and the object form
    ``{"milk": {"count": 2, "expires_on": "2026-08-01"}}``.

    Each returned spec always has ``"count"``. It has ``"expires_on"`` only
    when the caller actually supplied one, so a handler can tell "clear the
    date" (explicit ``null``) apart from "leave the date alone" (key absent).
    """
    ingredients = maybe_parse_json_arg(ingredients)
    if isinstance(ingredients, str):
        raise ValueError(f"Cannot parse ingredients string: {ingredients!r}")
    if isinstance(ingredients, list):
        return {
            normalize_ingredient_name(ing): {"count": 1} for ing in ingredients
        }
    if not isinstance(ingredients, dict):
        raise ValueError(
            f"ingredients must be a dict or list, got {type(ingredients).__name__}"
        )

    result: dict = {}
    for raw_name, raw_value in ingredients.items():
        name = normalize_ingredient_name(raw_name)
        # Colliding keys can carry different counts or dates, so one silently
        # winning would discard something the caller supplied deliberately.
        if name in result:
            raise ValueError(f"duplicate ingredient '{name}' after normalization")

        if isinstance(raw_value, dict):
            unknown = set(raw_value) - {"count", "expires_on"}
            if unknown:
                raise ValueError(
                    f"unknown fields for '{raw_name}': {sorted(unknown)}"
                )
            # A bare list entry means one portion; an object that omits the
            # count means the same thing.
            spec = {"count": _validate_count(raw_value.get("count", 1), raw_name)}
            if "expires_on" in raw_value:
                raw_expiry = raw_value["expires_on"]
                spec["expires_on"] = (
                    None if raw_expiry is None
                    else _normalize_expiry(raw_expiry, name=raw_name)
                )
        else:
            spec = {"count": _validate_count(raw_value, raw_name)}

        result[name] = spec
    return result


def _validate_count(raw_count, raw_name):
    if raw_count is None:
        return None
    if isinstance(raw_count, bool) or not isinstance(raw_count, int):
        raise ValueError(f"count for '{raw_name}' must be an integer or null")
    if not 0 <= raw_count <= MAX_PORTION_COUNT:
        raise ValueError(
            f"count for '{raw_name}' must be between 0 and {MAX_PORTION_COUNT}"
        )
    return raw_count


# ---------------------------------------------------------------------------
# A stored ingredient in another form
# ---------------------------------------------------------------------------
# The tools that save ingredient names turn down one that is a stored name in
# another form ("tomate" next to a stored "tomates"), before writing anything:
# saved, it would split one ingredient in two (see src/similar_names.py).


def stored_names_index(
    dishes: Iterable[Dish],
    fridge_names: Iterable[str],
    *,
    skip_dish: str | None = None,
) -> NameIndex:
    """Every ingredient name the fridge and the catalog hold, and where.

    The fridge goes in first, so a name stored in both places is reported as
    being in the fridge. Recipes go in by dish name, so the recipe a name is
    reported in does not depend on the catalog's order. *skip_dish* leaves one
    recipe out: ``edit_dish`` replaces that recipe's list, so its old names are
    not something the new list could split from.
    """
    index = NameIndex()
    for name in fridge_names:
        index.add(name, "already in the fridge")
    for dish in sorted(dishes, key=lambda d: d.name):
        if dish.name == skip_dish:
            continue
        for name in dish.ingredients:
            index.add(name, f"already in the recipe '{dish.name}'")
    return index


def similar_name_conflicts(
    names: Iterable[str],
    stored: NameIndex,
    *,
    keep: Iterable[str] = (),
) -> list[tuple[str, str, str]]:
    """Each name in *names* that is a stored name in another form.

    Returns ``(name, stored name, where)`` triples, in the order of *names*. A
    name already stored is fine: saving it again splits nothing. So is a name in
    *keep*, the ones ``edit_dish`` finds already in the recipe it edits. Every
    name let through counts as stored for the names after it, so one call
    cannot split an ingredient on its own either. *stored* is not modified.

    A stored name that was merged into the new one is no conflict. The tools
    read it as the new one, so a caller told to send it instead would be turned
    down again, and could not save the ingredient under any name.
    """
    keep = set(keep)
    aliases = alias_repo.load()
    this_call = NameIndex()
    conflicts = []
    for name in names:
        if name in stored or name in this_call:
            continue
        if name in keep:
            this_call.add(name, "also in this call")
            continue
        merged = {alias for alias, kept in aliases.items() if kept == name}
        match = stored.variant_of(name, ignore=merged)
        if match is not None:
            conflicts.append((name, match, stored.where(match)))
            continue
        match = this_call.variant_of(name)
        if match is not None:
            conflicts.append((name, match, this_call.where(match)))
            continue
        this_call.add(name, "also in this call")
    return conflicts


def similar_names_message(conflicts: list[tuple[str, str, str]]) -> str:
    """Say which names were turned down, and which stored names to use instead."""
    found = "; ".join(
        f"'{name}' looks like '{stored}', {where}" for name, stored, where in conflicts
    )
    use = (
        f"use '{conflicts[0][1]}' instead" if len(conflicts) == 1
        else "use the stored names instead"
    )
    return (
        f"{found}. Singular and plural, or a missing accent, are the same "
        f"ingredient: {use}. If the user means a different ingredient, give it "
        "a more specific name."
    )


def refuse_similar_names(
    names: Iterable[str],
    stored: NameIndex,
    *,
    keep: Iterable[str] = (),
) -> None:
    """Raise, so that nothing is saved, if *names* would split an ingredient."""
    conflicts = similar_name_conflicts(names, stored, keep=keep)
    if conflicts:
        raise ValueError(f"Nothing was saved: {similar_names_message(conflicts)}")


def parse_cook_date(raw) -> date | None:
    """Validate a cook's ``date`` argument: an ISO date, not in the future.

    ``register_cooked_meal`` and ``delete_history_entry`` both take one, and
    the agent is told it is the same argument in both, so it is checked in one
    place. ``None`` (the argument left out) passes through: what it means is
    each caller's call.
    """
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise ValueError("date must be an ISO string (YYYY-MM-DD)")
    try:
        cooked_on = date.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"invalid date {raw!r}: {exc}") from exc
    if cooked_on > date.today():
        raise ValueError("date cannot be in the future")
    return cooked_on


def days_since_last_cook() -> dict[str, int]:
    """Build a mapping of dish name -> days since it was last cooked."""
    history = history_repo.load()
    today = date.today()
    result = {}
    for name, date_str in history.items():
        try:
            days = (today - date.fromisoformat(date_str)).days
        except ValueError as exc:
            logger.warning("Skipping malformed history entry %r: %s", name, exc)
            continue
        if days < 0:
            # Only reachable from a hand-edited file or a clock jump — the tool
            # boundary rejects future dates. Clamping keeps the dish gated by
            # the cooldown instead of scoring it, but say so: otherwise the dish
            # silently disappears from suggestions with nothing to point at.
            logger.warning(
                "History entry %r is dated in the future (%s); treating it as cooked today",
                name,
                date_str,
            )
        # history_repo.load() already returns normalized (stripped/lowercased)
        # keys, so no re-normalization is needed here.
        result[name] = max(days, 0)
    return result
