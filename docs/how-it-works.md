# How Meal Manager works

The inside view, for developers and the curious: why the plugin is built the way it is, every feature in detail, the tools the agent calls, the project layout and the files it keeps. What it does and how to use it are in the [README](../README.md); how to work on it is in [CONTRIBUTING.md](../CONTRIBUTING.md).

## Design Philosophy: A Deterministic Core with a Conversational Shell

Traditional meal-planning apps fail in two ways. Some turn the user into a data-entry clerk, demanding constant manual input until the user abandons the system. Others hand so much control to an AI that behavior becomes unpredictable — suggestions change meaning between sessions, state drifts quietly, and users lose the trust that makes the tool useful.

meal-manager resolves this by separating concerns cleanly. The LLM acts as a **semantic translator** at the boundary: it interprets natural-language intent ("we had carbonara tonight", "add lasagna to my recipes") and maps it onto a typed, validated tool call. The plugin's core is a **deterministic state machine** — scoring, inventory updates, recipe storage, DII session transitions, and persistence are all pure, testable Python code with explicit constants and no model round-trips.

The result is a system that offers the user the freedom of conversation while guaranteeing the consistency of code. Ambiguity is resolved once, at the edge. Every decision past that edge is reproducible, auditable, and cheap.

**The LLM is a Translator, Not a Judge.** The model interprets user intent and maps it onto a tool schema. It does not rank meals, decide whether an ingredient is essential, or track session state — those belong to deterministic Python modules. This line stays fixed when the underlying model changes, the prompt drifts, or the user rephrases the same request two different ways.

**Ambiguity Stops at the Schema.** Free-text input is welcome in conversation; past the tool boundary, every argument is typed, normalized, and explicit. Schemas refuse fuzzy values — the LLM must commit to a concrete `dish_name`, a concrete `action` enum, a concrete `is_essential` boolean. The cost of interpretation is paid once, at parse time, and never re-paid by downstream logic. The database stays clean by construction, not by convention.

**Reproducibility as User Trust.** Given identical fridge contents, recipe catalog, cooking history, and tuning state, the plugin always produces identical suggestions in identical order. The scoring model itself — essentials act as a gate (a dish is either cookable or it is not), and the ingredient signal is the count of optional ingredients in stock capped at `OPTIONAL_CAP` — along with the 2-day cooldown and the 14-day recency cap, are explicit constants and control flow in source, not emergent model output. The match/recency blend starts at 60/40 and self-adjusts *slowly and deterministically* as meals are cooked: a bounded online learner (`src/tuning.py`) nudges the availability weight one small, hysteresis-gated step per cook, never randomly and always within a fixed band. Suggestions therefore remain reproducible **given the state files** — the learned weight lives in `data/tuning.json` alongside the rest, every state transition can be replayed, and the current blend is inspectable at any time via `get_tuning_state`.

**Tokens Are a Cost, Not a Feature.** Work the code can do does not belong in the prompt. Ranking, session state, ingredient normalization, and persistence run in microseconds without a model round-trip. The result is a plugin that is cheap to run, fast to respond, testable without mocking an LLM, and structurally incapable of hallucinating itself into an inconsistent state.

---

## Features in detail

