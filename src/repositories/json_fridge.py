"""JSON-file-backed implementation of FridgeRepository."""

import json
import logging
import math
from datetime import date
from pathlib import Path

from .. import atomic_write_json, data_lock

logger = logging.getLogger(__name__)

# Sentinel count: not counted. There is some, no cook uses it up, and it stays in
# stock until the user says it has run out. For food that goes a little at a time:
# pantry staples (salt, oil), and packets such as flour, of which nobody can say
# how many portions they hold.
UNCOUNTED = None

# How many days ahead counts as "use this soon".
EXPIRING_SOON_DAYS = 3

_MISSING = object()


def is_available(count) -> bool:
    """True when an ingredient can be used: not counted, or a count above 0."""
    return count is UNCOUNTED or count > 0


def consume_one(count):
    """Decrement one portion. What is not counted stays; counts never go negative."""
    if count is UNCOUNTED:
        return UNCOUNTED
    return max(0, count - 1)


def make_entry(count, expires_on, *, uncounted: bool = False) -> dict:
    """A fridge entry, marked when food that is not counted has run out.

    The mark only means something next to a 0, so this is the one place that
    decides whether it is there: ``UNCOUNTED`` says the same on its own, and any
    other number means the user wants the food counted.
    """
    entry = {"count": count, "expires_on": expires_on}
    if uncounted and count == 0:
        entry["uncounted"] = True
    return entry


def is_uncounted(entry: dict | None) -> bool:
    """True for food that is not counted, whether there is some or it ran out."""
    if entry is None:
        return False
    return entry["count"] is UNCOUNTED or entry.get("uncounted", False)


def recount(entry: dict | None, count) -> dict:
    """*entry* with another count and the date it had; ``None`` starts a new one.

    Food that is not counted and runs out stays marked, so buying it again
    brings back "not counted". Otherwise it would come back as one portion, and
    the first dish would use up a whole packet of flour.
    """
    expires_on = None if entry is None else entry["expires_on"]
    return make_entry(count, expires_on, uncounted=is_uncounted(entry))


def expiry_status(expires_on, today: date | None = None):
    """Classify a stored expiry date: expired / expiring_soon / fresh / None.

    ``None`` in means ``None`` out — most ingredients carry no date, and that is
    not the same as "fresh". An unparseable date is treated as no date rather
    than as an error: the value came off disk, where it may have been typed by
    hand.
    """
    if expires_on is None:
        return None
    if not isinstance(expires_on, date):
        try:
            expires_on = date.fromisoformat(expires_on)
        except (TypeError, ValueError):
            return None
    days = (expires_on - (today or date.today())).days
    if days < 0:
        return "expired"
    if days <= EXPIRING_SOON_DAYS:
        return "expiring_soon"
    return "fresh"


def _parse_count(raw_count, *, name: str, source: str):
    """Coerce a stored count, or ``_MISSING`` when it is unusable."""
    if raw_count is None:
        return UNCOUNTED
    if isinstance(raw_count, bool):
        return _MISSING  # JSON true/false is not a count
    if isinstance(raw_count, (int, float)):
        # Python's json module accepts the non-standard NaN/Infinity literals,
        # and both blow up int(): NaN raises ValueError, Infinity raises
        # OverflowError. That happens outside the parse guard in the caller, so
        # without this check one hand-edited value turns every fridge-backed
        # tool into an error envelope.
        if isinstance(raw_count, float) and not math.isfinite(raw_count):
            logger.warning("Ignoring non-finite count for %r in %s", name, source)
            return _MISSING
        return max(0, int(raw_count))
    logger.warning("Ignoring non-numeric count for %r in %s", name, source)
    return _MISSING


