"""Online self-tuning of the suggestion engine's availability/recency blend.

Pure functions only — no file I/O, no locking, no randomness. Persistence
lives in ``repositories/json_tuning.py``; the cook handler owns the lock and
the read-modify-write sequence. This module just defines the learner math.

The learner searches a small grid of availability-weight candidates ``w`` (the
recency weight is always ``1 - w``, so there is a single free parameter). It is
online, event-driven, and full-information: every cooked meal replays the
decision that was in effect at that moment and rewards every candidate by how
highly it would have ranked the dish the user actually chose. A discounted
grid learner is the right tool for one free parameter and one noisy observation
per event — no optimizer, no daemon, no external libraries.

Determinism: given a state file, the output is fully reproducible. There is no
randomness anywhere in this module.
"""

import math
from datetime import date

from .suggestion import RECENCY_CAP_DAYS, score_components

# ---------------------------------------------------------------------------
# Hyperparameters (module constants — there is no external config surface)
# ---------------------------------------------------------------------------

CANDIDATES = [0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80]
PRIOR_W = 0.60              # anchor; equals today's DEFAULT_MATCH_WEIGHT
BAND = (0.35, 0.80)         # hard clamp: never deploy w outside this
GAMMA = 0.98               # forgetting factor (~50-event effective window)
PRIOR_STRENGTH = 10.0       # pseudo-observations backing the prior
PRIOR_REWARD_ANCHOR = 0.60  # seed reward for the anchor candidate
PRIOR_REWARD_OTHER = 0.50   # seed reward for all other candidates
MIN_OBSERVATIONS = 20       # cold start: below this, always deploy PRIOR_W
HYSTERESIS_MARGIN = 0.03    # don't switch deploy unless clearly better
MIN_REWARD_SPREAD = 1e-9    # skip events whose reward is identical for all candidates

VERSION = 2


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _key(w) -> str:
    """Fixed-format candidate key so JSON round-trips are stable."""
    return f"{float(w):.2f}"


def _clamp_to_band(w: float) -> float:
    return min(max(w, BAND[0]), BAND[1])


def _mean(state: dict, key: str) -> float:
    """Discounted mean reward for a candidate; 0.0 if it has no mass yet."""
    count = state["C"].get(key, 0.0)
    if count <= 0:
        return 0.0
    return state["S"].get(key, 0.0) / count


# ---------------------------------------------------------------------------
# State construction / validation
# ---------------------------------------------------------------------------

def initialize_state() -> dict:
    """Fresh state: prior-seeded, anchor deployed, zero real observations.

    Every candidate gets ``C = PRIOR_STRENGTH`` pseudo-observations. The anchor
    is seeded with a slightly higher reward so it is the initial argmax; the
    forgetting factor makes this seed fade as real data accumulates.
    """
    S: dict[str, float] = {}
    C: dict[str, float] = {}
    for w in CANDIDATES:
        key = _key(w)
        C[key] = PRIOR_STRENGTH
        if key == _key(PRIOR_W):
            S[key] = PRIOR_STRENGTH * PRIOR_REWARD_ANCHOR
        else:
            S[key] = PRIOR_STRENGTH * PRIOR_REWARD_OTHER
    return {
        "version": VERSION,
        "candidates": list(CANDIDATES),
        "S": S,
        "C": C,
        "observations": 0,
        "deployed_match_weight": PRIOR_W,
        "deployed_time_weight": round(1 - PRIOR_W, 4),
    }


def validate_state(raw) -> dict:
    """Return *raw* if it has the expected shape and candidate set.

    Anything unexpected (wrong type, missing field, mismatched candidate set,
    non-numeric mass) falls back to a fresh :func:`initialize_state`, so a
    corrupt file behaves exactly like a missing one.
    """
    if not isinstance(raw, dict):
        return initialize_state()

    if raw.get("version") != VERSION:
        return initialize_state()

    candidates = raw.get("candidates")
    S = raw.get("S")
    C = raw.get("C")
    observations = raw.get("observations")

    if not isinstance(candidates, list) or not isinstance(S, dict) or not isinstance(C, dict):
        return initialize_state()
    if not isinstance(observations, int) or isinstance(observations, bool):
        return initialize_state()

    expected_keys = {_key(w) for w in CANDIDATES}
    # Every candidate is arithmetic input: ``select_deployed`` compares it
    # against BAND and ``compute_rewards`` blends with it. Filtering the
    # non-numeric entries out of this check instead of rejecting them let a
    # list that merely *contained* the right values validate, and the junk then
    # raised a TypeError deep inside select_deployed — swallowed by the cook
    # handler's best-effort guard, so the learner froze silently and forever.
    # Duplicates collapse in a set the same way, so they are rejected here too.
    got_keys: set[str] = set()
    for w in candidates:
        if not isinstance(w, (int, float)) or isinstance(w, bool):
            return initialize_state()
        if not math.isfinite(w):
            return initialize_state()
        key = _key(w)
        if key in got_keys:
            return initialize_state()
        got_keys.add(key)
    if got_keys != expected_keys:
        return initialize_state()
    if set(S.keys()) != expected_keys or set(C.keys()) != expected_keys:
        return initialize_state()
    for key in expected_keys:
        for mass in (S[key], C[key]):
            if not isinstance(mass, (int, float)) or isinstance(mass, bool):
                return initialize_state()
            # NaN/Infinity survive an isinstance check but poison the learner
            # silently: every NaN comparison is False, so the hysteresis test in
            # select_deployed can never fire again and the weight freezes with
            # no error anywhere. Treat non-finite mass as corruption.
            if not math.isfinite(mass):
                return initialize_state()

    return raw