- **Smart Meal Suggestions** — Ranks every dish in the catalog using a weighted scoring algorithm that combines ingredient availability with cooking recency (starting at a 60/40 blend). Availability is measured over *optional* ingredients only: essentials are a gate, since a dish missing one is not offered at all. Dishes cooked fewer than 2 days ago are automatically excluded.
- **Adaptive Suggestion Weights** — The availability/recency blend self-adjusts with use. Each cooked meal feeds a bounded, deterministic online learner (no background job, no randomness) that nudges the weighting toward whatever has been ranking your actual choices best. The current blend, when it last changed, and the learning status are inspectable at any time via `get_tuning_state`, and a fresh install behaves exactly like the classic 60/40 blend until enough meals accumulate.
- **Unlock-Ranked Shopping List** — Identifies ingredients that, once purchased, unlock entirely new dishes, ranked by the size of the smallest basket that actually gets you to a meal, then by how many dishes each ingredient reaches at that size, then by projected score. Every field on a row describes the same basket, so a row never advertises a meal its own basket cannot buy. Defaults to single-ingredient unlocks; raise `max_missing` to 2-3 when the fridge is nearly empty and no one-item unlock exists.
- **What a Dish Still Needs** — `get_missing_for_dish` answers "can I make this tonight?" for a named dish, splitting what is missing into blocking essentials and score-only optionals.
- **Fridge Inventory Management** — Add, remove, or set ingredients as you shop or cook, tracked as approximate portion counts rather than an all-or-nothing list. Food that goes a little at a time, in a different amount in each dish (salt, oil, flour, sugar), is not counted: no cook uses it up, and it stays in stock until the user says it has run out. Ingredient and dish names are normalized to lowercase for consistent matching.
- **Cooking History Tracking** — Logs cooked meals with ISO dates, including backdated ones, as an append-only event log. The one-date-per-dish view the suggestion engine uses is computed from that log, so backdating cannot rewind the cooldown on something you made this morning — recording a forgotten meal from last month simply adds an older event that the projection ignores. `list_cooking_history` answers "when did I last cook this?" and "how often do I make it?", and taking an entry back retracts it rather than destroying it, so the record of what you actually cooked stays intact. History keys are normalized to lowercase on load, so comparisons are case-insensitive.
- **Portion Accounting on Cook** — When a meal is registered as cooked, one portion of each essential ingredient is consumed from the fridge. An ingredient you had plenty of stays available; one that runs out is remembered as out of stock rather than silently deleted. If the meal didn't happen after all, taking it back can put those portions back.
- **Essential vs. Optional Ingredients** — Recipes distinguish between must-have ingredients (required to cook) and nice-to-have ingredients (boost the suggestion score but are not blocking).
- **Cooking Instructions** — Recipes can carry free-form cooking steps alongside their ingredients. `set_dish_instructions` records or clears them, `get_dish_recipe` reads the whole recipe back, and editing a dish's ingredients leaves the steps untouched.
- **Ingredient Aliases** — "tomato", "tomatoes" and "roma tomato" stop being three different things. `merge_ingredient_alias` rewrites the catalog and fridge once to use a single canonical name, then remembers the alias so anything you type later canonicalizes itself. Where a recipe listed both spellings, essential wins over optional; where the fridge held both, the counts add up under the same per-ingredient ceiling any other update respects, and the earlier of the two expiry dates carries over, so a merge doesn't lose a date you recorded. Only a name that had run out brings no date when there is some under the other, because its date was for food that is gone. If a name you merged turns up in your data again, say after a hand edit or restoring an old copy of one file, merging it once more cleans it up by the same rules. A new name that is a stored one in another form ("tomato" next to "tomatoes", "calabacin" next to "calabacín") is turned down before anything is saved, with the stored name to use instead, so most splits never start. A name that was merged into the new one doesn't count, so one left behind never blocks the name you kept.
- **Expiry Awareness** — Fridge entries can carry a `expires_on` date. `list_fridge` reports what is expiring within three days and what has already passed. Expired items are flagged, never removed — the date is your estimate, not ground truth, and deleting your food is not a call the tool gets to make. A date goes with the food it was for: once that has run out it is no longer reported, and what you buy next starts with no date until you give one.
- **Dynamic Ingredient Interface (DII)** — Interactive, stateful ingredient selection via plain text conversation. A "probability funnel" reveals ranked ingredient suggestions one at a time. The agent interprets free-text user responses (e.g. "yes", "skip", "add X") to drive add/skip/remove/manual-add controls. Removing an essential ingredient, or clearing the selection, triggers a recalculation signal so the agent can re-evaluate suggestions.

---

## The tools

The plugin is loaded by a Hermes agent via the `register(ctx)` entry point in `__init__.py`. It registers twenty-seven tools:

| Tool | Purpose |
|---|---|
| `get_meal_suggestions` | Returns a ranked list of dishes you can cook right now |
| `get_quick_shopping_list` | Returns purchases that unlock new dishes, cheapest real unlock first |
| `get_missing_for_dish` | Reports what one named dish is still missing, split into essentials and optionals |
| `get_tuning_state` | Reports the current self-adjusted availability/recency blend, when it last changed, and learning status |
| `update_fridge_inventory` | Adds, removes, or sets fridge ingredients and their portion counts |
| `register_cooked_meal` | Logs a dish as cooked (today or a given date) and consumes one portion of each essential |
| `delete_history_entry` | Undo for `register_cooked_meal` — retracts the most recent cook of a dish (or, with `date`, the cook of that day), and with `restore_fridge` puts back what that cook took from the fridge |
| `list_cooking_history` | Lists recorded cook events, newest first — "when did I last cook X?" |
| `list_fridge` | Returns the current fridge contents with portion counts, expiry dates, and what needs using up |
| `list_dishes` | Lists every recipe in the catalog with its essential and optional ingredients |
| `add_dish` | Adds a new recipe to the catalog |
| `add_dishes_batch` | Adds multiple recipes in a single call |
| `delete_dish` | Removes a recipe from the catalog |
| `edit_dish` | Replaces the ingredients of an existing dish |
| `set_dish_instructions` | Sets or clears the cooking steps for a dish |
| `get_dish_recipe` | Returns a dish's full recipe: essentials, optionals, and instructions |
| `merge_ingredient_alias` | Merges two spellings of one ingredient across the catalog and fridge |
| `list_ingredient_aliases` | Lists the alias mappings recorded so far |
| `clear_fridge` | Empties the fridge completely |
| `init_ingredient_session` | Start a DII session with ranked ingredient suggestions |
| `dii_add_suggested` | Accept the current ingredient suggestion and reveal the next |
| `dii_skip_suggested` | Skip the current suggestion and reveal the next |
| `dii_remove_ingredient` | Remove an ingredient (signals recalculation if essential) |
| `dii_add_manual` | Manually add a user-typed ingredient |
| `dii_clear_all` | Clear all selected ingredients from the session |
| `finalize_ingredient_session` | Commit session results to fridge and/or dish catalog |
| `dii_get_state` | Get current DII session state without modifying it |

All handlers follow the signature `def handler(args: dict, **kwargs) -> str` and return JSON strings.

See [`skill.md`](../skill.md) for the instructions on when and how an AI assistant should invoke each tool, and [`references/dii.md`](../references/dii.md) for the DII guide it reads before building a dish step by step.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.12+ |
| Runtime dependencies | None (standard library only) |
| Development tooling | `mypy` and `coverage` (run in CI), `ruff` (local only) — never imported by plugin code |
| Data Storage | Local JSON files (`data/`) |
| Architecture | Official Hermes plugin (`plugin.yaml` + `register(ctx)`) |
| Data Modeling | Python `dataclasses` |

---

## Project Structure