class JsonFridgeRepository:
    """Stores the fridge inventory as a JSON object of ``{name: value}``.

    A value is either a bare count (``null`` = not counted, ``0`` = known out of
    stock, ``n`` = roughly ``n`` dishes' worth) or an object carrying an expiry
    alongside it, or the mark of food that is not counted and has run out::

        {"milk": {"count": 2, "expires_on": "2026-08-01"}, "salt": null, "onion": 3,
         "flour": {"count": 0, "uncounted": true}}

    The object form is purely additive: entries with neither are still written
    as bare scalars, so an existing file round-trips with no diff.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        # Shared with every other repository — see ``src/filelock.py``.
        self.lock = data_lock

    def load(self) -> dict:
        """Load the inventory as ``{name: count}``; ``None`` means not counted.

        Expiry is stripped here — this is the shape the scoring path and every
        existing caller consume, and it has not changed. Use
        :meth:`load_entries` when the expiry matters.
        """
        return {name: entry["count"] for name, entry in self.load_entries().items()}

    def load_entries(self) -> dict:
        """Load the inventory as ``{name: {"count": …, "expires_on": … | None}}``.

        Food that is not counted and has run out also carries ``"uncounted":
        True`` (see :func:`make_entry`).

        Accepts the legacy flat-list shape and migrates it in memory (each name
        becomes one portion). The current shape is written back on the next
        save, so no explicit migration step is needed.
        """
        if not self.path.exists():
            return {}
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, ValueError, OSError) as exc:
            # OSError belongs here with the parse errors. Without it, a
            # permissions glitch on fridge.json took down every fridge-backed
            # tool with an error envelope, while the identical glitch on
            # dishes.json, aliases.json, history.json or tuning.json degraded
            # quietly — the one file in the set that hard-failed.
            logger.warning("Failed to load %s: %s", self.path.name, exc)
            return {}

        if isinstance(data, list):
            # Legacy shape: a flat list of names, each meaning "one portion".
            items = [ing.strip().lower() for ing in data if isinstance(ing, str)]
            return {
                name: {"count": 1, "expires_on": None}
                for name in dict.fromkeys(items)
            }

        if not isinstance(data, dict):
            logger.warning(
                "Ignoring %s with unexpected top-level type: %s",
                self.path.name,
                type(data).__name__,
            )
            return {}

        result: dict = {}
        for raw_name, raw_value in data.items():
            if not isinstance(raw_name, str):
                continue
            name = raw_name.strip().lower()
            if not name:
                continue

            if isinstance(raw_value, dict):
                raw_count = raw_value.get("count", 1)
                expires_on = self._parse_expiry(raw_value.get("expires_on"), name)
                uncounted = raw_value.get("uncounted") is True
            else:
                raw_count = raw_value
                expires_on = None
                uncounted = False

            count = _parse_count(raw_count, name=name, source=self.path.name)
            if count is _MISSING:
                continue
            result[name] = make_entry(count, expires_on, uncounted=uncounted)
        return result

    def _parse_expiry(self, raw, name: str):
        if raw is None:
            return None
        try:
            return date.fromisoformat(raw).isoformat()
        except (TypeError, ValueError):
            # Keep the ingredient, drop the date. Losing a known food item
            # because its date was mistyped is the worse outcome.
            logger.warning(
                "Ignoring unreadable expires_on %r for %r in %s",
                raw,
                name,
                self.path.name,
            )
            return None

    def save_entries(self, entries: dict) -> None:
        """Write ``{name: {"count": …, "expires_on": …}}`` in the compact form.

        An entry with no expiry and no mark is written as a bare scalar rather
        than ``{"count": n, "expires_on": null}``, so neither feature rewrites
        every row of an existing file.
        """
        data = {}
        for name, entry in entries.items():
            count = entry.get("count")
            extra = {
                key: entry[key] for key in ("expires_on", "uncounted") if entry.get(key)
            }
            data[name] = {"count": count, **extra} if extra else count
        atomic_write_json(self.path, data)

    def load_set(self) -> set[str]:
        """Usable ingredients only — zero-count entries are not available."""
        return {name for name, count in self.load().items() if is_available(count)}

    def save(self, ingredients: dict) -> None:
        """Persist ``{name: count}``, keeping what else is already on file.

        The count-only view is what most callers deal in, and writing it back
        verbatim would silently erase every ``expires_on``, and the mark of food
        that is not counted. Names absent from *ingredients* are removed; names
        present keep both.

        The read and the write are one load-modify-save window, so they belong
        inside the lock. It is reentrant, so a caller that already holds it is
        unaffected.
        """
        with self.lock:
            known = self.load_entries()
            self.save_entries({
                name: recount(known.get(name), count)
                for name, count in ingredients.items()
            })

    def remove_items(self, items: list[str]) -> None:
        """Atomically drop specific keys if present.

        Used by delta-rollback paths so an aborted operation only undoes its
        own additions and does not clobber concurrent writes.
        """
        if not items:
            return
        to_remove = set(items)
        with self.lock:
            entries = self.load_entries()
            remaining = {k: v for k, v in entries.items() if k not in to_remove}
            if remaining != entries:
                self.save_entries(remaining)

    def consume(self, names: list[str]) -> dict:
        """Consume one portion of each name present and available.

        Returns ``{name: previous_count}`` for the entries actually changed, so
        the caller can report what moved. Food that is not counted and
        already-zero entries are not changed and are not reported. An entry
        that reaches 0 keeps its expiry date, although that food is gone:
        :meth:`restore` puts the same portion back, and needs it.

        The whole decrement lands in one locked load-modify-save, so there is
        no half-applied state for a caller to compensate for — which is why
        this has no rollback counterpart.
        """
        if not names:
            return {}
        with self.lock:
            entries = self.load_entries()
            previous: dict = {}
            for name in names:
                entry = entries.get(name)
                if entry is None:
                    continue
                count = entry["count"]
                new_count = consume_one(count)
                if new_count != count:
                    previous[name] = count
                    entry["count"] = new_count
            if previous:
                self.save_entries(entries)
            return previous

    def consumable(self, names: list[str]) -> list[str]:
        """The names :meth:`consume` would change, without changing anything.

        The cook handler records them with the cook, under the same lock as the
        consume that follows, so that taking the cook back later can put back
        exactly what it took.
        """
        entries = self.load_entries()
        return [
            name for name in names
            if name in entries and consume_one(entries[name]["count"]) != entries[name]["count"]
        ]

    def restore(self, names: list[str], *, max_count: int) -> dict:
        """Put back one portion of each name: the undo of :meth:`consume`.

        A name that comes twice gets two: the cook took one under each of two
        names that were merged afterwards. Returns ``{name: (before, after)}``
        for the entries changed, where a *before* of ``None`` marks a name that
        was no longer in the fridge and comes back with what is put back. Food
        that is not counted is left alone, also once it has run out, and a count
        already at *max_count* stays there. Expiry dates on file are kept.
        """
        if not names:
            return {}
        with self.lock:
            entries = self.load_entries()
            changed: dict = {}
            for name in names:
                entry = entries.get(name)
                if entry is None:
                    entries[name] = {"count": 1, "expires_on": None}
                    changed[name] = (None, 1)
                    continue
                count = entry["count"]
                if is_uncounted(entry) or count >= max_count:
                    continue
                before = changed[name][0] if name in changed else count
                changed[name] = (before, count + 1)
                entry["count"] = count + 1
            if changed:
                self.save_entries(entries)
            return changed