# ---------------------------------------------------------------------------
# One learning event
# ---------------------------------------------------------------------------

def compute_rewards(cooked_name, dishes, fridge_set, days_map, candidates):
    """Reward every candidate by how highly it ranked the cooked dish.

    Uses the pre-cook fridge/history snapshot. Returns ``None`` to signal
    "skip this event" when it says nothing about ``w``: the cooked dish could
    not have been suggested (not cookable), fewer than two dishes can be
    ranked, the dish dropped out of every ranking, or every candidate would
    get the same reward. Otherwise returns ``{candidate_key: reward}`` where
    reward is ``(N - pos) / (N - 1)`` over the ``N`` ranked dishes — top rank
    -> 1.0, bottom rank -> 0.0.
    """
    cookable = [d for d in dishes if d.can_cook_with(fridge_set)]
    if not any(d.name == cooked_name for d in cookable):
        return None
    if len(cookable) < 2:
        return None

    # Both score terms depend only on the fridge/history snapshot, never on w,
    # so compute them once and blend per candidate. Re-running the full ranking
    # once per candidate would walk every dish's ingredients nine times over.
    # Dishes gated out entirely (cooldown, no ingredients) drop here, which is
    # exactly what suggest_dishes does with their zero score.
    scored: list[tuple[str, tuple[float, float]]] = []
    for dish in cookable:
        days = days_map.get(dish.name, RECENCY_CAP_DAYS)
        components = score_components(dish, fridge_set, days)
        if components is not None:
            scored.append((dish.name, components))

    # The reward is a normalized rank, so the denominator has to be the size of
    # the ranking the dish was actually placed in — ``scored``, not every
    # cookable dish. Dishes gated out by the cooldown never appear in any
    # candidate's ranking, so counting them stretched the scale and pushed every
    # reward toward 1.0 whenever the catalog was mostly on cooldown. A
    # single-entry ranking says nothing about ``w`` (and would divide by zero).
    N = len(scored)
    if N < 2:
        return None

    rewards: dict[str, float] = {}
    found_any = False
    for w in candidates:
        time_weight = 1 - w
        ranking = []
        for name, (match, recency) in scored:
            score = w * match + time_weight * recency
            if score > 0:
                ranking.append((name, score))
        ranking.sort(key=lambda item: item[1], reverse=True)
        pos = N  # dishes scoring 0 are dropped from the ranking -> bottom
        for index, (name, _score) in enumerate(ranking):
            if name == cooked_name:
                pos = index + 1
                found_any = True
                break
        rewards[_key(w)] = (N - pos) / (N - 1)
    # If the cooked dish scored 0 for *every* candidate it was dropped from all
    # rankings (cooldown gate or empty-ingredient dish — both weight-independent).
    # That carries no discriminating signal, so skip the event like N<2 rather
    # than feeding a uniform all-zero reward that only discounts accumulated mass.
    if not found_any:
        return None
    # A reward vector identical for every candidate cannot discriminate between
    # weights, yet applying it would still discount accumulated mass by GAMMA and
    # shrink the spread the learner has built up. Skip such events, exactly as
    # the found_any guard above skips weight-independent zero rankings.
    if max(rewards.values()) - min(rewards.values()) < MIN_REWARD_SPREAD:
        return None
    return rewards


def apply_update(state: dict, rewards: dict) -> dict:
    """Apply the discounted update for every candidate. Pure — returns a new
    state dict and never mutates its input."""
    S = dict(state["S"])
    C = dict(state["C"])
    for key, reward in rewards.items():
        S[key] = GAMMA * S.get(key, 0.0) + reward
        C[key] = GAMMA * C.get(key, 0.0) + 1
    new_state = dict(state)
    new_state["S"] = S
    new_state["C"] = C
    new_state["observations"] = state.get("observations", 0) + 1
    return new_state