```
meal-manager/
├── src/
│   ├── __init__.py            # atomic_write_json and unreadable_json helpers; re-exports data_lock
│   ├── filelock.py            # Cross-process advisory lock over the whole data directory
│   ├── dish.py                # Dish dataclass — recipe model (essential/optional ingredients)
│   ├── suggestion.py          # Scoring engine — ranks dishes by availability + recency
│   ├── shopping.py            # Shopping suggestions — near-miss unlock logic, cheapest basket first
│   ├── tuning.py              # Online learner — self-adjusts the availability/recency blend
│   ├── history_event.py       # CookingEvent dataclass — one recorded cook, pure data
│   ├── similar_names.py       # Spots a new ingredient name that is a stored one in another form
│   ├── handlers/              # One module per registered tool (NAME, SCHEMA, HANDLER)
│   │   ├── __init__.py                     # iter_tools() walks the package and yields each triple
│   │   ├── _common.py                      # Shared helpers (tool_handler decorator, normalization, input limits)
│   │   ├── get_meal_suggestions.py         # Rank cookable dishes by availability and recency
│   │   ├── get_quick_shopping_list.py      # Purchases that unlock new dishes, cheapest basket first
│   │   ├── get_missing_for_dish.py         # What one named dish is still missing
│   │   ├── get_tuning_state.py             # Read-only report of the self-adjusted suggestion weights
│   │   ├── update_fridge_inventory.py      # Add, remove, or set fridge ingredients and portion counts
│   │   ├── register_cooked_meal.py         # Log a dish as cooked and consume one portion of each essential
│   │   ├── delete_history_entry.py         # Retract a cook of a dish (the latest, or one day's)
│   │   ├── list_cooking_history.py         # List recorded cook events, newest first
│   │   ├── list_fridge.py                  # Return the current fridge contents with portion counts
│   │   ├── add_dish.py                     # Add a new recipe to the catalog
│   │   ├── add_dishes_batch.py             # Add multiple recipes in a single call
│   │   ├── delete_dish.py                  # Remove a recipe from the catalog
│   │   ├── edit_dish.py                    # Replace the ingredient list of an existing recipe
│   │   ├── set_dish_instructions.py        # Set or clear a dish's cooking steps
│   │   ├── get_dish_recipe.py              # Return one dish's essentials, optionals, and steps
│   │   ├── merge_ingredient_alias.py       # Merge two spellings of one ingredient
│   │   ├── list_ingredient_aliases.py      # List the alias mappings recorded so far
│   │   ├── clear_fridge.py                 # Empty the fridge inventory
│   │   ├── init_ingredient_session.py      # Start a DII session with ranked suggestions
│   │   ├── dii_add_suggested.py            # Accept the current DII suggestion and reveal the next
│   │   ├── dii_skip_suggested.py           # Skip the current DII suggestion and reveal the next
│   │   ├── dii_remove_ingredient.py        # Remove a DII ingredient (flags recalc if essential)
│   │   ├── dii_add_manual.py               # Add a user-typed ingredient to the DII session
│   │   ├── dii_clear_all.py                # Clear all selected ingredients in the DII session
│   │   ├── dii_get_state.py                # Read-only DII session state query
│   │   └── finalize_ingredient_session.py  # Commit the DII session to fridge and/or dish catalog
│   ├── repositories/          # Persistence layer behind Protocol seams
│   │   ├── __init__.py        # Singletons + configure(data_dir)
│   │   ├── base.py            # Dish / Fridge / History / Alias / Tuning repository Protocols
│   │   ├── json_dish.py       # Recipe catalog persistence (data/dishes.json)
│   │   ├── json_fridge.py     # Fridge inventory persistence (data/fridge.json)
│   │   ├── json_history.py    # Cooking-event log persistence (data/history.json)
│   │   ├── json_alias.py      # Ingredient alias map persistence (data/aliases.json)
│   │   └── json_tuning.py     # Online-learner state persistence (data/tuning.json)
│   └── dii/                   # Dynamic Ingredient Interface
│       ├── __init__.py        # Public API + configure(session_dir)
│       ├── session.py         # DIISession dataclass + serialization
│       ├── store.py           # In-memory map mirrored to data/sessions/ with TTL
│       ├── engine.py          # Pure mutations on a DIISession
│       ├── presenter.py       # LLM-facing response shape
│       └── finalizer.py       # Commits a session via injected repositories
├── data/                      # Not in the repository: the tools create each file when first needed
│   ├── dishes.json            # Recipe catalog (dishes with ingredients and optional instructions)
│   ├── fridge.json            # Fridge inventory (ingredient → portion count or {count, expires_on})
│   ├── history.json           # Cooking history (append-only log of cook events)
│   ├── aliases.json           # Ingredient aliases (alias → canonical), from the first merge on
│   ├── tuning.json            # Online-learner state for the suggestion blend
│   ├── sessions/              # DII session backups for crash recovery
│   └── .lock                  # Advisory cross-process lock for the whole data directory
├── .githooks/
│   └── pre-commit             # Both suites before every commit (git config core.hooksPath .githooks)
├── .github/
│   ├── assets/                # README banner and social preview, light and dark, and make_banner.py that draws them
│   ├── dependabot.yml         # Weekly updates for the pinned GitHub Actions
│   └── workflows/
│       ├── tests.yml          # CI — tests, types (mypy), and coverage jobs behind a ci-complete gate
│       └── semantic-diff-weaver.yml  # Advisory review comment on each pull request; gates nothing
├── docs/
│   └── how-it-works.md        # This file: the design, the tools, every feature in detail, the data files
├── plugin.yaml                # Hermes plugin manifest (name, version, provided tools)
├── pyproject.toml             # Tool configuration only (mypy, ruff) — no [project] table
├── __init__.py                # Plugin entry point — register(ctx, *, data_dir=None)
├── test_unit.py               # Unit tests for domain logic modules
├── test_integration.py        # Integration smoke test
├── skill.md                   # Prompt instructions defining when/how to call each tool
├── references/
│   └── dii.md                 # The DII guide: a file of the same skill, read only before a DII session
├── AGENTS.md                  # Repository guidance for agentic coding work
├── CLAUDE.md                  # Development guidelines for Claude Code
├── CONTRIBUTING.md            # Working on the plugin: checkout, tests, hook, CI
├── LICENSE                    # GPLv3 license text
├── SECURITY.md                # How to report a vulnerability, and what is in scope
└── README.md                  # Project overview and usage guide
```

---

## Data Format Reference

**`data/dishes.json`** — Recipe catalog:

```json
{
  "dishes": [
    {
      "name": "rice with chicken",
      "ingredients": {
        "rice": true,
        "chicken": true,
        "peppers": false
      },
      "instructions": "Brown the chicken, add the rice, simmer 20 minutes."
    }
  ]
}
```

- `true` = essential ingredient (must be in the fridge to cook the dish). Essentials are a gate, not a score: a dish missing one is never suggested, so they contribute nothing to the ranking of the dishes that *are* offered.
- `false` = optional ingredient. Each optional you actually have in the fridge raises the dish's score, up to `OPTIONAL_CAP` (3) of them; declaring an optional you lack costs nothing. Describing a recipe more thoroughly can therefore only help it, never hurt it.
- `instructions` is optional free-form text, capped at 20,000 characters. The key is written only when instructions are actually set, so a catalog without them round-trips byte-identically. Clearing them (passing `null` or a blank string) removes the key rather than storing an empty string.
- Legacy `prep_time` fields are ignored on load and are not written back.

**`data/fridge.json`** — Fridge inventory, as ingredient name → portion count:

```json
{"potatoes": 2, "eggs": 6, "olive oil": null, "rice": 0,
 "milk": {"count": 2, "expires_on": "2026-08-01"},
 "flour": {"count": 0, "uncounted": true}}
```

- `n > 0` = approximately `n` dishes' worth on hand. Cooking a dish consumes one portion of each of its essentials.
- `null` = not counted: there is some, and cooking does not decrement it. For food that goes a little at a time (salt, oil, flour), of which nobody can say how many portions are left.
- `0` = known to be out of stock. Kept deliberately — "ran out" is more informative than "never had it", and `list_fridge` reports these separately under `out_of_stock`.
- An entry may instead be an object carrying an expiry date alongside the count. Entries with no expiry stay bare scalars, so adding this feature does not rewrite files that do not use it. An unreadable date costs the date, not the ingredient. Food that runs out keeps its date on file, because taking back a cook can put that food back, but `list_fridge` doesn't report it and the next purchase forgets it.
- `"uncounted": true` marks food that is not counted and has run out, so that buying it again brings `null` back instead of one portion. It is written only next to a `0`, and setting a number clears it. An older version of the plugin reads the entry as out of stock and drops the mark the next time it saves.
- A stored count is capped at `MAX_PORTION_COUNT` (99). The ceiling bounds the stored total rather than the number sent in one call, so repeated restocking clamps at 99 instead of walking past it, and an out-of-band count in a hand-edited file is normalized the next time it is merged.