def select_deployed(state: dict) -> dict:
    """Choose the deployed weight and record it.

    Cold start (below ``MIN_OBSERVATIONS``) always deploys the anchor. Once
    warm, switch to the best-mean candidate within ``BAND`` only if it beats
    the current deployed candidate by more than ``HYSTERESIS_MARGIN``.
    """
    # Copy before mutating so we honour the module's pure-function contract
    # (a caller passing a snapshot must not see its deployed_* fields change).
    state = dict(state)
    observations = state.get("observations", 0)
    candidates = state.get("candidates", list(CANDIDATES))

    if observations < MIN_OBSERVATIONS:
        deployed_w = PRIOR_W
    else:
        current_mw, _current_tw = deployed_weights(state)
        in_band = [w for w in candidates if BAND[0] <= w <= BAND[1]]
        if not in_band:
            in_band = [PRIOR_W]
        # BAND's lower bound (0.35) sits below the candidate grid (0.40+), and
        # deployed_weights clamps into BAND, so the stored weight can be a value
        # that carries no accumulated mass. _mean would report 0.0 for it and
        # every candidate would clear HYSTERESIS_MARGIN on the spot, skipping
        # the gate entirely. Compare against — and redeploy onto — the nearest
        # real candidate instead, which also walks an off-grid weight back onto
        # the grid. For a weight already on the grid this is exactly itself.
        current = min(in_band, key=lambda w: (abs(w - current_mw), w))
        best = max(in_band, key=lambda w: _mean(state, _key(w)))
        if _mean(state, _key(best)) - _mean(state, _key(current)) > HYSTERESIS_MARGIN:
            deployed_w = best
        else:
            deployed_w = current

    deployed_w = _clamp_to_band(deployed_w)
    state["deployed_match_weight"] = deployed_w
    state["deployed_time_weight"] = round(1 - deployed_w, 4)
    return state


def deployed_weights(state) -> tuple[float, float]:
    """Safe reader: ``(match_weight, time_weight)`` from *state*.

    Falls back to the prior blend if the match weight is missing or unreadable,
    and otherwise clamps it to ``BAND`` and re-derives ``time_weight = 1 - mw``.
    This guarantees the returned blend is always in-band and normalized even if
    the on-disk file was hand-edited, written by another version, or left with a
    non-summing pair (``validate_state`` does not police the deployed fields).
    """
    try:
        mw = float(state["deployed_match_weight"])
    except (KeyError, TypeError, ValueError):
        return (PRIOR_W, round(1 - PRIOR_W, 4))
    if mw != mw:  # NaN
        return (PRIOR_W, round(1 - PRIOR_W, 4))
    mw = _clamp_to_band(mw)
    return (mw, round(1 - mw, 4))


# ---------------------------------------------------------------------------
# The latest move of the deployed blend
# ---------------------------------------------------------------------------

def note_deploy_change(previous: dict, state: dict, on: str, dish: str) -> dict:
    """Record in *state* that the deployed blend moved since *previous*, if it did.

    The current weights cannot answer "why did my suggestions change?": they
    say where the blend is, not where it was. So when an update moves the
    deployed weight, the move stays on file: *on*, the ISO date of the cook
    that caused it, *dish*, the dish that cook registered, the observation
    count, and the weight before and after. Only the latest move is kept.
    Pure: returns *state* itself when the weight did not move, and a new dict
    carrying the record when it did.
    """
    before, _ = deployed_weights(previous)
    after, _ = deployed_weights(state)
    if abs(after - before) < 1e-9:
        return state
    new_state = dict(state)
    new_state["last_change"] = {
        "on": on,
        "dish": dish,
        "observations": state.get("observations", 0),
        "from_match_weight": before,
        "to_match_weight": after,
    }
    return new_state


def _is_iso_date(value: str) -> bool:
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def last_change(state) -> dict | None:
    """Safe reader: the latest recorded move of the deployed blend, or ``None``.

    The record only informs, so a malformed one (hand-edited, or written by
    another version) reads as "no change on record" instead of resetting the
    learner the way corrupt mass does in :func:`validate_state`. A weight
    outside ``BAND`` was never deployed, so it counts as malformed too.
    """
    record = state.get("last_change") if isinstance(state, dict) else None
    if not isinstance(record, dict):
        return None
    on = record.get("on")
    dish = record.get("dish")
    observations = record.get("observations")
    if not isinstance(on, str) or not _is_iso_date(on):
        return None
    if not isinstance(dish, str) or not dish.strip():
        return None
    if not isinstance(observations, int) or isinstance(observations, bool) or observations < 0:
        return None
    weights = []
    for key in ("from_match_weight", "to_match_weight"):
        w = record.get(key)
        if not isinstance(w, (int, float)) or isinstance(w, bool) or not math.isfinite(w):
            return None
        if not BAND[0] <= w <= BAND[1]:
            return None
        weights.append(float(w))
    return {
        "on": on,
        "dish": dish,
        "observations": observations,
        "from_match_weight": weights[0],
        "to_match_weight": weights[1],
    }