> **Format change.** `fridge.json` was previously a flat array of names (`["potatoes", "eggs", "rice"]`). Existing files are migrated automatically the first time they are loaded — each name becomes one portion — and rewritten in the new shape on the next save. No manual migration step is required, and every shape is accepted indefinitely.

**`data/history.json`** — Cooking history, as an append-only event log:

```json
{
  "schema_version": 2,
  "events": [
    {
      "id": "cook_9f2c1e...",
      "dish_name": "rice with chicken",
      "cooked_on": "2026-04-02",
      "recorded_at": "2026-04-02T19:14:03+00:00",
      "backfilled": false,
      "retracted_at": null,
      "consumed": ["rice", "chicken"]
    }
  ]
}
```

- The one-date-per-dish view the suggestion engine consumes is a *projection*: the latest `cooked_on` per dish, with retracted events excluded. Because it takes a maximum, an older event can never displace a newer one.
- `backfilled` marks a cook recorded after the fact. Backdated cooks still consume from the fridge but skip the learning update, since the decision they replay never happened.
- `retracted_at` marks an entry the user took back. The row survives and stays visible through `list_cooking_history`; it just stops counting. Only a rolled-back cook — one whose fridge consumption failed — is hard-deleted, because it never happened at all.
- `consumed` lists the fridge items the cook took a portion of. Taking the cook back with `restore_fridge` puts exactly those back. The names stay as they were that day: if one has been merged into another since, its portion goes back under the name that was kept. Cooks recorded before this field existed have none, and nothing is put back for them. An older version of the plugin cannot read a history that has it.

> **Format change.** `history.json` was previously a flat `{"dish name": "2026-04-02"}` object. Existing files are migrated in memory on load (one event per entry, with ids derived deterministically so re-migrating never duplicates a row) and rewritten in the new shape on the next write.

**`data/aliases.json`** — Ingredient aliases (created lazily on the first merge):

```json
{"tomatoes": "tomato", "roma tomato": "tomato"}
```

- A flat `alias → canonical` map, consulted at the tool boundary so input spelled the old way lands on the canonical name. It is consulted again for names noted before a merge and written after it: what a cook took from the fridge, when that cook is taken back, and the ingredients of a DII session that was open. No alias ever points at another alias, so resolution is a single hop.

**`data/tuning.json`** — Online-learner state for the availability/recency blend (created lazily on the first learning event):

```json
{
  "version": 2,
  "candidates": [0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80],
  "S": {"0.60": 6.0, "...": "discounted reward sum per candidate"},
  "C": {"0.60": 10.0, "...": "discounted observation count per candidate"},
  "observations": 0,
  "deployed_match_weight": 0.60,
  "deployed_time_weight": 0.40
}
```

- `deployed_match_weight` / `deployed_time_weight` are the currently deployed availability/recency weights (they sum to 1.0).
- `last_change` appears once the deployed weight first moves, for example `{"on": "2026-11-09", "dish": "lentil soup", "observations": 20, "from_match_weight": 0.60, "to_match_weight": 0.40}`. Only the latest move is kept. `get_tuning_state` reports it, so the agent can say why suggestions changed.
- A missing or corrupt file falls back to a fresh initialized state, reproducing the classic 60/40 blend.
- The state carries a `version`. When the scoring geometry changes, the version is bumped and any file written under the old geometry is discarded on load — accumulated reward mass from a different score model is not comparable. The learner simply restarts from the 60/40 anchor.

**A damaged file** (not valid JSON, say after a broken hand edit) is read as empty rather than taking the plugin down, and `list_dishes` and `list_fridge` say so. The next write keeps it next to the new one as `<name>.unreadable-<UTC time>` instead of writing over it, so whatever it held can be recovered by hand. The cooking history goes one step further: a `history.json` that parses but cannot be used, which one date typed by hand is enough for, is kept the same way. The tools that read the history then say so, because the suggestions no longer know what was cooked recently.
