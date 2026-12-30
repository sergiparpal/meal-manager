"""Integration smoke test for all 27 meal_manager tools.

The test creates a throw-away data directory under ``tempfile.gettempdir()``
and points the repositories + DII session store at it via the package-level
``configure()`` entry points. The real ``data/`` directory is never touched,
so the script is safe to run concurrently and never pollutes live state.

Usage:
    python3 test_integration.py
"""

import importlib
import json
import logging
import re
import shutil
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Bootstrap: make relative imports work when running standalone.
# We import the plugin directory as a package so that internal relative
# imports (e.g. ``from .src.repositories import dish_repo``) resolve correctly.
# ---------------------------------------------------------------------------

_PLUGIN_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_PLUGIN_DIR.parent))
_pkg = importlib.import_module(_PLUGIN_DIR.name)

_repos_mod = importlib.import_module(".src.repositories", _PLUGIN_DIR.name)
_dii_mod = importlib.import_module(".src.dii", _PLUGIN_DIR.name)
_tuning_mod = importlib.import_module(".src.tuning", _PLUGIN_DIR.name)
_handlers_common = importlib.import_module(".src.handlers._common", _PLUGIN_DIR.name)
_handlers_pkg = importlib.import_module(".src.handlers", _PLUGIN_DIR.name)

# ---------------------------------------------------------------------------
# Tmp data directory lifecycle
# ---------------------------------------------------------------------------

_DATA_FILES = ["dishes.json", "fridge.json", "history.json", "tuning.json"]
_TMP_DATA_DIR: Path | None = None


def _setup_tmp_data():
    """Create a tmp data dir, seed it, and point the package at it.

    Called once before any handler runs. ``_repos_mod.configure`` mutates
    the singleton ``path`` attributes in place, so every handler module
    that already captured ``dish_repo`` / ``fridge_repo`` / ``history_repo``
    at import time transparently starts reading/writing here.
    """
    global _TMP_DATA_DIR
    _TMP_DATA_DIR = Path(tempfile.mkdtemp(prefix="meal_manager_test_"))
    (_TMP_DATA_DIR / "sessions").mkdir(parents=True, exist_ok=True)
    _repos_mod.configure(_TMP_DATA_DIR)
    _dii_mod.configure(_TMP_DATA_DIR / "sessions")
    _seed()


def _teardown_tmp_data():
    """Remove the tmp directory entirely — nothing on disk needs restoring."""
    global _TMP_DATA_DIR
    if _TMP_DATA_DIR is not None and _TMP_DATA_DIR.exists():
        shutil.rmtree(_TMP_DATA_DIR)
    _TMP_DATA_DIR = None


# Backwards-compatible aliases so external harnesses and older recipes keep
# working without edits.
_backup = _setup_tmp_data
_restore = _teardown_tmp_data


# ---------------------------------------------------------------------------
# Seed data for a clean test environment
# ---------------------------------------------------------------------------

def _seed():
    """Write known initial state so tests are deterministic."""
    assert _TMP_DATA_DIR is not None, "_setup_tmp_data must run before _seed"

    (_TMP_DATA_DIR / "dishes.json").write_text(json.dumps({
        "dishes": [
            {
                "name": "Arroz con Pollo",
                "ingredients": {"arroz": True, "pollo": True, "pimientos": False},
            },
            {
                "name": "Tortilla de patatas",
                "ingredients": {"huevos": True, "patatas": True, "cebolla": False},
            },
        ]
    }, ensure_ascii=False), encoding="utf-8")

    (_TMP_DATA_DIR / "fridge.json").write_text(
        json.dumps(["arroz", "patatas"], ensure_ascii=False), encoding="utf-8"
    )

    (_TMP_DATA_DIR / "history.json").write_text(
        json.dumps({"tortilla de patatas": "2026-03-20"}, ensure_ascii=False),
        encoding="utf-8",
    )

    # Clean sessions on re-seed (single-test helpers may call _seed again).
    sessions = _TMP_DATA_DIR / "sessions"
    if sessions.exists():
        shutil.rmtree(sessions)
    sessions.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Assertion helper
# ---------------------------------------------------------------------------

_passed = 0
_failed = 0


def check(label: str, condition: bool, detail: str = ""):
    global _passed, _failed
    if condition:
        _passed += 1
        print(f"  PASS  {label}")
    else:
        _failed += 1
        msg = f"  FAIL  {label}"
        if detail:
            msg += f"  -- {detail}"
        print(msg)


def run(test_fn):
    """Run one test function, recording an exception as a failure.

    An unguarded call means one raised exception aborts every test after it, so
    a single mistake hides the rest of the suite. Catching here keeps the run
    going and still fails the process via the _failed counter.
    """
    global _failed
    try:
        test_fn()
    except Exception as exc:
        _failed += 1
        print(f"  FAIL  {test_fn.__name__} raised {type(exc).__name__}: {exc}")
        traceback.print_exc()


def parse(raw: str) -> Any:
    return json.loads(raw)


# ---------------------------------------------------------------------------
# Import tools (after path setup)
# ---------------------------------------------------------------------------


def _load_handler(module_suffix: str):
    """Import a handler module and return its HANDLER callable."""
    mod = importlib.import_module(f".src.handlers.{module_suffix}", _PLUGIN_DIR.name)
    return mod.HANDLER


get_meal_suggestions = _load_handler("get_meal_suggestions")
get_quick_shopping_list = _load_handler("get_quick_shopping_list")
get_missing_for_dish = _load_handler("get_missing_for_dish")
update_fridge_inventory = _load_handler("update_fridge_inventory")
register_cooked_meal = _load_handler("register_cooked_meal")
delete_history_entry = _load_handler("delete_history_entry")
list_fridge = _load_handler("list_fridge")
list_dishes = _load_handler("list_dishes")
add_dish = _load_handler("add_dish")
add_dishes_batch = _load_handler("add_dishes_batch")
delete_dish = _load_handler("delete_dish")
edit_dish = _load_handler("edit_dish")
clear_fridge = _load_handler("clear_fridge")
init_ingredient_session = _load_handler("init_ingredient_session")
dii_add_suggested = _load_handler("dii_add_suggested")
dii_skip_suggested = _load_handler("dii_skip_suggested")
dii_remove_ingredient = _load_handler("dii_remove_ingredient")
dii_add_manual = _load_handler("dii_add_manual")
dii_clear_all = _load_handler("dii_clear_all")
finalize_ingredient_session = _load_handler("finalize_ingredient_session")
dii_get_state = _load_handler("dii_get_state")
get_tuning_state = _load_handler("get_tuning_state")
set_dish_instructions = _load_handler("set_dish_instructions")
get_dish_recipe = _load_handler("get_dish_recipe")
list_cooking_history = _load_handler("list_cooking_history")
merge_ingredient_alias = _load_handler("merge_ingredient_alias")
list_ingredient_aliases = _load_handler("list_ingredient_aliases")

# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_list_fridge():
    print("\n-- list_fridge --")
    result = parse(list_fridge({}))
    check("returns the in_stock/out_of_stock shape",
          set(result) == {"in_stock", "out_of_stock", "expiry", "expiring_soon",
                          "expired"}, f"got {result}")
    check("no expiry recorded for the seeded legacy file",
          result["expiry"] == {} and result["expiring_soon"] == []
          and result["expired"] == [], f"got {result}")
    in_stock = result["in_stock"]
    check("contains seeded items", "arroz" in in_stock and "patatas" in in_stock)
    check("has exactly 2 items", len(in_stock) == 2, f"got {in_stock}")
    check("legacy list seeded one portion each",
          in_stock == {"arroz": 1, "patatas": 1}, f"got {in_stock}")
    check("nothing out of stock yet", result["out_of_stock"] == [], f"got {result}")


def test_list_dishes():
    print("\n-- list_dishes --")
    result = parse(list_dishes({}))
    check("returns the dishes/count shape",
          set(result) == {"dishes", "count"}, f"got {result}")
    check("counts the seeded catalog", result["count"] == 2, f"got {result}")
    check("sorted by normalized name",
          [d["name"] for d in result["dishes"]] == ["arroz con pollo", "tortilla de patatas"],
          f"got {result['dishes']}")
    check("splits essentials from optionals and leaves the steps out",
          result["dishes"][0] == {
              "name": "arroz con pollo",
              "essential": ["arroz", "pollo"],
              "optional": ["pimientos"],
              "has_instructions": False,
          }, f"got {result['dishes'][0]}")


def test_list_dishes_empty_catalog():
    print("\n-- list_dishes (fresh install) --")
    # A fresh install has no dishes.json at all, which the seeded fixtures
    # cannot show. configure() repoints the repositories globally, so restore
    # them in finally:, as test_register_wires_every_tool does.
    assert _TMP_DATA_DIR is not None
    other = Path(tempfile.mkdtemp(prefix="meal_manager_empty_"))
    try:
        _repos_mod.configure(other)
        empty = parse(list_dishes({}))
        check("an empty catalog lists nothing",
              empty == {"dishes": [], "count": 0}, f"got {empty}")

        add_dish({"dish_name": "Toast", "ingredients": ["bread"], "instructions": "Toast it."})
        listed = parse(list_dishes({}))["dishes"]
        check("flags a dish that has cooking steps",
              listed == [{"name": "toast", "essential": ["bread"], "optional": [],
                          "has_instructions": True}], f"got {listed}")
    finally:
        _repos_mod.configure(_TMP_DATA_DIR)
        shutil.rmtree(other, ignore_errors=True)

    check("configuration restored for the tests that follow",
          _repos_mod.dish_repo.path == _TMP_DATA_DIR / "dishes.json",
          f"got {_repos_mod.dish_repo.path}")


def test_update_fridge_add():
    print("\n-- update_fridge_inventory (add) --")
    result = parse(update_fridge_inventory({"action": "add", "ingredients": ["pollo", "huevos"]}))
    check("returns success string", isinstance(result, str) and "error" not in result.lower())

    fridge = parse(list_fridge({}))["in_stock"]
    check("pollo added", fridge.get("pollo") == 1, f"got {fridge}")
    check("huevos added", fridge.get("huevos") == 1, f"got {fridge}")
    check("originals preserved", "arroz" in fridge and "patatas" in fridge)


def test_update_fridge_add_duplicate():
    print("\n-- update_fridge_inventory (add duplicate) --")
    result = parse(update_fridge_inventory({"action": "add", "ingredients": ["pollo"]}))
    check("returns success string", isinstance(result, str) and "error" not in result.lower(),
          f"got {result}")
    # Adding an ingredient already present now accumulates portions rather than
    # being a no-op — one more pollo means one more dish's worth.
    fridge = parse(list_fridge({}))["in_stock"]
    check("adding again accumulates portions", fridge.get("pollo") == 2, f"got {fridge}")
    # Put it back to one portion so the tests that follow see the historical state.
    update_fridge_inventory({"action": "set", "ingredients": {"pollo": 1}})
    check("set restores one portion",
          parse(list_fridge({}))["in_stock"].get("pollo") == 1)


def test_fridge_legacy_list_migrates():
    print("\n-- fridge (legacy list migrates to counts) --")
    fridge = _repos_mod.fridge_repo.load()
    check("legacy list loads as a dict", isinstance(fridge, dict), f"got {fridge}")
    check("each legacy name becomes one portion",
          fridge.get("arroz") == 1 and fridge.get("patatas") == 1, f"got {fridge}")


def test_fridge_counts_and_staples():
    print("\n-- fridge (counts, staples, set) --")
    update_fridge_inventory({"action": "add", "ingredients": {"cebolla": 3}})
    check("count is stored", _repos_mod.fridge_repo.load().get("cebolla") == 3)

    update_fridge_inventory({"action": "add", "ingredients": {"cebolla": 2}})
    check("add accumulates", _repos_mod.fridge_repo.load().get("cebolla") == 5)

    update_fridge_inventory({"action": "set", "ingredients": {"cebolla": 1}})
    check("set overwrites", _repos_mod.fridge_repo.load().get("cebolla") == 1)

    # 'pimenton' rather than 'sal': the DII tests below commit 'sal' to the
    # fridge and assert it was a fresh addition.
    update_fridge_inventory({"action": "add", "ingredients": {"pimenton": None}})
    check("null marks a staple", _repos_mod.fridge_repo.load().get("pimenton") is None)
    update_fridge_inventory({"action": "add", "ingredients": {"pimenton": 5}})
    check("adding to a staple is a no-op",
          _repos_mod.fridge_repo.load().get("pimenton") is None)

    bad = parse(update_fridge_inventory({"action": "add", "ingredients": {"x": -1}}))
    check("rejects negative counts", "error" in bad, f"got {bad}")


def test_cook_decrements_instead_of_deleting():
    print("\n-- register_cooked_meal (decrements) --")
    add_dish({"dish_name": "Count Dish", "ingredients": {"cnt_a": True, "cnt_b": True}})
    update_fridge_inventory({"action": "set",
                             "ingredients": {"cnt_a": 3, "cnt_b": None}})

    register_cooked_meal({"dish_name": "Count Dish"})
    fridge = _repos_mod.fridge_repo.load()
    check("essential is decremented, not deleted", fridge.get("cnt_a") == 2, f"got {fridge}")
    check("staple is untouched", fridge.get("cnt_b") is None, f"got {fridge}")
    check("still cookable after one cook", "cnt_a" in _repos_mod.fridge_repo.load_set())

    # Drain it and confirm the zero entry is kept and excluded from availability.
    update_fridge_inventory({"action": "set", "ingredients": {"cnt_a": 1}})
    _repos_mod.history_repo.retract_all_for_dish("count dish")
    register_cooked_meal({"dish_name": "Count Dish"})
    check("count floors at zero", _repos_mod.fridge_repo.load().get("cnt_a") == 0)
    check("zero-count entry is not available",
          "cnt_a" not in _repos_mod.fridge_repo.load_set())


def test_cook_leaves_optionals_alone():
    print("\n-- register_cooked_meal (optionals are not consumed) --")
    # The dish above has no optionals, so it could not tell a cook that spends
    # them from one that does not.
    add_dish({"dish_name": "Optional Dish",
              "ingredients": {"opt_base": True, "opt_extra": False}})
    update_fridge_inventory({"action": "set",
                             "ingredients": {"opt_base": 2, "opt_extra": 2}})

    register_cooked_meal({"dish_name": "Optional Dish"})
    fridge = _repos_mod.fridge_repo.load()
    check("essential is consumed", fridge.get("opt_base") == 1, f"got {fridge}")
    check("optional in stock is left alone", fridge.get("opt_extra") == 2, f"got {fridge}")

    delete_dish({"dish_name": "Optional Dish"})
    update_fridge_inventory({"action": "remove", "ingredients": ["opt_base", "opt_extra"]})


def test_register_cooked_meal_backdated():
    print("\n-- register_cooked_meal (backdated) --")
    from datetime import date as _date
    from datetime import timedelta as _timedelta
    add_dish({"dish_name": "Backdate Dish", "ingredients": {"bd_a": True}})
    update_fridge_inventory({"action": "set", "ingredients": {"bd_a": 2}})

    past = (_date.today() - _timedelta(days=4)).isoformat()
    result = parse(register_cooked_meal({"dish_name": "Backdate Dish", "date": past}))
    check("backdated cook succeeds", "error" not in str(result), f"got {result}")
    check("history records the given date",
          _repos_mod.history_repo.load().get("backdate dish") == past,
          f"got {_repos_mod.history_repo.load()}")
    check("fridge is still consumed",
          _repos_mod.fridge_repo.load().get("bd_a") == 1,
          f"got {_repos_mod.fridge_repo.load()}")

    future = (_date.today() + _timedelta(days=1)).isoformat()
    bad = parse(register_cooked_meal({"dish_name": "Backdate Dish", "date": future}))
    check("future date rejected", "error" in bad, f"got {bad}")
    bad2 = parse(register_cooked_meal({"dish_name": "Backdate Dish", "date": "not-a-date"}))
    check("malformed date rejected", "error" in bad2, f"got {bad2}")


def test_register_cooked_meal_backdate_preserves_newer():
    print("\n-- register_cooked_meal (backdating keeps the newer entry) --")
    from datetime import date as _date
    from datetime import timedelta as _timedelta
    add_dish({"dish_name": "Paella Reciente", "ingredients": {"pr_a": True}})
    update_fridge_inventory({"action": "set", "ingredients": {"pr_a": 10}})

    register_cooked_meal({"dish_name": "Paella Reciente"})
    today = _date.today().isoformat()
    check("today's cook recorded",
          _repos_mod.history_repo.load().get("paella reciente") == today)

    # Recording a forgotten meal from a month ago must not erase this morning's
    # cook and hand the dish back to the engine inside its cooldown window.
    old = (_date.today() - _timedelta(days=30)).isoformat()
    result = parse(register_cooked_meal({"dish_name": "Paella Reciente", "date": old}))
    check("backdated cook still succeeds", "error" not in str(result), f"got {result}")
    check("newer history entry preserved",
          _repos_mod.history_repo.load().get("paella reciente") == today,
          f"got {_repos_mod.history_repo.load()}")
    check("response explains the entry was kept",
          "more recent" in result, f"got {result}")
    check("fridge still consumed for the backdated meal",
          _repos_mod.fridge_repo.load().get("pr_a") == 8,
          f"got {_repos_mod.fridge_repo.load()}")
    check("dish stays gated by the cooldown",
          not any(s["dish"] == "paella reciente" for s in parse(get_meal_suggestions({}))),
          f"got {parse(get_meal_suggestions({}))}")

    # A genuinely older-then-newer sequence still advances normally.
    register_cooked_meal({"dish_name": "Paella Reciente"})
    check("same-day re-register is fine",
          _repos_mod.history_repo.load().get("paella reciente") == today)


def test_update_fridge_remove_ignores_counts():
    print("\n-- update_fridge_inventory (remove ignores portion counts) --")
    update_fridge_inventory({"action": "set", "ingredients": {"rm_a": 3, "rm_b": 1}})
    # Echoing back a count seen in list_fridge used to fail removal on a limit
    # that does not apply to it.
    result = parse(update_fridge_inventory({
        "action": "remove", "ingredients": {"rm_a": 500}}))
    check("removal with an out-of-range count succeeds",
          isinstance(result, str) and "removed" in result.lower(), f"got {result}")
    check("entry actually gone", "rm_a" not in _repos_mod.fridge_repo.load())
    result2 = parse(update_fridge_inventory({
        "action": "remove", "ingredients": {"rm_b": None}}))
    check("removal with a null count succeeds",
          isinstance(result2, str) and "removed" in result2.lower(), f"got {result2}")
    # 'add' and 'set' still police counts, where they do mean something.
    bad = parse(update_fridge_inventory({"action": "add", "ingredients": {"rm_c": 500}}))
    check("add still rejects out-of-range counts", "error" in bad, f"got {bad}")


def test_update_fridge_remove():
    print("\n-- update_fridge_inventory (remove) --")
    result = parse(update_fridge_inventory({"action": "remove", "ingredients": ["huevos"]}))
    check("returns success string", isinstance(result, str) and "removed" in result.lower())

    fridge = parse(list_fridge({}))
    check("huevos removed", "huevos" not in fridge["in_stock"], f"got {fridge}")
    check("remove deletes outright rather than zeroing",
          "huevos" not in fridge["out_of_stock"], f"got {fridge}")


def test_get_meal_suggestions():
    print("\n-- get_meal_suggestions --")
    # Fridge now has: arroz, patatas, pollo (huevos removed above)
    result = parse(get_meal_suggestions({}))
    check("returns a list", isinstance(result, list))
    check("arroz con pollo suggested",
          any(s["dish"].lower() == "arroz con pollo" for s in result),
          f"got {result}")
    # Tortilla needs huevos (removed), should not appear
    check("tortilla not suggested (missing huevos)", not any("tortilla" in s["dish"] for s in result))


def test_get_quick_shopping_list():
    print("\n-- get_quick_shopping_list --")
    result = parse(get_quick_shopping_list({}))
    check("returns a list", isinstance(result, list))
    # Tortilla needs huevos (one essential missing) -- should appear
    check("huevos unlocks tortilla",
          any(s["missing_ingredient"] == "huevos" for s in result),
          f"got {result}")


def test_get_quick_shopping_list_max_missing():
    print("\n-- get_quick_shopping_list (max_missing) --")
    result = parse(get_quick_shopping_list({"max_missing": 2}))
    check("returns a list", isinstance(result, list), f"got {result}")
    check("rows carry the new fields",
          all({"missing_ingredient", "unlocks_dishes", "unlocks_count",
               "still_missing", "score"} == set(r.keys()) for r in result),
          f"got {result}")
    bad = parse(get_quick_shopping_list({"max_missing": 0}))
    check("rejects out-of-range threshold", "error" in bad, f"got {bad}")
    bad2 = parse(get_quick_shopping_list({"max_missing": "two"}))
    check("rejects non-integer threshold", "error" in bad2, f"got {bad2}")


def test_get_quick_shopping_list_basket_sizes():
    print("\n-- get_quick_shopping_list (still_missing per row) --")
    # One dish a single purchase away and one two purchases away, on ingredients
    # no other test uses, so their rows can be picked out of the whole catalog.
    # The test above only checks that the field exists, and the agent tells the
    # user from it whether one item is enough.
    add_dish({"dish_name": "Basket Single",
              "ingredients": {"bsk_have": True, "bsk_one": True}})
    add_dish({"dish_name": "Basket Pair",
              "ingredients": {"bsk_pair_a": True, "bsk_pair_b": True}})
    update_fridge_inventory({"action": "set", "ingredients": {"bsk_have": 1}})

    result = parse(get_quick_shopping_list({"max_missing": 2}))
    rows = {r["missing_ingredient"]: r for r in result
            if r["missing_ingredient"].startswith("bsk_")} if isinstance(result, list) else {}
    check("one purchase away reports a basket of one",
          rows.get("bsk_one", {}).get("still_missing") == 1
          and rows["bsk_one"]["unlocks_dishes"] == "basket single",
          f"got {result}")
    check("each half of a pair reports a basket of two",
          all(rows.get(name, {}).get("still_missing") == 2
              and rows[name]["unlocks_dishes"] == "basket pair"
              for name in ("bsk_pair_a", "bsk_pair_b")),
          f"got {result}")

    delete_dish({"dish_name": "Basket Single"})
    delete_dish({"dish_name": "Basket Pair"})
    update_fridge_inventory({"action": "remove", "ingredients": ["bsk_have"]})


def test_damaged_files_are_reported_and_kept():
    print("\n-- damaged data files: reported on read, kept aside on the next write --")
    dishes_path = _repos_mod.dish_repo.path
    fridge_path = _repos_mod.fridge_repo.path
    saved_dishes = dishes_path.read_text(encoding="utf-8")
    saved_fridge = fridge_path.read_text(encoding="utf-8")
    broken_dishes = '{"dishes": [{"name": "damaged dish", "ingredients": {"dmg_a": tr'
    broken_fridge = '{"dmg_milk": {"count": 2, "expires_on": "20'
    try:
        dishes_path.write_text(broken_dishes, encoding="utf-8")
        listed = parse(list_dishes({}))
        check("a damaged catalog lists as empty", listed.get("count") == 0, f"got {listed}")
        check("and says the file is damaged", "damaged" in listed.get("warning", ""), f"got {listed}")
        add_dish({"dish_name": "After Damage", "ingredients": ["dmg_x"]})
        kept = sorted(dishes_path.parent.glob("dishes.json.unreadable-*"))
        check("the first save keeps the damaged catalog aside, as it was",
              len(kept) == 1 and kept[0].read_text(encoding="utf-8") == broken_dishes,
              f"got {[p.name for p in kept]}")
        listed = parse(list_dishes({}))
        check("and the new catalog reads cleanly, with no warning",
              "warning" not in listed and listed["count"] == 1, f"got {listed}")

        fridge_path.write_text(broken_fridge, encoding="utf-8")
        fridge = parse(list_fridge({}))
        check("a damaged fridge lists as empty and says why",
              fridge["in_stock"] == {} and "damaged" in fridge.get("warning", ""), f"got {fridge}")
        update_fridge_inventory({"action": "add", "ingredients": ["dmg_egg"]})
        kept = sorted(fridge_path.parent.glob("fridge.json.unreadable-*"))
        check("the first fridge write keeps the damaged file aside, as it was",
              len(kept) == 1 and kept[0].read_text(encoding="utf-8") == broken_fridge,
              f"got {[p.name for p in kept]}")
        check("and the new fridge reads cleanly", "warning" not in parse(list_fridge({})))
    finally:
        for p in list(dishes_path.parent.glob("*.unreadable-*")):
            p.unlink()
        dishes_path.write_text(saved_dishes, encoding="utf-8")
        fridge_path.write_text(saved_fridge, encoding="utf-8")


def test_damaged_history_is_reported_and_kept():
    print("\n-- damaged history.json: reported, kept aside, the learner left alone --")
    history_path = _repos_mod.history_repo.path
    data_dir = history_path.parent
    saved = {
        p: (p.read_text(encoding="utf-8") if p.exists() else None)
        for p in (data_dir / name
                  for name in ("dishes.json", "fridge.json", "history.json", "tuning.json"))
    }
    # Valid JSON with one date typed by hand. CookingEvent rejects the event,
    # and with it the whole log; atomic_write_json, which only checks that a
    # file is JSON, used to let the next cook write over it.
    damaged = json.dumps({"schema_version": 2, "events": [{
        "id": "cook_dmghist1", "dish_name": "dmg hist stew", "cooked_on": "16/11/2026",
        "recorded_at": "2026-11-16T20:00:00+00:00", "backfilled": False,
        "retracted_at": None}]})
    learner_calls: list = []
    real_compute_rewards = _tuning_mod.compute_rewards

    def counting_compute_rewards(*args, **kwargs):
        learner_calls.append(args[0])
        return real_compute_rewards(*args, **kwargs)

    _tuning_mod.compute_rewards = counting_compute_rewards
    try:
        add_dish({"dish_name": "dmg hist stew", "ingredients": ["dmgh_beans"]})

        history_path.write_text('{"schema_version": 2, "events": [{"id": "cook_', encoding="utf-8")
        result = parse(get_meal_suggestions({}))
        check("a truncated history: suggestions come with a warning",
              isinstance(result, dict) and isinstance(result.get("suggestions"), list)
              and "damaged" in result.get("warning", ""), f"got {result}")

        history_path.write_text(damaged, encoding="utf-8")
        result = parse(get_meal_suggestions({}))
        check("a history of the wrong shape: the same warning",
              isinstance(result, dict) and "damaged" in result.get("warning", ""),
              f"got {result}")

        listed = parse(list_cooking_history({}))
        check("the history lists as empty, with the same warning",
              isinstance(listed, dict) and listed.get("events") == []
              and "damaged" in listed.get("warning", ""), f"got {listed}")

        undo = parse(delete_history_entry({"dish_name": "dmg hist stew"}))
        check("undo says the history is damaged, not that the cook was never recorded",
              isinstance(undo, dict) and "damaged" in undo.get("error", ""), f"got {undo}")
        check("and leaves the file as it was",
              history_path.read_text(encoding="utf-8") == damaged)

        reply = parse(register_cooked_meal({"dish_name": "dmg hist stew"}))
        check("registering a meal says a new history started",
              isinstance(reply, str) and "damaged" in reply and "new history" in reply,
              f"got {reply}")
        kept = sorted(data_dir.glob("history.json.unreadable-*"))
        check("the damaged log is kept aside, as it was",
              len(kept) == 1 and kept[0].read_text(encoding="utf-8") == damaged,
              f"got {[p.name for p in kept]}")
        check("and the new log holds just this cook",
              [e.dish_name for e in _repos_mod.history_repo.load_events(strict=True)]
              == ["dmg hist stew"])
        check("the learner is not replayed against a history missing every earlier cook",
              learner_calls == [], f"compute_rewards ran for {learner_calls}")

        check("suggestions are a plain list again",
              isinstance(parse(get_meal_suggestions({})), list))
        register_cooked_meal({"dish_name": "dmg hist stew"})
        check("and the next cook consults the learner as usual",
              learner_calls == ["dmg hist stew"], f"compute_rewards ran for {learner_calls}")
    finally:
        _tuning_mod.compute_rewards = real_compute_rewards
        for p in list(data_dir.glob("*.unreadable-*")):
            p.unlink()
        for p, text in saved.items():
            if text is None:
                p.unlink(missing_ok=True)
            else:
                p.write_text(text, encoding="utf-8")


def test_get_missing_for_dish():
    print("\n-- get_missing_for_dish --")
    result = parse(get_missing_for_dish({"dish_name": "Arroz con Pollo"}))
    check("reports the dish", result.get("dish") == "arroz con pollo", f"got {result}")
    check("pollo is missing", "pollo" in result.get("missing_essential", []), f"got {result}")
    check("pimientos is a missing optional",
          "pimientos" in result.get("missing_optional", []), f"got {result}")
    check("not cookable", result.get("cookable") is False, f"got {result}")
    bogus = parse(get_missing_for_dish({"dish_name": "no such dish"}))
    check("unknown dish errors", "error" in bogus, f"got {bogus}")


def test_register_cooked_meal():
    print("\n-- register_cooked_meal --")
    result = parse(register_cooked_meal({"dish_name": "arroz con pollo"}))
    check("success message", isinstance(result, str) and "registered" in result.lower(),
          f"got: {result}")
    fridge = parse(list_fridge({}))
    # Both essentials were at one portion, so cooking drains them to zero: they
    # leave in_stock but are remembered as run-out rather than deleted.
    check("consumes essentials from fridge",
          "arroz" not in fridge["in_stock"] and "pollo" not in fridge["in_stock"],
          f"got {fridge}")
    check("drained essentials are remembered as out of stock",
          "arroz" in fridge["out_of_stock"] and "pollo" in fridge["out_of_stock"],
          f"got {fridge}")


def test_register_cooked_meal_bogus():
    print("\n-- register_cooked_meal (nonexistent dish) --")
    result = parse(register_cooked_meal({"dish_name": "Plato Inventado"}))
    check("returns error", isinstance(result, dict) and "error" in result, f"got: {result}")
    # Sanitizing the envelope must not over-reach: a LookupError raised
    # deliberately by a handler is user-facing text and stays verbatim.
    check("LookupError message survives sanitization",
          "Plato Inventado" in result.get("error", "")
          and "catalog" in result.get("error", ""), f"got: {result}")


def test_register_cooked_meal_validates_the_date_first():
    print("\n-- register_cooked_meal (date checked before the dish) --")
    # The date needs no stored data, so it is validated before the lock window
    # and the catalog lookup: a bad date wins over an unknown dish.
    for raw_date, expected in (("2024-13-45", "invalid date"), ("2999-01-01", "future")):
        result = parse(register_cooked_meal({"dish_name": "Plato Inventado", "date": raw_date}))
        error = result.get("error", "") if isinstance(result, dict) else ""
        check(f"date {raw_date!r} is reported before the unknown dish",
              expected in error and "catalog" not in error, f"got: {result}")


def test_register_cooked_meal_rollback():
    print("\n-- register_cooked_meal (rollback) --")
    before = _repos_mod.history_repo.load()

    original_save = _repos_mod.fridge_repo.save_entries
    try:
        def fail_save(_entries):
            raise RuntimeError("boom")

        _repos_mod.fridge_repo.save_entries = fail_save
        result = parse(register_cooked_meal({"dish_name": "tortilla de patatas"}))
        check("returns error on fridge failure", isinstance(result, dict) and "error" in result)
        check("history restored after failure", _repos_mod.history_repo.load() == before)
    finally:
        _repos_mod.fridge_repo.save_entries = original_save


def test_delete_history_entry():
    print("\n-- delete_history_entry --")
    result = parse(delete_history_entry({"dish_name": "arroz con pollo"}))
    check("success message", isinstance(result, str) and "retracted" in result.lower(),
          f"got: {result}")
    check("dish leaves the projection",
          "arroz con pollo" not in _repos_mod.history_repo.load(),
          f"got {_repos_mod.history_repo.load()}")
    # Retraction is not deletion: the row survives so the user can still see
    # that the cook was recorded and taken back.
    check("the retracted event survives in the log",
          any(e.dish_name == "arroz con pollo" and not e.active
              for e in _repos_mod.history_repo.load_events()),
          f"got {[e.to_dict() for e in _repos_mod.history_repo.load_events()]}")


def test_delete_history_entry_bogus():
    print("\n-- delete_history_entry (nonexistent) --")
    result = parse(delete_history_entry({"dish_name": "nada"}))
    check("returns error", isinstance(result, dict) and "error" in result, f"got: {result}")


def test_add_dish_dict():
    print("\n-- add_dish (dict ingredients) --")
    result = parse(add_dish({
        "dish_name": "Ensalada",
        "ingredients": {"lechuga": True, "tomate": True, "aceitunas": False},
    }))
    check("success message", isinstance(result, str) and "added" in result.lower(), f"got: {result}")


def test_add_dish_list():
    print("\n-- add_dish (list ingredients) --")
    result = parse(add_dish({
        "dish_name": "Pasta Sencilla",
        "ingredients": ["pasta", "aceite"],
    }))
    check("success message", isinstance(result, str) and "added" in result.lower(), f"got: {result}")


def test_add_dish_duplicate():
    print("\n-- add_dish (duplicate) --")
    result = parse(add_dish({
        "dish_name": "Ensalada",
        "ingredients": {"lechuga": True},
    }))
    check("returns error for duplicate", isinstance(result, dict) and "error" in result, f"got: {result}")


def test_add_dish_invalid_inputs():
    print("\n-- add_dish (invalid inputs) --")
    blank_name = parse(add_dish({
        "dish_name": "   ",
        "ingredients": {"lechuga": True},
    }))
    check("rejects blank name", isinstance(blank_name, dict) and "error" in blank_name)

    bad_ingredient = parse(add_dish({
        "dish_name": "Sopa Rara",
        "ingredients": {"caldo": "yes"},
    }))
    check("rejects non-boolean ingredient values", isinstance(bad_ingredient, dict) and "error" in bad_ingredient)


def test_edit_dish():
    print("\n-- edit_dish --")
    result = parse(edit_dish({
        "dish_name": "Ensalada",
        "ingredients": {"lechuga": True, "tomate": True, "pepino": False, "aceitunas": False},
    }))
    check("success message", isinstance(result, str) and "updated" in result.lower(), f"got: {result}")


def test_edit_dish_bogus():
    print("\n-- edit_dish (nonexistent) --")
    result = parse(edit_dish({
        "dish_name": "Plato Fantasma",
        "ingredients": {"agua": True},
    }))
    check("returns error", isinstance(result, dict) and "error" in result, f"got: {result}")


def test_delete_dish():
    print("\n-- delete_dish --")
    result = parse(delete_dish({"dish_name": "Pasta Sencilla"}))
    check("success message", isinstance(result, str) and "deleted" in result.lower())


def test_delete_dish_bogus():
    print("\n-- delete_dish (nonexistent) --")
    result = parse(delete_dish({"dish_name": "Nada"}))
    check("returns error", isinstance(result, dict) and "error" in result, f"got: {result}")


def test_add_dishes_batch():
    print("\n-- add_dishes_batch --")
    result = parse(add_dishes_batch({
        "dishes": [
            # "pimientos", as Arroz con Pollo spells it: "pimiento" would be
            # turned down as the same ingredient in another form.
            {"name": "Gazpacho", "ingredients": {"tomate": True, "pepino": True, "pimientos": False}},
            {"name": "Sopa de ajo", "ingredients": ["ajo", "pan", "huevos"]},
            {"name": "Ensalada", "ingredients": {"lechuga": True}},  # already exists
        ],
    }))
    check("returns dict with added/skipped", isinstance(result, dict) and "added" in result)
    check("added 2 dishes", len(result["added"]) == 2, f"got {result['added']}")
    check("skipped 1 duplicate", len(result["skipped"]) == 1, f"got {result['skipped']}")


def test_dii_finalize_rollback():
    print("\n-- DII: finalize rollback --")
    fridge_before = parse(list_fridge({}))
    state = parse(init_ingredient_session({
        "dish_name": "Rollback Test",
        "ingredients": ["harina"],
        "is_essential": [True],
        "pre_select_top_n": 1,
    }))
    sid = state["session_id"]

    original_save = _repos_mod.dish_repo.save
    try:
        def fail_save(_dishes):
            raise RuntimeError("boom")

        _repos_mod.dish_repo.save = fail_save
        result = parse(finalize_ingredient_session({"session_id": sid}))
        check("returns error on dish failure", isinstance(result, dict) and "error" in result)
        check("fridge rolled back after failure", parse(list_fridge({})) == fridge_before)
    finally:
        _repos_mod.dish_repo.save = original_save
        parse(finalize_ingredient_session({
            "session_id": sid,
            "commit_to_fridge": False,
            "commit_to_dish": False,
        }))


def test_clear_fridge():
    print("\n-- clear_fridge --")
    result = parse(clear_fridge({}))
    check("success message", isinstance(result, str) and "cleared" in result.lower(), f"got: {result}")

    fridge = parse(list_fridge({}))
    check("fridge is empty",
          not fridge["in_stock"] and not fridge["out_of_stock"], f"got {fridge}")


def test_clear_fridge_already_empty():
    print("\n-- clear_fridge (already empty) --")
    result = parse(clear_fridge({}))
    check("already empty message", isinstance(result, str) and "already empty" in result.lower())


# ---------------------------------------------------------------------------
# DII lifecycle tests
# ---------------------------------------------------------------------------

def test_dii_full_lifecycle():
    print("\n-- DII: full lifecycle --")

    # Flat parallel arrays: ingredients + is_essential (ordered by relevance)
    ingredients = ["harina", "tomate", "mozzarella", "albahaca", "aceite de oliva", "oregano"]
    is_essential = [True, True, True, False, False, False]

    # 1. Init session (pre_select_top_n=3 by default)
    state = parse(init_ingredient_session({
        "dish_name": "Pizza Margherita",
        "ingredients": ingredients,
        "is_essential": is_essential,
    }))
    check("session created", "session_id" in state, f"got: {state}")
    sid = state["session_id"]
    check("3 essentials pre-selected",
          state["essential_ingredients"] == ["harina", "tomate", "mozzarella"])
    check("current suggestion is albahaca",
          state["current_suggestion"]["ingredient"] == "albahaca")
    check("queue has 2 remaining", state["queue_remaining"] == 2)

    # 2. Add the suggested ingredient (albahaca)
    state = parse(dii_add_suggested({"session_id": sid}))
    check("albahaca added to optionals", "albahaca" in state["optional_ingredients"])
    check("next suggestion is aceite de oliva",
          state["current_suggestion"]["ingredient"] == "aceite de oliva")

    # 3. Skip the current suggestion (aceite de oliva)
    state = parse(dii_skip_suggested({"session_id": sid}))
    check("aceite skipped, not in any list",
          "aceite de oliva" not in state["essential_ingredients"]
          and "aceite de oliva" not in state["optional_ingredients"])
    check("next suggestion is oregano",
          state["current_suggestion"]["ingredient"] == "oregano")

    # 4. Skip oregano too -- queue should exhaust
    state = parse(dii_skip_suggested({"session_id": sid}))
    check("queue exhausted", state["queue_exhausted"] is True)
    check("no current suggestion", state["current_suggestion"] is None)

    # 5. Add manual ingredient
    state = parse(dii_add_manual({
        "session_id": sid,
        "ingredient": "Jamon Serrano",
        "is_essential": False,
    }))
    check("jamon added to optionals", "jamon serrano" in state["optional_ingredients"])

    # 6. Remove an essential ingredient -- should signal recalculation
    state = parse(dii_remove_ingredient({"session_id": sid, "ingredient": "mozzarella"}))
    check("mozzarella removed", "mozzarella" not in state["essential_ingredients"])
    check("recalculation_needed", state["recalculation_needed"] is True)
    check("pending_recalculation", state["pending_recalculation"] is True)

    # 7. Re-init in place (recalculation reuses the same session_id)
    state = parse(init_ingredient_session({
        "session_id": sid,
        "dish_name": "Pizza Margherita",
        "ingredients": ["harina", "tomate", "queso de cabra"],
        "is_essential": [True, True, True],
        "pre_select_top_n": 3,
    }))
    check("recalc reuses same session_id", state["session_id"] == sid)
    check("queso de cabra pre-selected", "queso de cabra" in state["essential_ingredients"])
    check("recalculation flag cleared after re-init",
          state["pending_recalculation"] is False)

    # 8. Finalize
    state = parse(finalize_ingredient_session({"session_id": sid}))
    check("finalized", state["finalized"] is True)
    check("committed to dish", state["committed_to_dish"] is True)
    check("committed to fridge", state["committed_to_fridge"] is True)

    # Verify fridge got the ingredients
    fridge = parse(list_fridge({}))["in_stock"]
    check("harina in fridge after finalize", fridge.get("harina") == 1, f"got {fridge}")
    check("tomate in fridge after finalize", fridge.get("tomate") == 1, f"got {fridge}")
    check("queso de cabra in fridge after finalize",
          fridge.get("queso de cabra") == 1, f"got {fridge}")


def test_dii_clear_all():
    print("\n-- DII: clear_all --")
    state = parse(init_ingredient_session({
        "dish_name": "Test Clear",
        "ingredients": ["a", "b"],
        "is_essential": [True, True],
        "pre_select_top_n": 2,
    }))
    sid = state["session_id"]
    check("has ingredients before clear",
          len(state["essential_ingredients"]) == 2)

    state = parse(dii_clear_all({"session_id": sid}))
    check("all cleared", len(state["essential_ingredients"]) == 0
          and len(state["optional_ingredients"]) == 0)
    check("recalculation needed after clear", state["recalculation_needed"] is True)


def test_dii_expired_session():
    print("\n-- DII: expired/invalid session --")
    result = parse(dii_add_suggested({"session_id": "nonexistent_id"}))
    check("error for bad session_id", "error" in result, f"got: {result}")


def test_dii_finalize_twice():
    print("\n-- DII: finalize idempotent --")
    state = parse(init_ingredient_session({
        "dish_name": "Doble Final",
        "ingredients": ["x"],
        "is_essential": [True],
        "pre_select_top_n": 1,
    }))
    sid = state["session_id"]

    first = parse(finalize_ingredient_session({"session_id": sid}))
    check("first finalize commits", first["finalized"] is True, f"got: {first}")
    # Finalized sessions are retained (persisted) so a repeat finalize is
    # idempotent: it must report the "already finalized" warning rather than a
    # misleading "not found", and must not commit a second time.
    state2 = parse(finalize_ingredient_session({"session_id": sid}))
    check("second finalize is idempotent with a warning",
          "warning" in state2 and "finalized" in state2["warning"].lower()
          and state2.get("finalized") is True,
          f"got: {state2}")


def test_dii_finalize_options():
    print("\n-- DII: finalize with commit options --")
    state = parse(init_ingredient_session({
        "dish_name": "Solo Nevera",
        "ingredients": ["sal"],
        "is_essential": [True],
        "pre_select_top_n": 1,
    }))
    sid = state["session_id"]

    state = parse(finalize_ingredient_session({
        "session_id": sid,
        "commit_to_fridge": True,
        "commit_to_dish": False,
    }))
    check("committed to fridge", state["committed_to_fridge"] is True)
    check("did not commit to dish", state["committed_to_dish"] is False)


def test_dii_rejects_a_malformed_session_id():
    print("\n-- DII (malformed session_id) --")
    # Session ids become filenames, so a path-shaped id must be refused at the
    # boundary — before any lock is minted for it or any file is touched.
    for name, handler in (("dii_get_state", dii_get_state), ("dii_clear_all", dii_clear_all)):
        result = parse(handler({"session_id": "../dishes"}))
        error = result.get("error", "") if isinstance(result, dict) else ""
        check(f"{name} returns a clean ValueError envelope",
              error.startswith("Invalid session_id"), f"got: {result}")
    check("no session lock is left behind for the malformed id",
          "../dishes" not in _dii_mod._store._locks)
    check("the dish catalog is untouched", (_TMP_DATA_DIR / "dishes.json").exists())


def test_dii_get_state():
    print("\n-- DII: dii_get_state --")
    state = parse(init_ingredient_session({
        "dish_name": "State Test",
        "ingredients": ["a", "b", "c"],
        "is_essential": [True, True, False],
        "pre_select_top_n": 2,
    }))
    sid = state["session_id"]

    result = parse(dii_get_state({"session_id": sid}))
    check("returns session_id", result["session_id"] == sid)
    check("returns dish_name", result["dish_name"] == "state test")
    check("returns essentials", result["essential_ingredients"] == ["a", "b"])
    check("returns current_suggestion", result["current_suggestion"]["ingredient"] == "c")
    check("returns next_actions", len(result["next_actions"]) > 0)
    check("not finalized", result["finalized"] is False)

    # Error path: invalid session
    err = parse(dii_get_state({"session_id": "bogus_id"}))
    check("error for bad session_id", "error" in err, f"got: {err}")


def test_dii_add_manual_empty():
    print("\n-- DII: add_manual empty ingredient --")
    state = parse(init_ingredient_session({
        "dish_name": "Empty Test",
        "ingredients": ["algo"],
        "is_essential": [True],
        "pre_select_top_n": 1,
    }))
    sid = state["session_id"]

    result = parse(dii_add_manual({"session_id": sid, "ingredient": "   "}))
    check("error for empty ingredient", "error" in result, f"got: {result}")


# ---------------------------------------------------------------------------
# Online weight tuning
# ---------------------------------------------------------------------------

def test_online_weight_tuning():
    print("\n-- online weight tuning --")
    from datetime import date as _date
    from datetime import timedelta as _timedelta

    # Give the two dishes opposing profiles so the ranking depends on w and the
    # cook produces a real (non-skipped) learning event: A is well-rested but has
    # no optionals, B has three optionals in stock but was cooked recently.
    add_dish({"dish_name": "Tuning Dish A", "ingredients": {"tun_a": True}})
    add_dish({"dish_name": "Tuning Dish B", "ingredients": {
        "tun_b": True, "tun_o1": False, "tun_o2": False, "tun_o3": False,
    }})
    update_fridge_inventory({"action": "set", "ingredients": {
        "tun_a": 5, "tun_b": 5, "tun_o1": None, "tun_o2": None, "tun_o3": None,
    }})
    _repos_mod.history_repo.append_event(
        "tuning dish b", (_date.today() - _timedelta(days=3)).isoformat()
    )

    register_cooked_meal({"dish_name": "Tuning Dish A"})

    check("tuning.json created", (_TMP_DATA_DIR / "tuning.json").exists())

    state = _repos_mod.tuning_repo.load()
    check("observations recorded", state["observations"] >= 1, f"got {state['observations']}")
    check("deployed match weight within band",
          _tuning_mod.BAND[0] <= state["deployed_match_weight"] <= _tuning_mod.BAND[1],
          f"got {state['deployed_match_weight']}")

    # get_meal_suggestions must keep the {dish, score} contract.
    suggestions = parse(get_meal_suggestions({}))
    check("suggestions keep {dish, score} shape",
          isinstance(suggestions, list)
          and all(set(s.keys()) == {"dish", "score"} for s in suggestions),
          f"got {suggestions}")

    # get_tuning_state exposes a complementary weight pair.
    ts = parse(get_tuning_state({}))
    check("tuning state reports weights",
          "availability_weight" in ts and "recency_weight" in ts, f"got {ts}")
    check("weights sum to ~1.0",
          abs(ts["availability_weight"] + ts["recency_weight"] - 1.0) < 1e-6,
          f"got {ts}")
    check("reports candidate grid",
          isinstance(ts.get("candidates"), list) and len(ts["candidates"]) > 0)


def test_tuning_reports_last_change():
    print("\n-- get_tuning_state: the last change to the blend --")
    from datetime import date as _date
    from datetime import timedelta as _timedelta

    today = _date.today()
    _repos_mod.tuning_repo.save(_tuning_mod.initialize_state())
    ts = parse(get_tuning_state({}))
    check("a fresh learner has no change on record", ts.get("last_change") is None, f"got {ts}")
    check("reports the default blend",
          ts.get("default_availability_weight") == _tuning_mod.PRIOR_W
          and abs(ts["default_availability_weight"] + ts["default_recency_weight"] - 1.0) < 1e-9,
          f"got {ts}")
    check("reports where learning starts",
          ts.get("learning_starts_at") == _tuning_mod.MIN_OBSERVATIONS, f"got {ts}")

    # One observation short of the end of the cold start, every past cook ranked
    # first by a low availability weight: the next cook that teaches the learner
    # anything moves the blend.
    low = {f"{w:.2f}": (1.0 if w <= 0.50 else 0.0) for w in _tuning_mod.CANDIDATES}
    state = _tuning_mod.initialize_state()
    for _ in range(_tuning_mod.MIN_OBSERVATIONS - 1):
        state = _tuning_mod.select_deployed(_tuning_mod.apply_update(state, low))
    _repos_mod.tuning_repo.save(state)

    # Two dishes the weight orders differently: the old one has no optionals and
    # was never cooked, the fresh one has three optionals in stock but was cooked
    # three days ago. A low availability weight ranks the old one higher.
    add_dish({"dish_name": "Last Change Old", "ingredients": {"lc_old": True}})
    add_dish({"dish_name": "Last Change Fresh", "ingredients": {
        "lc_fresh": True, "lc_o1": False, "lc_o2": False, "lc_o3": False,
    }})
    update_fridge_inventory({"action": "set", "ingredients": {
        "lc_old": 5, "lc_fresh": 5, "lc_o1": None, "lc_o2": None, "lc_o3": None,
    }})
    _repos_mod.history_repo.append_event(
        "last change fresh", (today - _timedelta(days=3)).isoformat()
    )

    register_cooked_meal({"dish_name": "Last Change Old"})
    ts = parse(get_tuning_state({}))
    change = ts.get("last_change") or {}
    check("the cook ended the cold start", ts["observations"] == _tuning_mod.MIN_OBSERVATIONS
          and ts["learning_active"] is True, f"got {ts}")
    check("the move is dated today, on that dish, at that observation",
          change.get("on") == today.isoformat() and change.get("dish") == "last change old"
          and change.get("observations") == _tuning_mod.MIN_OBSERVATIONS, f"got {change}")
    check("it moved from the default blend",
          change.get("from") == {"availability_weight": _tuning_mod.PRIOR_W,
                                 "recency_weight": round(1 - _tuning_mod.PRIOR_W, 4)},
          f"got {change}")
    check("to the blend now deployed",
          change.get("to") == {"availability_weight": ts["availability_weight"],
                               "recency_weight": ts["recency_weight"]}
          and ts["availability_weight"] < _tuning_mod.PRIOR_W, f"got {ts}")

    # A backdated cook does not learn, so it cannot move the blend either.
    register_cooked_meal({"dish_name": "Last Change Fresh",
                          "date": (today - _timedelta(days=1)).isoformat()})
    check("a backdated cook leaves the record alone",
          parse(get_tuning_state({}))["last_change"] == ts["last_change"])

    # Put the catalog back as it was, and the learner back on its default blend.
    delete_dish({"dish_name": "Last Change Old"})
    delete_dish({"dish_name": "Last Change Fresh"})
    _repos_mod.tuning_repo.save(_tuning_mod.initialize_state())


# ---------------------------------------------------------------------------
# Regression tests for the review fixes
# ---------------------------------------------------------------------------

def test_missing_required_arg_message():
    print("\n-- validation: missing required arg yields a clear message --")
    res = parse(add_dish({"dish_name": "No Ingredients"}))
    check("missing 'ingredients' reported clearly",
          "error" in res and "ingredients" in res["error"]
          and "required" in res["error"].lower(), f"got: {res}")
    res2 = parse(register_cooked_meal({}))
    check("missing 'dish_name' reported clearly",
          "error" in res2 and "dish_name" in res2["error"]
          and "required" in res2["error"].lower(), f"got: {res2}")


def test_history_event_log_on_disk():
    print("\n-- register_cooked_meal writes a v2 event log --")
    from datetime import date as _date
    from datetime import timedelta as _timedelta
    add_dish({"dish_name": "Log Dish", "ingredients": {"log_a": True}})
    update_fridge_inventory({"action": "set", "ingredients": {"log_a": 5}})

    register_cooked_meal({"dish_name": "Log Dish"})
    stored = json.loads((_TMP_DATA_DIR / "history.json").read_text(encoding="utf-8"))
    check("file uses schema_version 2", stored.get("schema_version") == 2, f"got {stored}")
    rows = [e for e in stored.get("events", []) if e["dish_name"] == "log dish"]
    check("exactly one event recorded", len(rows) == 1, f"got {rows}")
    check("today's cook is not marked backfilled",
          rows[0]["backfilled"] is False, f"got {rows[0]}")
    check("recorded_at is timezone-aware",
          "+" in rows[0]["recorded_at"] or rows[0]["recorded_at"].endswith("Z"),
          f"got {rows[0]}")

    old = (_date.today() - _timedelta(days=40)).isoformat()
    register_cooked_meal({"dish_name": "Log Dish", "date": old})
    stored = json.loads((_TMP_DATA_DIR / "history.json").read_text(encoding="utf-8"))
    rows = [e for e in stored["events"] if e["dish_name"] == "log dish"]
    check("backdated cook appends a second event", len(rows) == 2, f"got {rows}")
    check("backdated cook is marked backfilled",
          any(e["cooked_on"] == old and e["backfilled"] is True for e in rows),
          f"got {rows}")
    check("the older event does not move the projection",
          _repos_mod.history_repo.load()["log dish"] == _date.today().isoformat(),
          f"got {_repos_mod.history_repo.load()}")


def test_history_rollback_hard_deletes_the_event():
    print("\n-- register_cooked_meal rollback leaves no trace --")
    add_dish({"dish_name": "Rollback Dish", "ingredients": {"rb_a": True}})
    update_fridge_inventory({"action": "set", "ingredients": {"rb_a": 5}})
    before = len(_repos_mod.history_repo.load_events())

    original_consume = _repos_mod.fridge_repo.consume
    try:
        def fail_consume(_names):
            raise RuntimeError("boom")

        _repos_mod.fridge_repo.consume = fail_consume
        result = parse(register_cooked_meal({"dish_name": "Rollback Dish"}))
        check("returns an error envelope", "error" in result, f"got {result}")
    finally:
        _repos_mod.fridge_repo.consume = original_consume

    events = _repos_mod.history_repo.load_events()
    # A rolled-back cook never happened, so it must be hard-deleted rather than
    # retracted — a retracted row would read as "the user took this back".
    check("no event for the failed cook remains",
          not any(e.dish_name == "rollback dish" for e in events),
          f"got {[e.to_dict() for e in events]}")
    check("the rest of the log is untouched", len(events) == before, f"got {events}")


def test_delete_history_entry_releases_the_cooldown():
    print("\n-- delete_history_entry releases the recency cooldown --")
    add_dish({"dish_name": "Cooldown Dish", "ingredients": {"cd_a": True}})
    update_fridge_inventory({"action": "set", "ingredients": {"cd_a": 5}})
    register_cooked_meal({"dish_name": "Cooldown Dish"})

    gated = parse(get_meal_suggestions({}))
    check("a dish cooked today is gated out",
          not any(s["dish"] == "cooldown dish" for s in gated), f"got {gated}")

    delete_history_entry({"dish_name": "Cooldown Dish"})
    freed = parse(get_meal_suggestions({}))
    check("retracting the cook makes it suggestible again",
          any(s["dish"] == "cooldown dish" for s in freed), f"got {freed}")


def test_list_cooking_history():
    print("\n-- list_cooking_history --")
    # A self-contained log: wipe history so the assertions are exact.
    (_TMP_DATA_DIR / "history.json").write_text(
        json.dumps({"schema_version": 2, "events": []}), encoding="utf-8"
    )
    empty = parse(list_cooking_history({}))
    check("empty history returns no rows",
          empty.get("events") == [] and empty.get("count") == 0, f"got {empty}")

    add_dish({"dish_name": "Hist One", "ingredients": {"h_a": True}})
    add_dish({"dish_name": "Hist Two", "ingredients": {"h_b": True}})
    update_fridge_inventory({"action": "set", "ingredients": {"h_a": 9, "h_b": 9}})
    register_cooked_meal({"dish_name": "Hist One"})
    register_cooked_meal({"dish_name": "Hist Two"})

    res = parse(list_cooking_history({}))
    names = [e["dish_name"] for e in res["events"]]
    check("both cooks listed", set(names) == {"hist one", "hist two"}, f"got {names}")
    check("newest first", names[0] == "hist two", f"got {names}")
    check("rows carry a derived status",
          all(e["status"] == "active" for e in res["events"]), f"got {res}")

    filtered = parse(list_cooking_history({"dish_name": "Hist One"}))
    check("dish_name filters and normalizes its input",
          [e["dish_name"] for e in filtered["events"]] == ["hist one"], f"got {filtered}")

    limited = parse(list_cooking_history({"limit": 1}))
    check("limit truncates", limited["count"] == 1, f"got {limited}")
    check("truncation is reported", limited["truncated"] is True, f"got {limited}")

    exact = parse(list_cooking_history({"limit": 2}))
    check("an exact-fit limit is not reported as truncated",
          exact["count"] == 2 and exact["truncated"] is False, f"got {exact}")

    delete_history_entry({"dish_name": "Hist Two"})
    with_retracted = parse(list_cooking_history({"include_retracted": True}))
    check("retracted events are shown by default",
          any(e["status"] == "retracted" for e in with_retracted["events"]),
          f"got {with_retracted}")
    without = parse(list_cooking_history({"include_retracted": False}))
    check("include_retracted=False hides them",
          all(e["status"] == "active" for e in without["events"])
          and without["count"] == 1, f"got {without}")


def test_list_cooking_history_validation():
    print("\n-- list_cooking_history (validation) --")
    for bad_limit in (0, 1001, -5):
        res = parse(list_cooking_history({"limit": bad_limit}))
        check(f"limit={bad_limit} rejected",
              "error" in res and "limit" in res["error"], f"got {res}")

    # isinstance(True, int) is True in Python, so a bool must not slip through
    # as limit=1.
    res = parse(list_cooking_history({"limit": True}))
    check("limit=true rejected as a non-integer",
          "error" in res and "integer" in res["error"], f"got {res}")

    res2 = parse(list_cooking_history({"limit": "10"}))
    check("string limit rejected", "error" in res2, f"got {res2}")

    res3 = parse(list_cooking_history({"include_retracted": "yes"}))
    check("non-boolean include_retracted rejected",
          "error" in res3 and "include_retracted" in res3["error"], f"got {res3}")

    res4 = parse(list_cooking_history({"unknown": 1}))
    check("unknown argument rejected", "error" in res4, f"got {res4}")


def test_undo_puts_back_what_the_cook_used():
    print("\n-- delete_history_entry(restore_fridge): the undo puts back what the cook used --")
    from datetime import date as _date
    data_dir = _repos_mod.history_repo.path.parent
    saved = {
        p: (p.read_text(encoding="utf-8") if p.exists() else None)
        for p in (data_dir / name
                  for name in ("dishes.json", "fridge.json", "history.json", "tuning.json"))
    }
    fridge = _repos_mod.fridge_repo.load
    today = _date.today().isoformat()
    try:
        add_dish({"dish_name": "Undo Stew",
                  "ingredients": {"undo_beans": True, "undo_salt": True, "undo_onion": False}})
        update_fridge_inventory({"action": "set", "ingredients": {
            "undo_beans": 2, "undo_salt": None, "undo_onion": 1}})

        register_cooked_meal({"dish_name": "Undo Stew"})
        cooks = [e for e in _repos_mod.history_repo.load_events() if e.dish_name == "undo stew"]
        check("the cook records what it took: not the staple, not the optional",
              cooks[-1].consumed == ["undo_beans"], f"got {cooks[-1].consumed}")

        reply = parse(delete_history_entry({"dish_name": "Undo Stew"}))
        check("without restore_fridge, the fridge stays as the cook left it",
              fridge()["undo_beans"] == 1 and "Put back" not in reply, f"got {reply!r}, {fridge()}")

        register_cooked_meal({"dish_name": "Undo Stew"})
        check("a second cook takes the last portion", fridge()["undo_beans"] == 0)
        reply = parse(delete_history_entry({"dish_name": "Undo Stew", "restore_fridge": True}))
        check("with restore_fridge, it puts that portion back and says so",
              fridge()["undo_beans"] == 1 and "undo_beans (0 -> 1)" in reply, f"got {reply!r}")
        check("the staple and the optional are untouched",
              fridge()["undo_salt"] is None and fridge()["undo_onion"] == 1, f"got {fridge()}")
        check("and neither cook counts any more", "undo stew" not in _repos_mod.history_repo.load())

        res = parse(delete_history_entry({"dish_name": "Undo Stew", "restore_fridge": "yes"}))
        check("restore_fridge must be a boolean",
              isinstance(res, dict) and "true or false" in res.get("error", ""), f"got {res}")

        # A cook recorded before the plugin noted what each cook used.
        _repos_mod.history_repo.append_event("undo stew", today)
        reply = parse(delete_history_entry({"dish_name": "Undo Stew", "restore_fridge": True}))
        check("an older cook says nothing was put back, and why",
              "recorded before" in reply and fridge()["undo_beans"] == 1, f"got {reply!r}")

        register_cooked_meal({"dish_name": "Undo Stew"})

        def failing_restore(*args, **kwargs):
            raise OSError("disk full")

        _repos_mod.fridge_repo.restore = failing_restore
        try:
            res = parse(delete_history_entry({"dish_name": "Undo Stew", "restore_fridge": True}))
        finally:
            del _repos_mod.fridge_repo.restore
        check("if the fridge half fails, the call fails", isinstance(res, dict) and "error" in res,
              f"got {res}")
        check("and the cook still counts, as before",
              _repos_mod.history_repo.load().get("undo stew") == today)
        check("with the fridge as the cook left it", fridge()["undo_beans"] == 0)
    finally:
        for p, text in saved.items():
            if text is None:
                p.unlink(missing_ok=True)
            else:
                p.write_text(text, encoding="utf-8")


def test_undo_a_past_cook_by_its_date():
    print("\n-- delete_history_entry(date): the undo takes back the cook the user means --")
    from datetime import date as _date
    from datetime import timedelta as _timedelta
    data_dir = _repos_mod.history_repo.path.parent
    saved = {
        p: (p.read_text(encoding="utf-8") if p.exists() else None)
        for p in (data_dir / name
                  for name in ("dishes.json", "fridge.json", "history.json", "tuning.json"))
    }
    fridge = _repos_mod.fridge_repo.load
    today = _date.today().isoformat()
    yesterday = (_date.today() - _timedelta(days=1)).isoformat()
    two_days_ago = (_date.today() - _timedelta(days=2)).isoformat()
    try:
        add_dish({"dish_name": "Past Carbonara",
                  "ingredients": {"pc_pasta": True, "pc_eggs": True}})
        update_fridge_inventory({"action": "set", "ingredients": {"pc_pasta": 3, "pc_eggs": 3}})
        register_cooked_meal({"dish_name": "Past Carbonara"})
        register_cooked_meal({"dish_name": "Past Carbonara", "date": two_days_ago})
        check("both cooks took their portion", fridge()["pc_pasta"] == 1, f"got {fridge()}")

        # "The day before yesterday I didn't make it". Without the date, today's
        # cook went instead, and the dish was suggested the day it was eaten.
        reply = parse(delete_history_entry({
            "dish_name": "Past Carbonara", "date": two_days_ago, "restore_fridge": True}))
        cooks = {e.cooked_on: e.active for e in _repos_mod.history_repo.load_events()
                 if e.dish_name == "past carbonara"}
        check("the cook of that day is taken back, today's stays",
              cooks == {today: True, two_days_ago: False}, f"got {cooks}, {reply!r}")
        check("the reply says the cooldown is unchanged",
              isinstance(reply, str) and f"recorded for {two_days_ago}" in reply
              and "cooldown is unchanged" in reply, f"got {reply!r}")
        check("and puts back what that cook used",
              fridge()["pc_pasta"] == 2 and fridge()["pc_eggs"] == 2, f"got {fridge()}")
        suggested = parse(get_meal_suggestions({}))
        check("the dish is still gated by today's cook",
              not any(s["dish"] == "past carbonara" for s in suggested), f"got {suggested}")

        res = parse(delete_history_entry({"dish_name": "Past Carbonara", "date": two_days_ago}))
        check("asking again says that cook was already taken back",
              isinstance(res, dict) and "already taken back" in res.get("error", ""), f"got {res}")
        res = parse(delete_history_entry({"dish_name": "Past Carbonara", "date": yesterday}))
        error = res.get("error", "") if isinstance(res, dict) else ""
        check("a day without a cook names the days that have one",
              yesterday in error and today in error and two_days_ago not in error, f"got {res}")
        for raw, expected in (("2024-13-45", "invalid date"), ("2999-01-01", "future")):
            res = parse(delete_history_entry({"dish_name": "Past Carbonara", "date": raw}))
            check(f"date {raw!r} is refused",
                  isinstance(res, dict) and expected in res.get("error", ""), f"got {res}")
        check("and none of the refusals took a cook back",
              _repos_mod.history_repo.load().get("past carbonara") == today)

        reply = parse(delete_history_entry({"dish_name": "Past Carbonara"}))
        check("without the date, the most recent cook goes, as before",
              isinstance(reply, str) and f"recorded for {today}" in reply
              and "no longer counts" in reply, f"got {reply!r}")

        register_cooked_meal({"dish_name": "Past Carbonara"})
        register_cooked_meal({"dish_name": "Past Carbonara"})
        reply = parse(delete_history_entry({"dish_name": "Past Carbonara"}))
        check("of two cooks on one day, taking one back says the cooldown is unchanged",
              isinstance(reply, str) and "cooldown is unchanged" in reply, f"got {reply!r}")

        for days_back in range(3, 9):
            _repos_mod.history_repo.append_event(
                "past carbonara", (_date.today() - _timedelta(days=days_back)).isoformat())
        long_ago = (_date.today() - _timedelta(days=30)).isoformat()
        res = parse(delete_history_entry({"dish_name": "Past Carbonara", "date": long_ago}))
        error = res.get("error", "") if isinstance(res, dict) else ""
        check("a dish cooked on many days names the latest five, and counts the rest",
              today in error and error.count(", ") == 5 and "and 2 earlier days" in error,
              f"got {res}")
    finally:
        for p, text in saved.items():
            if text is None:
                p.unlink(missing_ok=True)
            else:
                p.write_text(text, encoding="utf-8")


def test_list_cooking_history_surfaces_corruption():
    print("\n-- list_cooking_history (corrupt storage) --")
    original = (_TMP_DATA_DIR / "history.json").read_text(encoding="utf-8")
    try:
        (_TMP_DATA_DIR / "history.json").write_text("{not json", encoding="utf-8")
        res = parse(list_cooking_history({}))
        # A bare empty list here would read as "you have never cooked
        # anything", which is a different and much worse answer than "I cannot
        # read this". The warning is what tells the two apart.
        check("corrupt history comes back empty, with a warning saying why",
              isinstance(res, dict) and res.get("events") == []
              and "damaged" in res.get("warning", ""), f"got {res}")
    finally:
        (_TMP_DATA_DIR / "history.json").write_text(original, encoding="utf-8")


def test_fridge_expiry_end_to_end():
    print("\n-- update_fridge_inventory / list_fridge (expiry) --")
    from datetime import date as _date
    from datetime import timedelta as _timedelta
    soon = (_date.today() + _timedelta(days=2)).isoformat()
    stale = (_date.today() - _timedelta(days=2)).isoformat()
    later = (_date.today() + _timedelta(days=60)).isoformat()

    update_fridge_inventory({"action": "set", "ingredients": {
        "exp_soon": {"count": 2, "expires_on": soon},
        "exp_old": {"count": 1, "expires_on": stale},
        "exp_fresh": {"count": 1, "expires_on": later},
        "exp_none": 4,
    }})

    fridge = parse(list_fridge({}))
    check("expiry dates are reported",
          fridge["expiry"]["exp_soon"]["expires_on"] == soon, f"got {fridge}")
    check("expiring_soon is collected",
          fridge["expiring_soon"] == ["exp_soon"], f"got {fridge}")
    check("expired is collected", fridge["expired"] == ["exp_old"], f"got {fridge}")
    check("a far-off date is fresh",
          fridge["expiry"]["exp_fresh"]["status"] == "fresh", f"got {fridge}")
    check("an entry with no date is absent from expiry",
          "exp_none" not in fridge["expiry"], f"got {fridge}")

    # The date is the user's estimate, not ground truth. Flag it, never
    # silently delete their food.
    check("expired items are still in stock",
          fridge["in_stock"].get("exp_old") == 1, f"got {fridge}")
    check("expired items are still usable",
          "exp_old" in _repos_mod.fridge_repo.load_set(),
          f"got {_repos_mod.fridge_repo.load_set()}")

    # A plain restock must not quietly erase a date the user gave us.
    update_fridge_inventory({"action": "add", "ingredients": {"exp_soon": 1}})
    after = parse(list_fridge({}))
    check("restocking preserves the recorded date",
          after["expiry"]["exp_soon"]["expires_on"] == soon, f"got {after}")
    check("restocking still increments the count",
          after["in_stock"]["exp_soon"] == 3, f"got {after}")

    update_fridge_inventory({"action": "set", "ingredients": {
        "exp_soon": {"count": 3, "expires_on": None},
    }})
    cleared = parse(list_fridge({}))
    check("an explicit null clears the date",
          "exp_soon" not in cleared["expiry"], f"got {cleared}")

    # Entries with no expiry must stay bare scalars on disk.
    raw = json.loads((_TMP_DATA_DIR / "fridge.json").read_text(encoding="utf-8"))
    check("no-expiry entries stay bare scalars on disk",
          raw["exp_none"] == 4, f"got {raw['exp_none']}")
    check("expiry entries are stored as objects",
          raw["exp_old"] == {"count": 1, "expires_on": stale}, f"got {raw['exp_old']}")


def test_fridge_expiry_validation():
    print("\n-- update_fridge_inventory (expiry validation) --")
    res = parse(update_fridge_inventory({"action": "set", "ingredients": {
        "bad_exp": {"count": 1, "expires_on": "08/2026"},
    }}))
    check("malformed expires_on returns an error envelope",
          "error" in res and "expires_on" in res["error"], f"got {res}")

    res2 = parse(update_fridge_inventory({"action": "set", "ingredients": {
        "bad_exp": {"count": 1, "best_before": "2026-08-01"},
    }}))
    check("unknown field inside the object rejected",
          "error" in res2 and "best_before" in res2["error"], f"got {res2}")

    check("nothing was written for the rejected input",
          "bad_exp" not in _repos_mod.fridge_repo.load(),
          f"got {_repos_mod.fridge_repo.load()}")


def test_fridge_date_goes_with_the_food():
    print("\n-- update_fridge_inventory / list_fridge (the date of food that ran out) --")
    from datetime import date as _date
    from datetime import timedelta as _timedelta
    past = (_date.today() - _timedelta(days=6)).isoformat()
    soon = (_date.today() + _timedelta(days=2)).isoformat()
    later = (_date.today() + _timedelta(days=60)).isoformat()

    def entry(name):
        return _repos_mod.fridge_repo.load_entries()[name]

    def reported(name):
        """The parts of list_fridge that say something about the food's date."""
        listed = parse(list_fridge({}))
        return [key for key in ("expiry", "expiring_soon", "expired") if name in listed[key]]

    # The entry outlives the food: a count of 0 is kept, and its date with it.
    # So milk that was drunk went on showing as expired.
    add_dish({"dish_name": "Ro Porridge", "ingredients": ["ro_milk"]})
    for day, in_stock in ((past, ["expiry", "expired"]),
                          (soon, ["expiry", "expiring_soon"]),
                          (later, ["expiry"])):
        update_fridge_inventory({"action": "set", "ingredients": {
            "ro_milk": {"count": 1, "expires_on": day}}})
        check(f"with some left, its date is reported ({day})",
              reported("ro_milk") == in_stock, f"got {reported('ro_milk')}")
        register_cooked_meal({"dish_name": "Ro Porridge"})
        check("once a cook takes the last portion, it is only out of stock",
              "ro_milk" in parse(list_fridge({}))["out_of_stock"] and reported("ro_milk") == [],
              f"got {reported('ro_milk')}")
        # That portion is the same food, so the undo needs the date on file.
        parse(delete_history_entry({"dish_name": "Ro Porridge", "restore_fridge": True}))
        check("taking that cook back puts the portion back with its date",
              entry("ro_milk") == {"count": 1, "expires_on": day}
              and reported("ro_milk") == in_stock, f"got {entry('ro_milk')}")

    def run_out():
        """No milk left, and the date of what ran out still on file."""
        update_fridge_inventory({"action": "remove", "ingredients": ["ro_milk"]})
        update_fridge_inventory({"action": "set", "ingredients": {
            "ro_milk": {"count": 0, "expires_on": past}}})

    # New milk is not the milk that ran out. It kept the old date, and showed as
    # expired the day it was bought.
    for bought, count in ((["ro_milk"], 1), ({"ro_milk": 2}, 2),
                          ({"ro_milk": {"count": 3}}, 3), ({"ro_milk": None}, None)):
        run_out()
        update_fridge_inventory({"action": "add", "ingredients": bought})
        check(f"bought again as {bought}, it starts with no date",
              entry("ro_milk") == {"count": count, "expires_on": None}
              and reported("ro_milk") == [], f"got {entry('ro_milk')}")
    run_out()
    update_fridge_inventory({"action": "add", "ingredients": {
        "ro_milk": {"count": 2, "expires_on": later}}})
    check("bought again with a date, it has that one",
          entry("ro_milk") == {"count": 2, "expires_on": later}, f"got {entry('ro_milk')}")
    update_fridge_inventory({"action": "set", "ingredients": {
        "ro_milk": {"count": 1, "expires_on": past}}})
    update_fridge_inventory({"action": "add", "ingredients": ["ro_milk"]})
    check("bought with one portion left, the date of that one stays",
          entry("ro_milk") == {"count": 2, "expires_on": past}, f"got {entry('ro_milk')}")

    run_out()
    update_fridge_inventory({"action": "add", "ingredients": {"ro_milk": 0}})
    check("adding none of it forgets nothing",
          entry("ro_milk") == {"count": 0, "expires_on": past}, f"got {entry('ro_milk')}")
    update_fridge_inventory({"action": "set", "ingredients": {"ro_milk": 1}})
    check("a correction is about the same food, so the date stays",
          entry("ro_milk") == {"count": 1, "expires_on": past}, f"got {entry('ro_milk')}")

    # Food that is not counted runs out only when the user says so.
    update_fridge_inventory({"action": "set", "ingredients": {
        "ro_flour": {"count": None, "expires_on": past}}})
    update_fridge_inventory({"action": "add", "ingredients": ["ro_flour"]})
    check("buying more flour while there is some keeps the date",
          entry("ro_flour") == {"count": None, "expires_on": past}
          and reported("ro_flour") == ["expiry", "expired"], f"got {entry('ro_flour')}")
    update_fridge_inventory({"action": "set", "ingredients": {"ro_flour": 0}})
    check("once it runs out, its date is not reported either",
          reported("ro_flour") == [], f"got {reported('ro_flour')}")
    update_fridge_inventory({"action": "add", "ingredients": ["ro_flour"]})
    check("and the next packet is not counted and starts with no date",
          entry("ro_flour") == {"count": None, "expires_on": None}, f"got {entry('ro_flour')}")

    delete_dish({"dish_name": "Ro Porridge"})
    update_fridge_inventory({"action": "remove", "ingredients": ["ro_milk", "ro_flour"]})


def _clear_aliases():
    """Drop the alias map so a test starts from an un-aliased boundary."""
    path = _TMP_DATA_DIR / "aliases.json"
    if path.exists():
        path.unlink()


def test_merge_ingredient_alias_catalog_only():
    print("\n-- merge_ingredient_alias (catalog only) --")
    _clear_aliases()
    add_dish({"dish_name": "Alias Cat", "ingredients": {"al_tomates": True, "al_sal": False}})

    res = parse(merge_ingredient_alias({"from_name": "al_tomates", "to_name": "al_tomate"}))
    check("reports the dish it rewrote",
          res.get("dishes_updated") == ["alias cat"], f"got {res}")
    check("fridge untouched", res.get("fridge_merged") is False, f"got {res}")

    recipe = parse(get_dish_recipe({"dish_name": "Alias Cat"}))
    check("recipe now uses the canonical name",
          recipe["essential"] == ["al_tomate"], f"got {recipe}")

    listed = parse(list_ingredient_aliases({}))
    check("alias is recorded",
          listed["aliases"].get("al_tomates") == "al_tomate", f"got {listed}")


def test_merge_ingredient_alias_fridge_counts():
    print("\n-- merge_ingredient_alias (fridge counts) --")
    _clear_aliases()
    update_fridge_inventory({"action": "set", "ingredients": {"al_f1": 2, "al_f2": 3}})
    res = parse(merge_ingredient_alias({"from_name": "al_f1", "to_name": "al_f2"}))
    check("counts are summed", res.get("resulting_count") == 5, f"got {res}")
    check("fridge merge reported", res.get("fridge_merged") is True, f"got {res}")
    fridge = _repos_mod.fridge_repo.load()
    check("the retired key is gone", "al_f1" not in fridge, f"got {fridge}")

    # A staple never runs out, so it wins over any finite count.
    _clear_aliases()
    update_fridge_inventory({"action": "set", "ingredients": {"al_s1": 3, "al_s2": None}})
    res2 = parse(merge_ingredient_alias({"from_name": "al_s1", "to_name": "al_s2"}))
    check("staple wins over a count", res2.get("resulting_count") is None, f"got {res2}")
    check("stored as a staple",
          _repos_mod.fridge_repo.load().get("al_s2") is None,
          f"got {_repos_mod.fridge_repo.load()}")

    # And the sum cannot exceed the portion cap.
    _clear_aliases()
    update_fridge_inventory({"action": "set", "ingredients": {"al_c1": 60, "al_c2": 60}})
    res3 = parse(merge_ingredient_alias({"from_name": "al_c1", "to_name": "al_c2"}))
    check("summed count is clamped at MAX_PORTION_COUNT",
          res3.get("resulting_count") == _handlers_common.MAX_PORTION_COUNT,
          f"got {res3}")

    # Renaming a key the canonical does not yet have carries the count over.
    _clear_aliases()
    update_fridge_inventory({"action": "set", "ingredients": {"al_r1": 4}})
    res4 = parse(merge_ingredient_alias({"from_name": "al_r1", "to_name": "al_r2"}))
    check("a plain rename keeps the count", res4.get("resulting_count") == 4, f"got {res4}")
    check("canonical key now holds it",
          _repos_mod.fridge_repo.load().get("al_r2") == 4,
          f"got {_repos_mod.fridge_repo.load()}")


def test_merge_ingredient_alias_keeps_expiry():
    print("\n-- merge_ingredient_alias (expiry survives the merge) --")
    # The merge ran through the count-only view, so the retired name's date was
    # dropped by omission: merging the only stocked spelling onto a canonical
    # name that was not in the fridge silently erased a date the user recorded.
    _clear_aliases()
    update_fridge_inventory({"action": "set", "ingredients": {
        "al_x1": {"count": 3, "expires_on": "2026-08-01"},
    }})
    res = parse(merge_ingredient_alias({"from_name": "al_x1", "to_name": "al_x2"}))
    entries = _repos_mod.fridge_repo.load_entries()
    check("a rename carries the date over",
          entries.get("al_x2", {}).get("expires_on") == "2026-08-01",
          f"got {entries.get('al_x2')}")
    check("the date is reported back",
          res.get("resulting_expiry") == "2026-08-01", f"got {res}")

    # Two dates: the earlier one wins, because the merged entry should warn on
    # whichever batch goes off first.
    _clear_aliases()
    update_fridge_inventory({"action": "set", "ingredients": {
        "al_y1": {"count": 1, "expires_on": "2026-09-10"},
        "al_y2": {"count": 1, "expires_on": "2026-09-02"},
    }})
    merge_ingredient_alias({"from_name": "al_y1", "to_name": "al_y2"})
    check("the earlier of two dates wins",
          _repos_mod.fridge_repo.load_entries().get("al_y2", {}).get("expires_on")
          == "2026-09-02",
          f"got {_repos_mod.fridge_repo.load_entries().get('al_y2')}")

    # A known date beats an absent one: no date means unknown, not "never".
    _clear_aliases()
    update_fridge_inventory({"action": "set", "ingredients": {
        "al_z1": {"count": 1, "expires_on": "2026-10-05"},
        "al_z2": 2,
    }})
    merge_ingredient_alias({"from_name": "al_z1", "to_name": "al_z2"})
    check("a known date beats an absent one",
          _repos_mod.fridge_repo.load_entries().get("al_z2", {}).get("expires_on")
          == "2026-10-05",
          f"got {_repos_mod.fridge_repo.load_entries().get('al_z2')}")


def test_merge_ingredient_alias_date_of_what_ran_out():
    print("\n-- merge_ingredient_alias (a name that ran out brings no date) --")
    from datetime import date as _date
    from datetime import timedelta as _timedelta
    past = (_date.today() - _timedelta(days=6)).isoformat()
    later = (_date.today() + _timedelta(days=60)).isoformat()

    def merge(leche, milk):
        """Merge 'rom_leche' into 'rom_milk', each given as (count, date) or None.

        Returns the date in the reply and the one on file.
        """
        _clear_aliases()
        update_fridge_inventory({"action": "remove", "ingredients": ["rom_leche", "rom_milk"]})
        update_fridge_inventory({"action": "set", "ingredients": {
            name: {"count": food[0], "expires_on": food[1]}
            for name, food in (("rom_leche", leche), ("rom_milk", milk)) if food is not None}})
        res = parse(merge_ingredient_alias({"from_name": "rom_leche", "to_name": "rom_milk"}))
        on_file = _repos_mod.fridge_repo.load_entries()["rom_milk"]
        return res["resulting_expiry"], on_file["expires_on"]

    # Of two dates the earlier wins, and that was usually the one of the food
    # that had run out: the milk in the fridge showed as expired.
    ran_out = (0, past)
    for label, in_stock in (("a good date", (1, later)), ("no date", (2, None)),
                            ("a good date, not counted", (None, later))):
        for which, got in (("retired", merge(ran_out, in_stock)),
                           ("kept", merge(in_stock, ran_out))):
            check(f"the {which} name ran out: the food in stock stays with {label}",
                  got == (in_stock[1], in_stock[1]), f"got {got}")

    # None under either name: nothing to report, but taking back a cook can
    # still put a portion back, so the date stays on file.
    for label, got in (("both names ran out", merge(ran_out, (0, later))),
                       ("the retired name ran out, alone", merge(ran_out, None)),
                       ("the kept name ran out, alone", merge(None, ran_out))):
        check(f"{label}: no date in the reply, and the earlier one stays on file",
              got == (None, past), f"got {got}")

    update_fridge_inventory({"action": "remove", "ingredients": ["rom_milk"]})
    _clear_aliases()


def test_merge_ingredient_alias_essential_wins():
    print("\n-- merge_ingredient_alias (essential wins) --")
    _clear_aliases()
    add_dish({"dish_name": "Alias Ess", "ingredients": {"al_e_opt": False, "al_e_ess": True}})

    merge_ingredient_alias({"from_name": "al_e_opt", "to_name": "al_e_ess"})
    recipe = parse(get_dish_recipe({"dish_name": "Alias Ess"}))
    # Demoting an essential to optional would let can_cook_with approve a dish
    # the user cannot actually make.
    check("merging an optional into an essential keeps it essential",
          recipe["essential"] == ["al_e_ess"] and recipe["optional"] == [],
          f"got {recipe}")

    _clear_aliases()
    add_dish({"dish_name": "Alias Ess2", "ingredients": {"al_e2_ess": True, "al_e2_opt": False}})
    merge_ingredient_alias({"from_name": "al_e2_ess", "to_name": "al_e2_opt"})
    recipe2 = parse(get_dish_recipe({"dish_name": "Alias Ess2"}))
    check("essential wins in the other direction too",
          recipe2["essential"] == ["al_e2_opt"] and recipe2["optional"] == [],
          f"got {recipe2}")


def test_merge_ingredient_alias_boundary_resolution():
    print("\n-- merge_ingredient_alias (boundary canonicalizes later input) --")
    _clear_aliases()
    update_fridge_inventory({"action": "set", "ingredients": {"al_b_canon": 1}})
    merge_ingredient_alias({"from_name": "al_b_dup", "to_name": "al_b_canon"})

    # The whole point of persisting the alias: input spelled the old way must
    # land on the canonical key from now on.
    update_fridge_inventory({"action": "set", "ingredients": {"al_b_dup": 7}})
    fridge = _repos_mod.fridge_repo.load()
    check("the old name writes through to the canonical key",
          fridge.get("al_b_canon") == 7, f"got {fridge}")
    check("no entry is created under the old name",
          "al_b_dup" not in fridge, f"got {fridge}")


def test_merge_ingredient_alias_unlocks_a_dish():
    print("\n-- merge_ingredient_alias (unlocks a previously uncookable dish) --")
    _clear_aliases()
    add_dish({"dish_name": "Alias Unlock", "ingredients": {"al_u_tomates": True}})
    # The tools no longer save a name next to the same one in another form, so
    # the split is written the way an older version, or a hand edit, left it.
    fridge = _repos_mod.fridge_repo.load()
    fridge["al_u_tomate"] = 5
    _repos_mod.fridge_repo.save(fridge)

    before = parse(get_meal_suggestions({}))
    check("dish is not cookable while the spellings are split",
          not any(s["dish"] == "alias unlock" for s in before), f"got {before}")

    merge_ingredient_alias({"from_name": "al_u_tomates", "to_name": "al_u_tomate"})

    after = parse(get_meal_suggestions({}))
    check("merging makes the dish cookable",
          any(s["dish"] == "alias unlock" for s in after), f"got {after}")


def test_undo_follows_a_merge():
    print("\n-- delete_history_entry(restore_fridge): a name merged since the cook --")

    def fridge():
        return {name: count for name, count in _repos_mod.fridge_repo.load().items()
                if name.startswith("um_")}

    def undo(dish):
        return parse(delete_history_entry({"dish_name": dish, "restore_fridge": True}))

    # The cook notes the names it took a portion of, and a merge leaves the
    # history alone. The undo put the portion back under the retired name, where
    # no tool could touch it: they all read that name as the one that was kept.
    _clear_aliases()
    add_dish({"dish_name": "Um Porridge", "ingredients": ["um_leche"]})
    update_fridge_inventory({"action": "set", "ingredients": {"um_leche": 3}})
    register_cooked_meal({"dish_name": "Um Porridge"})
    register_cooked_meal({"dish_name": "Um Porridge"})
    merge_ingredient_alias({"from_name": "um_leche", "to_name": "um_milk"})
    reply = undo("Um Porridge")
    check("the portion goes back under the name the merge kept",
          fridge() == {"um_milk": 2}, f"got {fridge()}")
    check("and the reply says that name",
          "um_milk (1 -> 2)" in reply and "um_leche" not in reply, f"got {reply!r}")
    merge_ingredient_alias({"from_name": "um_milk", "to_name": "um_whole milk"})
    reply = undo("Um Porridge")
    check("also when that one was merged into another later",
          fridge() == {"um_whole milk": 3}, f"got {reply!r}, {fridge()}")
    taken = [e.consumed for e in _repos_mod.history_repo.load_events()
             if e.dish_name == "um porridge"]
    check("the history still says what each cook took",
          taken == [["um_leche"], ["um_leche"]], f"got {taken}")
    delete_dish({"dish_name": "Um Porridge"})
    update_fridge_inventory({"action": "remove", "ingredients": ["um_whole milk"]})

    # Most cooks use several ingredients. The reply lists them all, in the order
    # of the names they have now.
    add_dish({"dish_name": "Um Stew", "ingredients": ["um_apio", "um_beans"]})
    update_fridge_inventory({"action": "set", "ingredients": {"um_apio": 2, "um_beans": 3}})
    register_cooked_meal({"dish_name": "Um Stew"})
    merge_ingredient_alias({"from_name": "um_apio", "to_name": "um_celery"})
    reply = undo("Um Stew")
    check("the reply lists every ingredient put back",
          "fridge: um_beans (2 -> 3), um_celery (1 -> 2)." in reply
          and fridge() == {"um_beans": 3, "um_celery": 2}, f"got {reply!r}, {fridge()}")
    delete_dish({"dish_name": "Um Stew"})
    update_fridge_inventory({"action": "remove", "ingredients": ["um_beans", "um_celery"]})

    # A dish with both names takes a portion under each, and both are owed to
    # the one that is left. The reply has to give the count the fridge ends with.
    for dish, meanwhile, count, said in (
        ("Um Sauce", None, 4, "um_cream (2 -> 4)"),
        ("Um Soup", {"action": "remove", "ingredients": ["um_cream"]},
         2, "um_cream (not in the fridge -> 2)"),
        ("Um Pie", {"action": "set", "ingredients": {"um_cream": 98}},
         99, "um_cream (98 -> 99)"),
        ("Um Flan", {"action": "set", "ingredients": {"um_cream": None}},
         None, "Nothing was put back"),
    ):
        _clear_aliases()
        update_fridge_inventory({"action": "set", "ingredients": {"um_nata": 2, "um_cream": 2}})
        add_dish({"dish_name": dish, "ingredients": ["um_nata", "um_cream"]})
        register_cooked_meal({"dish_name": dish})
        merge_ingredient_alias({"from_name": "um_nata", "to_name": "um_cream"})
        if meanwhile is not None:
            update_fridge_inventory(meanwhile)
        reply = undo(dish)
        check(f"undoing a cook that used both names: {said}",
              fridge() == {"um_cream": count} and said in reply, f"got {reply!r}, {fridge()}")
        delete_dish({"dish_name": dish})
    update_fridge_inventory({"action": "remove", "ingredients": ["um_cream"]})
    _clear_aliases()


def _leave_merged_name(aliases, fridge=None):
    """Record *aliases* without merging anything, and write *fridge* as it comes.

    No tool brings a merged name back any more, so a test that needs one still in
    the data leaves it there the way an older version, or a hand edit, did.
    *fridge* maps each name to its (count, date).
    """
    _repos_mod.alias_repo.save(aliases)
    entries = _repos_mod.fridge_repo.load_entries()
    for name, (count, expires_on) in (fridge or {}).items():
        entries[name] = {"count": count, "expires_on": expires_on}
    _repos_mod.fridge_repo.save_entries(entries)


def test_merging_again_cleans_up_the_fridge():
    print("\n-- merge_ingredient_alias (a merged name still in the fridge) --")
    past, later = "2026-08-01", "2099-03-01"
    names = ["ag_tomatoes", "ag_tomato", "ag_roma tomato"]

    def merge(retired, kept, from_name="ag_tomatoes", to_name="ag_tomato"):
        """Merge with 'ag_tomatoes' merged into 'ag_tomato' before, and still there.

        *retired* and *kept* say what the fridge has under each of the two, as
        (count, date) or None. Returns the reply, and the fridge it leaves.
        """
        _sn_cleanup(fridge=names)
        _leave_merged_name({"ag_tomatoes": "ag_tomato"}, {
            name: food for name, food in (("ag_tomatoes", retired), ("ag_tomato", kept))
            if food is not None})
        res = parse(merge_ingredient_alias({"from_name": from_name, "to_name": to_name}))
        entries = _repos_mod.fridge_repo.load_entries()
        return res, {name: (entries[name]["count"], entries[name]["expires_on"])
                     for name in names if name in entries}

    # Every tool reads a merged name as the kept one, so nothing could touch what
    # was left under it, and merging it again found nothing to merge.
    for label, retired, kept, (count, day) in (
        ("on its own, it takes the kept name", (1, None), None, (1, None)),
        ("the portions add up", (1, None), (2, None), (3, None)),
        ("up to the most the fridge stores", (60, None), (60, None), (99, None)),
        ("not counted wins over a number", (None, None), (2, None), (None, None)),
        ("the earlier of two dates wins", (1, past), (1, later), (2, past)),
        ("but not the one of food that ran out", (0, past), (2, later), (2, later)),
    ):
        res, fridge = merge(retired, kept)
        check(f"merging it again: {label}",
              fridge == {"ag_tomato": (count, day)} and res == {
                  "from": "ag_tomatoes", "to": "ag_tomato", "dishes_updated": [],
                  "fridge_merged": True, "resulting_count": count, "resulting_expiry": day},
              f"got {res}, {fridge}")
    res = parse(merge_ingredient_alias({"from_name": "ag_tomatoes", "to_name": "ag_tomato"}))
    check("once nothing is left under it, there is nothing to merge",
          res == {"error": "'ag_tomato' is already the canonical name — nothing to merge."},
          f"got {res}")

    # The agent sees both names in the fridge, not which of them was kept.
    res, fridge = merge((1, None), (2, None), "ag_tomato", "ag_tomatoes")
    check("asked the other way round, the kept name stays, and the reply says which",
          fridge == {"ag_tomato": (3, None)}
          and (res["from"], res["to"]) == ("ag_tomatoes", "ag_tomato"), f"got {res}, {fridge}")
    for typed in ("ag_tomatoes", "ag_tomato"):
        res, fridge = merge((1, None), (2, None), typed, "ag_roma tomato")
        aliases = parse(list_ingredient_aliases({}))["aliases"]
        check(f"merging {typed!r} into a third name takes along what both have",
              fridge == {"ag_roma tomato": (3, None)} and res["resulting_count"] == 3
              and aliases == {"ag_tomato": "ag_roma tomato", "ag_tomatoes": "ag_roma tomato"},
              f"got {res}, {fridge}, {aliases}")
    res, fridge = merge((1, None), (2, None), "ag_roma tomato", "ag_tomato")
    check("and merging a third name into the kept one cleans it up too",
          fridge == {"ag_tomato": (3, None)}, f"got {res}, {fridge}")
    _sn_cleanup(fridge=names)
    _clear_aliases()


def test_merging_again_cleans_up_a_recipe():
    print("\n-- merge_ingredient_alias (a merged name still in a recipe) --")
    _clear_aliases()
    add_dish({"dish_name": "Ag Porridge",
              "ingredients": {"ag_leche": True, "ag_milk": False, "ag_oats": True}})
    add_dish({"dish_name": "Ag Flan", "ingredients": {"ag_eggs": True, "ag_leche": False}})
    update_fridge_inventory({"action": "set", "ingredients": {"ag_milk": 1, "ag_oats": 1}})
    _leave_merged_name({"ag_leche": "ag_milk"})

    def missing():
        return parse(get_missing_for_dish({"dish_name": "Ag Porridge"}))["missing_essential"]

    update_fridge_inventory({"action": "add", "ingredients": ["ag_leche"]})
    check("a recipe with the retired name misses it, whatever the user buys",
          missing() == ["ag_leche"], f"got {missing()}")
    res = parse(merge_ingredient_alias({"from_name": "ag_leche", "to_name": "ag_milk"}))
    check("merging it again rewrites every recipe that has it",
          res == {"from": "ag_leche", "to": "ag_milk",
                  "dishes_updated": ["ag flan", "ag porridge"], "fridge_merged": False,
                  "resulting_count": 2, "resulting_expiry": None}, f"got {res}")
    recipes = {d.name: d.ingredients for d in _repos_mod.dish_repo.load()
               if d.name.startswith("ag ")}
    check("where a recipe had both names, essential wins",
          recipes == {"ag porridge": {"ag_milk": True, "ag_oats": True},
                      "ag flan": {"ag_eggs": True, "ag_milk": False}}, f"got {recipes}")
    check("and the dish can be cooked with what is in the fridge",
          missing() == [], f"got {missing()}")
    res = parse(merge_ingredient_alias({"from_name": "ag_leche", "to_name": "ag_milk"}))
    check("after that, there is nothing to merge", "nothing to merge" in res.get("error", ""),
          f"got {res}")
    _sn_cleanup(dishes=["Ag Porridge", "Ag Flan"], fridge=["ag_milk", "ag_oats"])
    _clear_aliases()


def test_merge_ingredient_alias_errors():
    print("\n-- merge_ingredient_alias (errors) --")
    _clear_aliases()
    records: list[logging.LogRecord] = []

    class _Collect(logging.Handler):
        def emit(self, record):
            records.append(record)

    # Two spellings of one name, as when an agent asked to merge "Tomate" and
    # "tomate" did in an E2E run. The tool turns the call down: a warning, not
    # an ERROR with a traceback among the plugin's real faults.
    handlers_logger = logging.getLogger("meal_manager.handlers")
    collector = _Collect(level=logging.WARNING)
    handlers_logger.addHandler(collector)
    try:
        res = parse(merge_ingredient_alias({"from_name": "Al_Same", "to_name": "al_same"}))
    finally:
        handlers_logger.removeHandler(collector)
    check("merging a name onto itself errors",
          "error" in res and "already the canonical" in res["error"], f"got {res}")
    check("and is logged as one WARNING line, without a traceback",
          [(r.levelname, bool(r.exc_info)) for r in records] == [("WARNING", False)],
          f"got {[(r.levelname, r.getMessage()) for r in records]}")

    merge_ingredient_alias({"from_name": "al_x", "to_name": "al_y"})
    # `from_name` resolves through the alias map too, so a repeat merge lands on
    # the canonical name and is correctly reported as a no-op.
    res2 = parse(merge_ingredient_alias({"from_name": "al_x", "to_name": "al_y"}))
    check("re-merging an already-merged pair errors", "error" in res2, f"got {res2}")

    res3 = parse(merge_ingredient_alias({"from_name": "al_z"}))
    check("missing to_name reported clearly",
          "error" in res3 and "to_name" in res3["error"], f"got {res3}")

    res4 = parse(merge_ingredient_alias({"from_name": "   ", "to_name": "al_q"}))
    check("blank name rejected", "error" in res4, f"got {res4}")
    _clear_aliases()


def test_dish_instructions_roundtrip():
    print("\n-- set_dish_instructions / get_dish_recipe --")
    add_dish({
        "dish_name": "Recipe Test",
        "ingredients": {"harina": True, "azucar": False},
    })

    res = parse(set_dish_instructions({
        "dish_name": "Recipe Test",
        "instructions": "  Mix, then bake 30 min at 180C.  ",
    }))
    check("set reports the stored text",
          res.get("instructions") == "Mix, then bake 30 min at 180C.", f"got: {res}")
    check("set reports cleared=False", res.get("cleared") is False, f"got: {res}")

    recipe = parse(get_dish_recipe({"dish_name": "recipe test"}))
    check("recipe returns the instructions",
          recipe.get("instructions") == "Mix, then bake 30 min at 180C.", f"got: {recipe}")
    check("recipe splits essential/optional",
          recipe.get("essential") == ["harina"] and recipe.get("optional") == ["azucar"],
          f"got: {recipe}")

    cleared = parse(set_dish_instructions({
        "dish_name": "Recipe Test",
        "instructions": None,
    }))
    check("null clears", cleared.get("cleared") is True
          and cleared.get("instructions") is None, f"got: {cleared}")
    after = parse(get_dish_recipe({"dish_name": "Recipe Test"}))
    check("recipe reports None after clearing",
          after.get("instructions") is None, f"got: {after}")


def _sn_cleanup(dishes=(), fridge=()):
    """Remove what a names-in-another-form test saved."""
    for name in dishes:
        delete_dish({"dish_name": name})
    stock = _repos_mod.fridge_repo.load()
    for name in fridge:
        stock.pop(name, None)
    _repos_mod.fridge_repo.save(stock)


def _sn_error(result) -> str:
    return result.get("error", "") if isinstance(result, dict) else ""


def test_fridge_turns_down_a_stored_name_in_another_form():
    print("\n-- update_fridge_inventory (a stored name in another form) --")
    update_fridge_inventory({"action": "set", "ingredients": {"sn_tomates": 2, "sn_limón": 1}})
    try:
        res = parse(update_fridge_inventory({"action": "add", "ingredients": ["sn_tomate"]}))
        check("the singular of a stored plural is turned down",
              "'sn_tomate' looks like 'sn_tomates', already in the fridge" in _sn_error(res),
              f"got {res}")
        check("the reply names the stored name to use",
              "use 'sn_tomates' instead" in _sn_error(res), f"got {res}")
        stock = _repos_mod.fridge_repo.load()
        check("nothing was saved",
              "sn_tomate" not in stock and stock.get("sn_tomates") == 2, f"got {stock}")

        res = parse(update_fridge_inventory({
            "action": "add", "ingredients": {"sn_tomate": 1, "sn_leche": 1},
        }))
        check("one turned-down name saves none of the call",
              _sn_error(res) and "sn_leche" not in _repos_mod.fridge_repo.load(), f"got {res}")

        res = parse(update_fridge_inventory({"action": "set", "ingredients": {"sn_tomate": 4}}))
        check("set is turned down too", bool(_sn_error(res)), f"got {res}")

        res = parse(update_fridge_inventory({"action": "add", "ingredients": ["sn_limon"]}))
        check("a missing accent is turned down",
              "'sn_limon' looks like 'sn_limón'" in _sn_error(res), f"got {res}")

        res = parse(update_fridge_inventory({
            "action": "add", "ingredients": {"sn_ajo": 1, "sn_ajos": 1},
        }))
        check("one call cannot split an ingredient on its own",
              "'sn_ajos' looks like 'sn_ajo', also in this call" in _sn_error(res), f"got {res}")

        res = parse(update_fridge_inventory({"action": "add", "ingredients": ["sn_tomates"]}))
        check("the stored name goes through and adds up",
              isinstance(res, str) and _repos_mod.fridge_repo.load().get("sn_tomates") == 3,
              f"got {res}")
    finally:
        _sn_cleanup(fridge=["sn_tomates", "sn_limón", "sn_tomate", "sn_leche",
                            "sn_limon", "sn_ajo", "sn_ajos"])


def test_fridge_turns_down_a_recipe_name_in_another_form():
    print("\n-- update_fridge_inventory (a recipe's name in another form) --")
    add_dish({"dish_name": "SN Receta", "ingredients": {"sn_patatas": True}})
    try:
        res = parse(update_fridge_inventory({"action": "add", "ingredients": ["sn_patata"]}))
        check("a name a recipe spells in another form is turned down",
              "'sn_patata' looks like 'sn_patatas', already in the recipe 'sn receta'"
              in _sn_error(res), f"got {res}")
        check("nothing was saved", "sn_patata" not in _repos_mod.fridge_repo.load())

        res = parse(update_fridge_inventory({"action": "add", "ingredients": ["sn_patatas"]}))
        check("the recipe's spelling goes through", isinstance(res, str), f"got {res}")
    finally:
        _sn_cleanup(dishes=["SN Receta"], fridge=["sn_patatas", "sn_patata"])


def test_add_dish_turns_down_a_stored_name_in_another_form():
    print("\n-- add_dish (a stored name in another form) --")
    update_fridge_inventory({"action": "set", "ingredients": {"sn_huevos": 2}})
    try:
        res = parse(add_dish({
            "dish_name": "SN Tortilla",
            "ingredients": {"sn_huevo": True, "sn_cebolla": False},
        }))
        check("a recipe that would split a stored name is turned down",
              "'sn_huevo' looks like 'sn_huevos', already in the fridge" in _sn_error(res),
              f"got {res}")
        check("nothing was saved",
              "sn tortilla" not in {d.name for d in _repos_mod.dish_repo.load()})

        res = parse(add_dish({"dish_name": "SN Doble", "ingredients": ["sn_ajo", "sn_ajos"]}))
        check("a recipe cannot split an ingredient on its own",
              "'sn_ajos' looks like 'sn_ajo', also in this call" in _sn_error(res), f"got {res}")

        res = parse(add_dish({
            "dish_name": "SN Tortilla",
            "ingredients": {"sn_huevos": True, "sn_cebolla": False},
        }))
        check("the stored spelling goes through",
              isinstance(res, str) and "added" in res.lower(), f"got {res}")
    finally:
        _sn_cleanup(dishes=["SN Tortilla", "SN Doble"], fridge=["sn_huevos"])


def test_edit_dish_and_names_in_another_form():
    print("\n-- edit_dish (names in another form) --")
    add_dish({"dish_name": "SN Edit", "ingredients": {"sn_zanahoria": True}})
    add_dish({"dish_name": "SN Otra", "ingredients": {"sn_puerros": True}})
    try:
        res = parse(edit_dish({"dish_name": "SN Edit", "ingredients": {"sn_zanahorias": True}}))
        check("renaming the recipe's own ingredient goes through",
              isinstance(res, str), f"got {res}")

        res = parse(edit_dish({
            "dish_name": "SN Edit",
            "ingredients": {"sn_zanahorias": True, "sn_puerro": False},
        }))
        check("a name another recipe spells in another form is turned down",
              "'sn_puerro' looks like 'sn_puerros', already in the recipe 'sn otra'"
              in _sn_error(res), f"got {res}")
        recipe = next(d for d in _repos_mod.dish_repo.load() if d.name == "sn edit")
        check("nothing was saved",
              recipe.ingredients == {"sn_zanahorias": True}, f"got {recipe.ingredients}")

        # A split that was there before the edit is not the edit's doing, so
        # keeping the name goes through. Written straight to the fridge, as an
        # older version or a hand edit could have left it.
        stock = _repos_mod.fridge_repo.load()
        stock["sn_zanahoria"] = 1
        _repos_mod.fridge_repo.save(stock)
        res = parse(edit_dish({
            "dish_name": "SN Edit",
            "ingredients": {"sn_zanahorias": True, "sn_sal": False},
        }))
        check("a name the recipe already has goes through as it is",
              isinstance(res, str), f"got {res}")
    finally:
        _sn_cleanup(dishes=["SN Edit", "SN Otra"], fridge=["sn_zanahoria"])


def test_add_dishes_batch_and_names_in_another_form():
    print("\n-- add_dishes_batch (names in another form) --")
    update_fridge_inventory({"action": "set", "ingredients": {"sn_judias": 1}})
    try:
        res = parse(add_dishes_batch({"dishes": [
            {"name": "SN B1", "ingredients": ["sn_pepino"]},
            {"name": "SN B2", "ingredients": ["sn_pepinos", "sn_aceite"]},
            {"name": "SN B3", "ingredients": ["sn_aceites"]},
            {"name": "SN B4", "ingredients": ["sn_judía"]},
        ]}))
        failed = {entry["name"]: entry["error"] for entry in res.get("failed", [])}
        check("the dishes that split nothing are added",
              res.get("added") == ["sn b1", "sn b3"], f"got {res}")
        check("a dish that splits a name from an earlier dish in the call is not",
              "'sn_pepinos' looks like 'sn_pepino', already in the recipe 'sn b1'"
              in failed.get("SN B2", ""), f"got {res}")
        check("a dish that splits a name from the fridge is not",
              "'sn_judía' looks like 'sn_judias', already in the fridge"
              in failed.get("SN B4", ""), f"got {res}")
    finally:
        _sn_cleanup(dishes=["SN B1", "SN B3"], fridge=["sn_judias"])


def test_a_merged_name_left_behind_does_not_block_the_kept_one():
    print("\n-- a merged name still in the data (another form of the one that was kept) --")
    merged = {"sn_tomatoes": "sn_tomato"}
    dishes = ["SN Salad", "SN Soup", "SN Stew"]
    names = ["sn_tomatoes", "sn_tomato", "sn_limones", "sn_limón", "sn_limon",
             "sn_tomates", "sn_tomate", "sn_tomate pera"]

    def stored():
        return {name: count for name, count in _repos_mod.fridge_repo.load().items()
                if name in names}

    # The kept name was turned down for looking like the retired one. The reply
    # said to send that one instead, which is read as the kept name, and turned
    # down again: the ingredient could not be saved under any name.
    try:
        for action in ("add", "set"):
            for typed in ("sn_tomatoes", "sn_tomato"):
                _sn_cleanup(fridge=names)
                _leave_merged_name(merged, {"sn_tomatoes": (1, None)})
                res = parse(update_fridge_inventory({"action": action, "ingredients": {typed: 2}}))
                check(f"{action} {typed!r} saves it under the kept name",
                      stored() == {"sn_tomatoes": 1, "sn_tomato": 2}, f"got {res}, {stored()}")

        def saved(dish):
            return next((d.ingredients for d in _repos_mod.dish_repo.load() if d.name == dish), None)

        _sn_cleanup(fridge=names)
        _leave_merged_name(merged, {"sn_tomatoes": (1, None)})
        res = parse(add_dish({"dish_name": "SN Soup", "ingredients": ["sn_tomatoes"]}))
        check("add_dish saves the recipe with the kept name",
              saved("sn soup") == {"sn_tomato": True}, f"got {res}")
        delete_dish({"dish_name": "SN Soup"})
        res = parse(add_dishes_batch({"dishes": [
            {"name": "SN Soup", "ingredients": ["sn_tomato"]},
            {"name": "SN Stew", "ingredients": ["sn_tomatoes"]}]}))
        check("and so does add_dishes_batch",
              res["failed"] == []
              and saved("sn soup") == saved("sn stew") == {"sn_tomato": True}, f"got {res}")
        delete_dish({"dish_name": "SN Stew"})
        edit_dish({"dish_name": "SN Soup", "ingredients": ["sn_sal"]})
        res = parse(edit_dish({"dish_name": "SN Soup", "ingredients": ["sn_tomato", "sn_sal"]}))
        check("and edit_dish", saved("sn soup") == {"sn_tomato": True, "sn_sal": True},
              f"got {res}")
        delete_dish({"dish_name": "SN Soup"})

        # The same when a recipe is what has the retired name.
        _clear_aliases()
        _sn_cleanup(fridge=names)
        add_dish({"dish_name": "SN Salad", "ingredients": ["sn_tomatoes"]})
        _leave_merged_name(merged)
        res = parse(update_fridge_inventory({"action": "add", "ingredients": ["sn_tomato"]}))
        check("a recipe with the retired name does not block the purchase",
              stored() == {"sn_tomato": 1}, f"got {res}")
        _sn_cleanup(dishes=["SN Salad"])

        # Only the names merged into it: any other form of it still splits it.
        _sn_cleanup(fridge=names)
        _leave_merged_name({"sn_limones": "sn_limon"},
                           {"sn_limones": (1, None), "sn_limón": (1, None)})
        res = parse(update_fridge_inventory({"action": "add", "ingredients": ["sn_limon"]}))
        check("a similar name that was not merged into it is still turned down",
              "'sn_limon' looks like 'sn_limón', already in the fridge" in _sn_error(res)
              and "sn_limon" not in stored(), f"got {res}")

        _sn_cleanup(fridge=names)
        _leave_merged_name({"sn_tomates": "sn_tomate pera"}, {"sn_tomates": (1, None)})
        res = parse(update_fridge_inventory({"action": "add", "ingredients": ["sn_tomate"]}))
        check("and so is one that was merged into another name",
              "use 'sn_tomates' instead" in _sn_error(res) and stored() == {"sn_tomates": 1},
              f"got {res}")
        res = parse(update_fridge_inventory({"action": "add", "ingredients": ["sn_tomates"]}))
        check("where sending the name the reply gives does save it",
              stored() == {"sn_tomates": 1, "sn_tomate pera": 1}, f"got {res}")
    finally:
        _sn_cleanup(dishes=dishes, fridge=names)
        _clear_aliases()


def test_edit_dish_preserves_instructions():
    print("\n-- edit_dish preserves instructions --")
    add_dish({"dish_name": "Preserve Test", "ingredients": {"a": True}})
    set_dish_instructions({
        "dish_name": "Preserve Test",
        "instructions": "Step one. Step two.",
    })

    edit_dish({"dish_name": "Preserve Test", "ingredients": {"a": True, "b": False}})

    recipe = parse(get_dish_recipe({"dish_name": "Preserve Test"}))
    check("instructions survive an ingredient edit",
          recipe.get("instructions") == "Step one. Step two.", f"got: {recipe}")
    check("ingredients actually changed",
          recipe.get("optional") == ["b"], f"got: {recipe}")


def test_dish_instructions_errors():
    print("\n-- set_dish_instructions / get_dish_recipe (errors) --")
    res = parse(set_dish_instructions({
        "dish_name": "No Such Dish",
        "instructions": "anything",
    }))
    check("unknown dish returns an error envelope",
          "error" in res and "No Such Dish" in res["error"], f"got: {res}")

    res2 = parse(get_dish_recipe({"dish_name": "No Such Dish"}))
    check("get_dish_recipe on unknown dish errors",
          "error" in res2, f"got: {res2}")

    res3 = parse(set_dish_instructions({"dish_name": "Recipe Test"}))
    check("missing 'instructions' is required, not defaulted",
          "error" in res3 and "instructions" in res3["error"], f"got: {res3}")

    res4 = parse(set_dish_instructions({
        "dish_name": "Recipe Test",
        "instructions": 42,
    }))
    check("non-string instructions rejected",
          "error" in res4 and "string" in res4["error"], f"got: {res4}")


def test_add_dish_with_instructions():
    print("\n-- add_dish (instructions argument) --")
    add_dish({
        "dish_name": "Inline Recipe",
        "ingredients": ["agua"],
        "instructions": "Boil it.",
    })
    recipe = parse(get_dish_recipe({"dish_name": "Inline Recipe"}))
    check("instructions stored at creation time",
          recipe.get("instructions") == "Boil it.", f"got: {recipe}")

    # A dish added without instructions must not write the key at all, so an
    # existing dishes.json round-trips with no diff.
    add_dish({"dish_name": "No Recipe", "ingredients": ["agua"]})
    raw = json.loads((_TMP_DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
    row = next(d for d in raw["dishes"] if d.get("name") == "no recipe")
    check("dish without instructions omits the key on disk",
          "instructions" not in row, f"got: {row}")


def test_unknown_argument_rejected():
    print("\n-- validation: unknown arguments are rejected --")
    res = parse(add_dish({
        "name": "Wrong Key",  # the real argument is 'dish_name', like every other dish tool
        "ingredients": {"a": True},
    }))
    check("unknown argument returns an error envelope",
          "error" in res and "'name'" in res["error"], f"got: {res}")

    res2 = parse(list_fridge({"limit": 5}))
    check("no-argument tool also rejects unknown keys",
          "error" in res2 and "limit" in res2["error"], f"got: {res2}")

    res3 = parse(register_cooked_meal({"dish_name": "Arroz con Pollo", "qty": 2}))
    check("unknown key rejected before the handler runs",
          "error" in res3 and "qty" in res3["error"], f"got: {res3}")

    ok = parse(list_fridge({}))
    check("valid empty arguments still succeed", "error" not in ok, f"got: {ok}")


def test_add_dishes_batch_partial_failure():
    print("\n-- add_dishes_batch: partial failure keeps valid dishes --")
    res = parse(add_dishes_batch({"dishes": [
        {"name": "Valid One", "ingredients": {"a": True}},
        {"name": "Bad One", "ingredients": {"b": "nope"}},  # non-bool -> fails
        {"name": "Valid Two", "ingredients": ["c"]},
    ]}))
    check("valid dishes added despite a bad entry",
          set(res.get("added", [])) == {"valid one", "valid two"}, f"got: {res}")
    check("bad entry surfaced in 'failed'",
          any(f.get("name") == "Bad One" for f in res.get("failed", [])), f"got: {res}")


def test_dii_remove_optional_no_recalc():
    print("\n-- DII: removing an optional does not trigger recalculation --")
    state = parse(init_ingredient_session({
        "dish_name": "Opt Test",
        "ingredients": ["ess1", "opt1"],
        "is_essential": [True, False],
        "pre_select_top_n": 2,
    }))
    sid = state["session_id"]
    check("optional pre-selected", "opt1" in state["optional_ingredients"])
    res = parse(dii_remove_ingredient({"session_id": sid, "ingredient": "opt1"}))
    check("optional removed", "opt1" not in res["optional_ingredients"])
    check("no recalculation for optional removal",
          res["recalculation_needed"] is False, f"got: {res}")
    check("no pending recalculation", res["pending_recalculation"] is False, f"got: {res}")
    res2 = parse(dii_remove_ingredient({"session_id": sid, "ingredient": "ess1"}))
    check("recalculation for essential removal",
          res2["recalculation_needed"] is True, f"got: {res2}")


def test_edit_dish_empty_rejected():
    print("\n-- edit_dish: empty ingredient set rejected (no silent wipe) --")
    add_dish({"dish_name": "Guardable", "ingredients": {"x": True, "y": False}})
    res = parse(edit_dish({"dish_name": "Guardable", "ingredients": []}))
    check("empty edit returns an error", "error" in res, f"got: {res}")
    guard = next((d for d in _repos_mod.dish_repo.load() if d.name == "guardable"), None)
    check("recipe not wiped by empty edit",
          guard is not None and len(guard.ingredients) == 2,
          f"got: {guard and guard.ingredients}")


def test_dii_finalize_empty_selection_no_wipe():
    print("\n-- DII: finalize with empty selection does not wipe a recipe --")
    add_dish({"dish_name": "Precious", "ingredients": {"p": True, "q": False}})
    state = parse(init_ingredient_session({
        "dish_name": "Precious",
        "ingredients": ["p"],
        "is_essential": [True],
        "pre_select_top_n": 0,  # nothing selected
    }))
    sid = state["session_id"]
    res = parse(finalize_ingredient_session({"session_id": sid}))
    check("empty finalize did not commit the dish",
          res.get("committed_to_dish") is False, f"got: {res}")
    check("empty finalize surfaces a warning", "warning" in res, f"got: {res}")
    precious = next((d for d in _repos_mod.dish_repo.load() if d.name == "precious"), None)
    check("recipe preserved after empty finalize",
          precious is not None and len(precious.ingredients) == 2,
          f"got: {precious and precious.ingredients}")


def test_dii_init_resolves_aliases():
    print("\n-- DII init canonicalizes ingredient names --")
    _clear_aliases()
    # Retire "al_dii_old" in favour of "al_dii_new" before the session exists.
    merge_ingredient_alias({"from_name": "al_dii_old", "to_name": "al_dii_new"})

    state = parse(init_ingredient_session({
        "dish_name": "Alias DII Dish",
        "ingredients": ["al_dii_old", "al_dii_keep"],
        "is_essential": [True, True],
        "pre_select_top_n": 2,
    }))
    check("session stores the canonical spelling",
          state["essential_ingredients"] == ["al_dii_new", "al_dii_keep"],
          f"got {state['essential_ingredients']}")

    # The whole point: what gets committed must not resurrect the retired name.
    parse(finalize_ingredient_session({"session_id": state["session_id"]}))
    recipe = parse(get_dish_recipe({"dish_name": "Alias DII Dish"}))
    check("catalog receives the canonical name",
          "al_dii_new" in recipe["essential"] and "al_dii_old" not in recipe["essential"],
          f"got {recipe}")
    fridge = _repos_mod.fridge_repo.load()
    check("fridge receives the canonical name",
          "al_dii_new" in fridge and "al_dii_old" not in fridge,
          f"got {sorted(fridge)}")


def test_dii_remove_resolves_aliases():
    print("\n-- DII remove canonicalizes ingredient names --")
    _clear_aliases()
    merge_ingredient_alias({"from_name": "al_rm_old", "to_name": "al_rm_new"})

    state = parse(init_ingredient_session({
        "dish_name": "Alias DII Remove",
        "ingredients": ["al_rm_base"],
        "is_essential": [True],
        "pre_select_top_n": 1,
    }))
    sid = state["session_id"]

    added = parse(dii_add_manual({"session_id": sid, "ingredient": "al_rm_old"}))
    check("add_manual canonicalizes",
          "al_rm_new" in added["essential_ingredients"], f"got {added}")

    # Removing by the spelling the user typed has to find the canonical entry,
    # or an ingredient added this way could never be taken back out.
    removed = parse(dii_remove_ingredient({"session_id": sid, "ingredient": "al_rm_old"}))
    check("remove by the retired spelling still removes it",
          "al_rm_new" not in removed["essential_ingredients"], f"got {removed}")
    check("removal is not reported as a no-op",
          removed.get("no_change") is not True, f"got {removed}")


def test_dii_session_follows_a_merge():
    print("\n-- DII: a name merged while the session is open --")
    import threading

    def fridge():
        return {name: count for name, count in _repos_mod.fridge_repo.load().items()
                if name.startswith("sm_")}

    def start(dish, is_essential, selected):
        """Open a session with the first *selected* of its three ingredients chosen."""
        _clear_aliases()
        update_fridge_inventory({"action": "remove", "ingredients": list(fridge())})
        return parse(init_ingredient_session({
            "dish_name": dish,
            "ingredients": ["sm_oats", "sm_leche", "sm_honey"],
            "is_essential": is_essential,
            "pre_select_top_n": selected,
        }))["session_id"]

    def merge():
        merge_ingredient_alias({"from_name": "sm_leche", "to_name": "sm_milk"})

    def saved(dish):
        """The recipe as saved, which is deleted: (essentials, optionals)."""
        recipe = parse(get_dish_recipe({"dish_name": dish}))
        delete_dish({"dish_name": dish})
        return recipe["essential"], recipe["optional"]

    # A merge rewrites the catalog and the fridge, not a session that is open.
    # Finalizing saved the retired name again: in a recipe that did not match
    # the fridge, and in the fridge, where no tool could remove it.
    sid = start("Sm Porridge", [True, True, False], 2)
    update_fridge_inventory({"action": "set", "ingredients": {"sm_milk": 3}})
    merge()
    res = parse(finalize_ingredient_session({"session_id": sid}))
    recipe = saved("Sm Porridge")
    check("the recipe is saved with the name the merge kept",
          recipe == (["sm_milk", "sm_oats"], []), f"got {recipe}")
    check("the fridge gets nothing under the retired one",
          fridge() == {"sm_oats": 1, "sm_milk": 3} and res["fridge_items_added"] == 1,
          f"got {fridge()}, {res}")
    check("and the reply lists what was saved",
          res["essential_ingredients"] == ["sm_oats", "sm_milk"], f"got {res}")

    for leche, milk in ((True, False), (False, True)):
        sid = start("Sm Both", [True, leche, False], 2)
        dii_add_manual({"session_id": sid, "ingredient": "sm_milk", "is_essential": milk})
        merge()
        res = parse(finalize_ingredient_session({"session_id": sid}))
        recipe = saved("Sm Both")
        check(f"both names selected, only the {'retired' if leche else 'kept'} one essential:"
              " it is saved once, as essential",
              recipe == (["sm_milk", "sm_oats"], []) and fridge() == {"sm_oats": 1, "sm_milk": 1},
              f"got {recipe}, {fridge()}")
        check("and listed once",
              res["essential_ingredients"] == ["sm_oats", "sm_milk"]
              and res["optional_ingredients"] == [], f"got {res}")

    # The tool resolves the name the user types before looking it up, so while
    # the session kept the old one, neither name could take the ingredient out.
    for typed in ("sm_leche", "sm_milk"):
        sid = start("Sm Remove", [True, True, False], 2)
        merge()
        res = parse(dii_remove_ingredient({"session_id": sid, "ingredient": typed}))
        check(f"it can be removed as {typed!r}",
              res["essential_ingredients"] == ["sm_oats"] and "no_change" not in res, f"got {res}")

    for where, selected, look in (("on offer", 1, dii_get_state),
                                  ("next in the queue", 0, dii_skip_suggested)):
        sid = start("Sm Suggested", [True, True, False], selected)
        merge()
        res = parse(look({"session_id": sid}))
        check(f"a suggestion {where} takes the name the merge kept",
              res["current_suggestion"]["ingredient"] == "sm_milk", f"got {res}")

    sid = start("Sm Suggested", [True, False, False], 1)
    dii_add_manual({"session_id": sid, "ingredient": "sm_milk"})
    merge()
    res = parse(dii_add_suggested({"session_id": sid}))
    check("accepting an optional one already selected as essential leaves it essential",
          res["essential_ingredients"] == ["sm_oats", "sm_milk"]
          and res["optional_ingredients"] == [], f"got {res}")

    # Finalizing looks the names up and saves them in one window, so a merge
    # that arrives in between waits, and then rewrites what was saved.
    sid = start("Sm Race", [True, True, False], 2)
    commit = _dii_mod._commit
    late_merge = threading.Thread(target=merge)

    def commit_as_a_merge_arrives(*args, **kwargs):
        late_merge.start()
        late_merge.join(timeout=0.2)  # enough to finish, if nothing held it back
        return commit(*args, **kwargs)

    _dii_mod._commit = commit_as_a_merge_arrives
    try:
        finalize_ingredient_session({"session_id": sid})
    finally:
        _dii_mod._commit = commit
    late_merge.join()
    recipe = saved("Sm Race")
    check("a merge that arrives while finalizing does not leave the retired name behind",
          recipe == (["sm_milk", "sm_oats"], []) and fridge() == {"sm_oats": 1, "sm_milk": 1},
          f"got {recipe}, {fridge()}")
    update_fridge_inventory({"action": "remove", "ingredients": list(fridge())})
    _clear_aliases()


def test_dii_corrupt_session_backup_is_swept():
    print("\n-- DII survives a malformed session backup file --")
    sessions = _TMP_DATA_DIR / "sessions"
    sessions.mkdir(parents=True, exist_ok=True)
    # Valid JSON of the wrong shape. Reading last_activity off it raised
    # AttributeError out of the orphan sweep, which took down every DII tool —
    # including the sweep that should have removed the file.
    junk = sessions / "mm_junk_backup.json"
    junk.write_text("[]", encoding="utf-8")

    store = _dii_mod._store
    store._last_cleanup_monotonic = 0.0  # defeat the debounce

    state = parse(init_ingredient_session({
        "dish_name": "Junk Backup Dish",
        "ingredients": ["jb_one"],
        "is_essential": [True],
        "pre_select_top_n": 1,
    }))
    check("DII still works with a malformed backup present",
          "error" not in state, f"got {state}")

    store._last_cleanup_monotonic = 0.0
    read_back = parse(dii_get_state({"session_id": state["session_id"]}))
    check("reads still work", "error" not in read_back, f"got {read_back}")
    check("the malformed backup is swept away", not junk.exists())


def test_update_fridge_add_clamps_to_max():
    print("\n-- update_fridge_inventory add respects the portion ceiling --")
    cap = _handlers_common.MAX_PORTION_COUNT
    update_fridge_inventory({"action": "set", "ingredients": {"clamp_me": cap}})
    update_fridge_inventory({"action": "add", "ingredients": {"clamp_me": cap}})
    fridge = _repos_mod.fridge_repo.load()
    check("a running total cannot exceed MAX_PORTION_COUNT",
          fridge.get("clamp_me") == cap, f"got {fridge.get('clamp_me')}")


def test_update_fridge_reports_new_entries_as_new():
    print("\n-- update_fridge_inventory distinguishes new from zero --")
    # "0 -> 4" read as a correction to a stock level the user had told us about;
    # an ingredient the fridge had never heard of is a different fact.
    msg = update_fridge_inventory({"action": "set", "ingredients": {"unseen_item": 4}})
    check("a first-time entry is not reported as having been 0",
          "new -> 4" in msg and "0 -> 4" not in msg, f"got {msg}")

    known_zero = update_fridge_inventory(
        {"action": "set", "ingredients": {"ran_out": 0}}
    )
    check("setting a count to zero still reports the number",
          "-> 0" in known_zero, f"got {known_zero}")
    bumped = update_fridge_inventory({"action": "add", "ingredients": {"ran_out": 2}})
    check("a known-zero entry reports the real previous count",
          "0 -> 2" in bumped, f"got {bumped}")


def test_update_fridge_expiry_on_staple():
    print("\n-- update_fridge_inventory records an expiry on a pantry staple --")
    update_fridge_inventory({"action": "set", "ingredients": {"staple_oil": None}})
    msg = update_fridge_inventory({"action": "add", "ingredients": {
        "staple_oil": {"count": 1, "expires_on": "2026-12-01"},
    }})
    entries = _repos_mod.fridge_repo.load_entries()
    check("the date is stored rather than discarded",
          entries.get("staple_oil", {}).get("expires_on") == "2026-12-01",
          f"got {entries.get('staple_oil')}")
    check("it stays a staple", entries.get("staple_oil", {}).get("count") is None,
          f"got {entries.get('staple_oil')}")
    check("the message reports the expiry", "Expiry recorded" in msg, f"got {msg}")

    # A staple with no date supplied is still the old no-op.
    msg2 = update_fridge_inventory({"action": "add", "ingredients": {"staple_oil": 2}})
    check("a plain add onto a staple is still a no-op",
          "already in stock and not counted" in msg2, f"got {msg2}")


def test_uncounted_food_lasts_until_it_runs_out():
    print("\n-- update_fridge_inventory: food that is not counted, like a packet of flour --")
    fridge = _repos_mod.fridge_repo.load
    add_dish({"dish_name": "Unc Pancakes",
              "ingredients": {"unc_flour": True, "unc_eggs": True}})
    add_dish({"dish_name": "Unc Croquettes",
              "ingredients": {"unc_flour": True, "unc_ham": True}})
    msg = update_fridge_inventory({"action": "add", "ingredients": {
        "unc_flour": None, "unc_eggs": 3, "unc_ham": 2}})
    check("the reply says it is not counted", "unc_flour (new -> not counted)" in msg, f"got {msg}")

    register_cooked_meal({"dish_name": "Unc Pancakes"})
    check("a dish uses up none of it, only what is counted",
          fridge()["unc_flour"] is None and fridge()["unc_eggs"] == 2, f"got {fridge()}")

    def missing():
        return parse(get_missing_for_dish({"dish_name": "Unc Croquettes"}))["missing_essential"]

    def run_out():
        return update_fridge_inventory({"action": "set", "ingredients": {"unc_flour": 0}})

    check("so the other dishes that need it can still be made", missing() == [], f"got {missing()}")
    msg = run_out()
    listed = parse(list_fridge({}))
    check("once the user says it ran out, it is out of stock",
          "unc_flour (not counted -> 0)" in msg and "unc_flour" in listed["out_of_stock"]
          and missing() == ["unc_flour"], f"got {msg}, {listed}")

    # However the agent sends the purchase: without the mark, a list would bring
    # it back as one portion, gone after one dish.
    for bought in (["unc_flour"], {"unc_flour": 5}, {"unc_flour": {"count": 1}}, {"unc_flour": None}):
        run_out()
        msg = update_fridge_inventory({"action": "add", "ingredients": bought})
        check(f"bought again as {bought}, it is back and still not counted",
              fridge()["unc_flour"] is None and "unc_flour (0 -> not counted)" in msg, f"got {msg}")
        # The agent that sent a number has to know why it was not used: told only
        # "not counted", it set the number right after, in every E2E run.
        sent_a_number = bought != {"unc_flour": None}
        check("  and the reply says why, if a number was sent",
              ("Still not counted, as before running out: unc_flour. Don't set a number unless"
               in msg) == sent_a_number, f"got {msg}")
    msg = update_fridge_inventory({"action": "add", "ingredients": {"unc_flour": 2}})
    check("buying more of it while there is some changes nothing, and says why",
          fridge()["unc_flour"] is None and "No changes" in msg
          and "Don't set a number unless the user asks" in msg, f"got {msg}")

    run_out()
    update_fridge_inventory({"action": "add", "ingredients": {
        "unc_flour": {"count": 1, "expires_on": "2099-03-01"}}})
    entry = _repos_mod.fridge_repo.load_entries()["unc_flour"]
    check("with the date sent along", entry == {"count": None, "expires_on": "2099-03-01"},
          f"got {entry}")

    run_out()
    update_fridge_inventory({"action": "add", "ingredients": {"unc_flour": 0}})
    check("adding none of it does not bring it back", fridge()["unc_flour"] == 0)
    update_fridge_inventory({"action": "add", "ingredients": ["unc_flour"]})
    check("nor does it lose the mark", fridge()["unc_flour"] is None)

    update_fridge_inventory({"action": "set", "ingredients": {"unc_flour": 2}})
    register_cooked_meal({"dish_name": "Unc Croquettes"})
    check("giving it a number starts counting it", fridge()["unc_flour"] == 1, f"got {fridge()}")
    run_out()
    update_fridge_inventory({"action": "add", "ingredients": ["unc_flour"]})
    check("also when it is bought again", fridge()["unc_flour"] == 1, f"got {fridge()}")

    # The cook above took a counted portion of flour. Nobody counts it any more,
    # so there is no portion to put back.
    update_fridge_inventory({"action": "set", "ingredients": {"unc_flour": None, "unc_ham": 99}})
    reply = parse(delete_history_entry({"dish_name": "Unc Croquettes", "restore_fridge": True}))
    check("the undo of a cook leaves it alone, and says why",
          "no longer counted" in reply and fridge()["unc_flour"] is None, f"got {reply!r}")

    run_out()
    update_fridge_inventory({"action": "remove", "ingredients": ["unc_flour"]})
    update_fridge_inventory({"action": "add", "ingredients": ["unc_flour"]})
    check("removing it forgets that it was not counted", fridge()["unc_flour"] == 1,
          f"got {fridge()}")


def test_merge_ingredient_alias_uncounted():
    print("\n-- merge_ingredient_alias: not counted wins, also once it has run out --")
    fridge = _repos_mod.fridge_repo.load

    def merge(ran_out_first, other):
        """Merge 'mu_flour' into 'mu_white flour', one of them not counted and out."""
        _clear_aliases()
        update_fridge_inventory({"action": "remove", "ingredients": ["mu_flour", "mu_white flour"]})
        out, rest = ("mu_flour", "mu_white flour") if ran_out_first else ("mu_white flour", "mu_flour")
        update_fridge_inventory({"action": "set", "ingredients": {out: None}})
        update_fridge_inventory({"action": "set", "ingredients": {out: 0}})
        if other is not None:
            update_fridge_inventory({"action": "set", "ingredients": {rest: other}})
        return parse(merge_ingredient_alias({"from_name": "mu_flour", "to_name": "mu_white flour"}))

    for ran_out_first in (True, False):
        res = merge(ran_out_first, 3)
        check("some of it under the other name: in stock and not counted",
              res["resulting_count"] is None and fridge()["mu_white flour"] is None, f"got {res}")
        res = merge(ran_out_first, 0)
        check("none under either name: still out", res["resulting_count"] == 0, f"got {res}")
        update_fridge_inventory({"action": "add", "ingredients": ["mu_flour"]})
        check("and not counted once it is bought again", fridge()["mu_white flour"] is None,
              f"got {fridge()}")

    res = merge(True, None)
    update_fridge_inventory({"action": "add", "ingredients": ["mu_white flour"]})
    check("a plain rename keeps that too",
          res["resulting_count"] == 0 and fridge()["mu_white flour"] is None, f"got {res}")
    _clear_aliases()


def test_merge_alias_clamps_out_of_band_count():
    print("\n-- merge_ingredient_alias clamps a passthrough count --")
    _clear_aliases()
    cap = _handlers_common.MAX_PORTION_COUNT
    # Only reachable by hand-editing, but the merge used to copy it verbatim
    # because only the summing branch clamped.
    _repos_mod.fridge_repo.save_entries(
        {"oob_from": {"count": 5000, "expires_on": None}}
    )
    res = parse(merge_ingredient_alias({"from_name": "oob_from", "to_name": "oob_to"}))
    check("the merged count is clamped", res.get("resulting_count") == cap, f"got {res}")


def test_init_session_rejects_bad_pre_select():
    print("\n-- init_ingredient_session validates pre_select_top_n --")
    base = {
        "dish_name": "Pre Select Dish",
        "ingredients": ["ps_a", "ps_b", "ps_c", "ps_d"],
        "is_essential": [True, True, True, True],
    }
    for bad in ("garbage", 3.9, True):
        res = parse(init_ingredient_session({**base, "pre_select_top_n": bad}))
        check(f"pre_select_top_n={bad!r} rejected",
              "error" in res and "integer" in res["error"], f"got {res}")

    res = parse(init_ingredient_session({**base, "pre_select_top_n": 2}))
    check("a valid value is still honoured",
          res.get("essential_ingredients") == ["ps_a", "ps_b"], f"got {res}")
    res = parse(init_ingredient_session(base))
    check("an omitted value still defaults to 3",
          res.get("essential_ingredients") == ["ps_a", "ps_b", "ps_c"], f"got {res}")


def test_history_unreadable_degrades_and_reports():
    print("\n-- unreadable history.json: suggestions degrade, reporting errors --")
    path = _TMP_DATA_DIR / "history.json"
    original = path.read_text(encoding="utf-8")
    path.chmod(0o000)
    try:
        # Root ignores the mode bits, so only assert when the chmod took.
        try:
            path.read_text(encoding="utf-8")
            enforced = False
        except OSError:
            enforced = True

        if enforced:
            suggestions = parse(get_meal_suggestions({}))
            check("get_meal_suggestions degrades instead of erroring",
                  isinstance(suggestions, list), f"got {suggestions}")
            listed = parse(list_cooking_history({}))
            check("list_cooking_history still surfaces the problem",
                  "error" in listed, f"got {listed}")
            check("the envelope names the file, not its path",
                  "/" not in listed.get("error", "/"), f"got {listed}")
        else:
            check("history permission test skipped (running as root)", True)
    finally:
        path.chmod(0o644)
        path.write_text(original, encoding="utf-8")


def test_dii_store_ttl_and_recovery():
    print("\n-- DII store: TTL expiry, crash recovery, traversal guard --")
    store_mod = importlib.import_module(".src.dii.store", _PLUGIN_DIR.name)
    session_mod = importlib.import_module(".src.dii.session", _PLUGIN_DIR.name)
    tmp = Path(tempfile.mkdtemp(prefix="store_ttl_"))
    try:
        store = store_mod.IngredientSessionStore(session_dir=tmp)
        fresh = session_mod.DIISession(
            session_id="alpha", dish_name="d",
            created_at=session_mod.now_iso(), last_activity=session_mod.now_iso())
        store.put(fresh)
        # (a) crash recovery: a brand-new store rehydrates from the backup file.
        reloaded = store_mod.IngredientSessionStore(session_dir=tmp).get("alpha")
        check("crash-recovery reloads a live session", reloaded is not None)
        # (b) expired session is purged from memory and disk.
        old = "2000-01-01T00:00:00+00:00"
        stale = session_mod.DIISession(
            session_id="beta", dish_name="d", created_at=old, last_activity=old)
        store.put(stale)
        check("expired session not served", store.get("beta") is None)
        check("expired backup deleted", not (tmp / "beta.json").exists())
        # (c) path-traversal id rejected before any filesystem access.
        try:
            store.get("../../etc/passwd")
            check("traversal id rejected", False, "should have raised ValueError")
        except ValueError:
            check("traversal id rejected", True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_dii_session_lock_is_exclusive():
    print("\n-- DII store: per-session lock survives a concurrent cleanup --")
    import threading
    store_mod = importlib.import_module(".src.dii.store", _PLUGIN_DIR.name)
    session_mod = importlib.import_module(".src.dii.session", _PLUGIN_DIR.name)
    tmp = Path(tempfile.mkdtemp(prefix="store_lock_"))
    try:
        # cleanup_interval_seconds=0 makes every call sweep, which is what used
        # to evict a lock out from under the thread holding it — after which the
        # next caller got a fresh mutex and both ran the critical section.
        store = store_mod.IngredientSessionStore(session_dir=tmp,
                                                 cleanup_interval_seconds=0)
        session = session_mod.DIISession(
            session_id="locked", dish_name="d",
            created_at=session_mod.now_iso(), last_activity=session_mod.now_iso())
        store.put(session)

        inside, overlaps = [], []
        done = threading.Event()

        def worker(tag):
            for _ in range(100):
                with store.session_lock("locked"):
                    inside.append(tag)
                    if len(inside) > 1:
                        overlaps.append(tuple(inside))
                    inside.remove(tag)

        def sweeper():
            while not done.is_set():
                store.cleanup_expired()
                store.get("locked")

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        sweep = threading.Thread(target=sweeper, daemon=True)
        sweep.start()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        done.set()

        check("no two threads inside the critical section",
              overlaps == [], f"got {overlaps[:3]}")
        check("lock map self-prunes when idle", store._locks == {}, f"got {store._locks}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_dii_finalize_reports_fridge_additions():
    print("\n-- DII: finalize reports commit vs. how much changed --")
    update_fridge_inventory({"action": "set", "ingredients": {"already_here": 2}})
    state = parse(init_ingredient_session({
        "dish_name": "Ya En Nevera",
        "ingredients": ["already_here"],
        "is_essential": [True],
        "pre_select_top_n": 1,
    }))
    res = parse(finalize_ingredient_session({"session_id": state["session_id"]}))
    # The commit happened in full; nothing needed adding. Reporting False here
    # used to read as a failure to the caller.
    check("commit reported as done even with nothing to add",
          res["committed_to_fridge"] is True, f"got {res}")
    check("items-added count carries the 'what changed' signal",
          res["fridge_items_added"] == 0, f"got {res}")
    check("existing count untouched",
          _repos_mod.fridge_repo.load().get("already_here") == 2)

    state2 = parse(init_ingredient_session({
        "dish_name": "Nueva Nevera",
        "ingredients": ["brand_new"],
        "is_essential": [True],
        "pre_select_top_n": 1,
    }))
    res2 = parse(finalize_ingredient_session({"session_id": state2["session_id"]}))
    check("fresh ingredient counted", res2["fridge_items_added"] == 1, f"got {res2}")


def test_dii_session_id_traversal_rejected():
    print("\n-- security: session_id path traversal cannot touch other files --")
    (_TMP_DATA_DIR / "dishes.json").write_text(
        json.dumps({"dishes": [{"name": "safe", "ingredients": {"a": True}}]}),
        encoding="utf-8")
    res = parse(dii_get_state({"session_id": "../dishes"}))
    check("traversing session_id returns an error", "error" in res, f"got: {res}")
    check("catalog file untouched by traversal read",
          (_TMP_DATA_DIR / "dishes.json").exists())
    res2 = parse(init_ingredient_session({
        "dish_name": "x", "ingredients": ["a"], "is_essential": [True],
        "session_id": "../evil",
    }))
    check("traversing session_id on init rejected", "error" in res2, f"got: {res2}")
    check("no file written outside sessions/",
          not (_TMP_DATA_DIR / "evil.json").exists())


def test_dish_load_preserves_malformed():
    print("\n-- data integrity: unparseable dish entry preserved across writes --")
    (_TMP_DATA_DIR / "dishes.json").write_text(json.dumps({"dishes": [
        {"name": "keeper", "ingredients": {"a": True}},
        {"name": "victim", "ingredients": {"b": True}},
        {"name": "legacy", "ingredients": {"c": "yes"}},  # non-bool -> unparseable
    ]}), encoding="utf-8")
    res = parse(delete_dish({"dish_name": "victim"}))
    check("deleted the targeted dish",
          isinstance(res, str) and "deleted" in res.lower(), f"got: {res}")
    raw = json.loads((_TMP_DATA_DIR / "dishes.json").read_text())
    names = [d["name"] for d in raw["dishes"]]
    check("unrelated unparseable entry preserved", "legacy" in names, f"got: {names}")
    check("valid untargeted dish preserved", "keeper" in names, f"got: {names}")
    check("targeted dish removed", "victim" not in names, f"got: {names}")

    listed = [d["name"] for d in parse(list_dishes({}))["dishes"]]
    check("list_dishes shows only the dishes that parse",
          listed == ["keeper"], f"got: {listed}")

    # Adding a valid dish whose name collides with the preserved malformed row
    # must NOT create a permanent duplicate-named ghost: the malformed twin is
    # dropped in favour of the live dish.
    add_dish({"dish_name": "legacy", "ingredients": {"real": True}})
    raw2 = json.loads((_TMP_DATA_DIR / "dishes.json").read_text())
    legacy_rows = [d for d in raw2["dishes"] if d.get("name") == "legacy"]
    check("no duplicate-named ghost after re-adding the name",
          len(legacy_rows) == 1 and legacy_rows[0]["ingredients"] == {"real": True},
          f"got: {legacy_rows}")


# ---------------------------------------------------------------------------
# Tool discovery and plugin wiring
# ---------------------------------------------------------------------------

def _public_handler_modules() -> set[str]:
    """Module names under src/handlers/ that iter_tools() should pick up."""
    handlers_dir = _PLUGIN_DIR / "src" / "handlers"
    return {
        p.stem for p in handlers_dir.glob("*.py")
        if not p.stem.startswith("_")
    }


def test_iter_tools_discovers_every_handler():
    print("\n-- iter_tools (auto-discovery) --")
    tools = list(_handlers_pkg.iter_tools())
    modules = _public_handler_modules()

    # Count equality is the point: a module that fails to import, or that lost
    # one of NAME/SCHEMA/HANDLER, is dropped with only a log line otherwise.
    check("one tool per public handler module",
          len(tools) == len(modules),
          f"{len(tools)} tools vs {len(modules)} modules: "
          f"{sorted(modules - {n for n, _, _ in tools})}")

    names = [name for name, _, _ in tools]
    check("every NAME is a non-empty string",
          all(isinstance(n, str) and n.strip() for n in names))
    check("every NAME is unique", len(set(names)) == len(names), f"got {names}")
    check("module names match tool names", set(names) == modules,
          f"symmetric difference: {set(names) ^ modules}")

    check("every SCHEMA is a dict", all(isinstance(s, dict) for _, s, _ in tools))
    bad_desc = [
        n for n, s, _ in tools
        if not isinstance(s.get("description"), str) or not s["description"].strip()
    ]
    check("every SCHEMA has a non-empty description", bad_desc == [], f"got {bad_desc}")
    check("every HANDLER is callable", all(callable(h) for _, _, h in tools))
    check("iteration order is alphabetical", names == sorted(names), f"got {names}")

    # add_dish used to take `name` while every other dish tool took `dish_name`,
    # and agents kept sending it `dish_name`. One spelling, everywhere.
    takes_name = [n for n, s, _ in tools if "name" in s.get("properties", {})]
    check("no tool takes a top-level `name` argument (dish tools use `dish_name`)",
          takes_name == [], f"got {takes_name}")


def test_plugin_yaml_matches_registered_tools():
    print("\n-- plugin.yaml / iter_tools sync --")
    # plugin.yaml is documented as manually synced with src/handlers/, so drift
    # is a test failure rather than something discovered at load time. Parsed
    # with the stdlib: the tools list is a simple block sequence and the repo
    # has no runtime dependency on PyYAML.
    text = (_PLUGIN_DIR / "plugin.yaml").read_text(encoding="utf-8")
    declared: list[str] = []
    in_list = False
    for line in text.splitlines():
        if line.startswith("provides_tools:"):
            in_list = True
            continue
        if in_list:
            stripped = line.strip()
            if stripped.startswith("- "):
                declared.append(stripped[2:].strip())
            elif stripped and not stripped.startswith("#"):
                break  # next top-level key ends the sequence

    check("the tools list was actually parsed", len(declared) > 0, f"got {declared}")
    registered = {name for name, _, _ in _handlers_pkg.iter_tools()}
    check("plugin.yaml declares exactly the registered tools",
          set(declared) == registered,
          f"only in yaml: {sorted(set(declared) - registered)}; "
          f"only registered: {sorted(registered - set(declared))}")
    check("no duplicate entries in plugin.yaml",
          len(declared) == len(set(declared)), f"got {declared}")


class _PreSkillCtx:
    """A Hermes plugin context from before ``register_skill`` (v2026.4.13)."""

    def __init__(self):
        self.registered: list[tuple] = []
        self.injected: list[str] = []

    def register_tool(self, name, plugin, schema, handler):
        self.registered.append((name, plugin, schema, handler))

    def inject_message(self, content, role="user"):
        self.injected.append(content)


class _FakeCtx(_PreSkillCtx):
    """Minimal stand-in for the Hermes plugin context."""

    def __init__(self):
        super().__init__()
        self.skills: list[tuple] = []

    def register_skill(self, name, path, description="", frontmatter=None):
        self.skills.append((name, Path(path), description))


def test_register_wires_every_tool():
    print("\n-- register() (plugin entry point) --")
    # register(data_dir=…) reconfigures the repository and DII singletons
    # globally, so this must restore _TMP_DATA_DIR afterwards or every test
    # that runs after it reads the wrong directory. It is placed late in
    # main() for the same reason.
    assert _TMP_DATA_DIR is not None
    other = Path(tempfile.mkdtemp(prefix="meal_manager_register_"))
    try:
        ctx = _FakeCtx()
        _pkg.register(ctx, data_dir=other)

        expected = [name for name, _, _ in _handlers_pkg.iter_tools()]
        got = [name for name, _, _, _ in ctx.registered]
        check("one register_tool call per discovered tool",
              got == expected, f"got {got}")
        check("every registration names the plugin",
              all(plugin == "meal_manager" for _, plugin, _, _ in ctx.registered))
        check("schemas and handlers are passed through",
              all(isinstance(s, dict) and callable(h)
                  for _, _, s, h in ctx.registered))
        # Hermes sends {**schema, "name": name} to the model and reads the
        # arguments from "parameters". Registered as plain JSON Schema, every
        # tool reached the model with no arguments, and the agent guessed them.
        sources = {n: s for n, s, _ in _handlers_pkg.iter_tools()}
        misshapen = [n for n, _, s, _ in ctx.registered
                     if set(s) != {"name", "description", "parameters"} or s["name"] != n]
        check("every schema is in the function shape Hermes reads",
              misshapen == [], f"got {misshapen}")
        unmatched = [n for n, _, s, _ in ctx.registered
                     if s.get("parameters") != {k: v for k, v in sources[n].items()
                                                if k != "description"}]
        check("every tool's arguments reach the host under parameters",
              unmatched == [], f"got {unmatched}")
        not_objects = [n for n, _, s, _ in ctx.registered
                       if s.get("parameters", {}).get("type") != "object"]
        check("every parameters block is a JSON Schema object",
              not_objects == [], f"got {not_objects}")
        probe_name, _, probe_schema, _ = ctx.registered[0]
        probe_schema["parameters"].setdefault("properties", {})["__probe__"] = {}
        check("registered schemas share nothing with the handler SCHEMAs",
              "__probe__" not in sources[probe_name].get("properties", {}))
        # Hermes v0.22.5 sends some models looking for the skill under a
        # ``plugin:`` prefix that does not resolve; the exact name has to
        # reach them in the descriptions they read before calling a tool.
        originals = {n: s["description"] for n, s, _ in _handlers_pkg.iter_tools()}
        unpointed = [n for n, _, s, _ in ctx.registered
                     if s["description"] != originals[n] + _pkg.SKILL_POINTER]
        check("every tool description ends by naming the skill",
              unpointed == [], f"got {unpointed}")
        check("the handler modules' own SCHEMAs are left untouched",
              not any(d.endswith(_pkg.SKILL_POINTER) for d in originals.values()))

        check("exactly one skill is registered",
              len(ctx.skills) == 1, f"got {ctx.skills}")
        skill_name, skill_path, skill_description = (
            ctx.skills[0] if ctx.skills else ("", Path(), ""))
        check("the registered skill is skill.md",
              skill_path.resolve() == _PLUGIN_DIR / "skill.md",
              f"got {skill_path}")
        # Hermes rejects any other skill name, and derives the ':' namespace
        # from plugin.yaml itself.
        check("the skill name is one Hermes accepts",
              re.fullmatch(r"[A-Za-z0-9_-]+", skill_name) is not None,
              f"got {skill_name!r}")
        check("the tool descriptions name the registered skill",
              re.search(rf"\bmeal_manager:{re.escape(skill_name)}\b",
                        _pkg.SKILL_POINTER) is not None,
              f"got {_pkg.SKILL_POINTER!r}")
        # The description is the skill's whole row in the system prompt's
        # skill index; Hermes clips it at SKILL_PROMPT_DESC_LIMIT (60).
        check("the skill description fits the skill index",
              0 < len(skill_description) <= 60,
              f"{len(skill_description)} chars: {skill_description!r}")
        check("skill.md is not sent as a chat message", ctx.injected == [],
              f"got {len(ctx.injected)} message(s)")

        check("data_dir redirected the dish repository",
              _repos_mod.dish_repo.path == other / "dishes.json",
              f"got {_repos_mod.dish_repo.path}")
        check("data_dir redirected the DII session directory",
              _dii_mod._store.session_dir == other / "sessions",
              f"got {_dii_mod._store.session_dir}")
    finally:
        _repos_mod.configure(_TMP_DATA_DIR)
        _dii_mod.configure(_TMP_DATA_DIR / "sessions")
        shutil.rmtree(other, ignore_errors=True)

    check("configuration restored for the tests that follow",
          _repos_mod.dish_repo.path == _TMP_DATA_DIR / "dishes.json",
          f"got {_repos_mod.dish_repo.path}")


def test_register_without_register_skill():
    print("\n-- register() on a host without register_skill --")
    records: list[logging.LogRecord] = []

    class _Collect(logging.Handler):
        def emit(self, record):
            records.append(record)

    collector = _Collect(level=logging.WARNING)
    package_logger = logging.getLogger(_pkg.__name__)
    package_logger.addHandler(collector)
    try:
        ctx = _PreSkillCtx()
        _pkg.register(ctx)
    finally:
        package_logger.removeHandler(collector)

    expected = [name for name, _, _ in _handlers_pkg.iter_tools()]
    check("every tool still registers",
          [name for name, _, _, _ in ctx.registered] == expected)
    originals = {n: s["description"] for n, s, _ in _handlers_pkg.iter_tools()}
    check("no description points at a skill that was never registered",
          all(s["description"] == originals[n] for n, _, s, _ in ctx.registered))
    check("schemas still reach the host in the function shape",
          all(set(s) == {"name", "description", "parameters"}
              for _, _, s, _ in ctx.registered))
    check("skill.md is not sent as a chat message", ctx.injected == [],
          f"got {len(ctx.injected)} message(s)")
    check("the missing skill is logged as a warning",
          any("register_skill" in r.getMessage() for r in records),
          f"got {[r.getMessage() for r in records]}")


# Hermes v0.23.6 defers plugin tools: instead of their schemas, the model gets
# a catalog with one line per tool, the first sentence of its description
# clipped at 80 characters (tools/tool_search_catalog.py, _short_desc), and
# reads the rest only when it asks for the tool with tool_describe.
_CATALOG_LINE_MAX_CHARS = 80
_SENTENCE_END = re.compile(r"(?<!\be\.g)(?<!\bi\.e)(?<!\betc)[.!?](?=\s|$)")


def test_catalog_lines_read_on_their_own():
    print("\n-- each tool's line in Hermes's tool catalog --")
    lines = {}
    for name, schema, _ in _handlers_pkg.iter_tools():
        # What register() hands a host that can register the skill.
        text = " ".join((schema["description"] + _pkg.SKILL_POINTER).split())
        end = _SENTENCE_END.search(text)
        lines[name] = text[:end.end()] if end else text
    clipped = {n: len(line) for n, line in lines.items()
               if len(line) > _CATALOG_LINE_MAX_CHARS}
    check("every first sentence fits its catalog line, so none is cut short",
          clipped == {}, f"over {_CATALOG_LINE_MAX_CHARS} chars: {clipped}")
    # The agent reads the catalog before the skill, the only place that says
    # what DII means.
    jargon = sorted(n for n, line in lines.items() if re.search(r"\bDII\b", line))
    check("no catalog line says DII", jargon == [], f"got {jargon}")


def test_search_finds_tools_in_the_skills_words():
    print("\n-- tool_search finds each tool by the skill's name for it --")
    # Hermes's tool_search matches a query against each tool's name and whole
    # description (tools/tool_search_catalog.py). So a search in the skill's
    # words can come back empty, or with other tools, when a description lacks
    # them: in an E2E run, gpt-6-luna searched "list_fridge fridge inventory",
    # got only update_fridge_inventory and clear_fridge, and told the user the
    # tool that shows the fridge was not available. Up to Hermes v1.0.4 only
    # the tools with the query's rarest word were offered. Since v1.0.5 the
    # tools that cover more of the query come first, and "fridge inventory"
    # still leaves out a list_fridge that does not say inventory (v1.1.2).
    skill = (_PLUGIN_DIR / "skill.md").read_text(encoding="utf-8")
    check("skill.md names the step-by-step flow DII and the fridge an inventory",
          "Dynamic Ingredient Interface (DII)" in skill and "fridge inventory" in skill)
    text = {name: f"{name} {schema['description']}".lower()
            for name, schema, _ in _handlers_pkg.iter_tools()}
    flow = sorted(n for n in text if n.startswith("dii_")
                  or n in ("init_ingredient_session", "finalize_ingredient_session"))
    check("every tool of the step-by-step flow says DII in its name or description",
          len(flow) == 8 and all("dii" in text[n] for n in flow),
          f"flow {flow}, without DII: {[n for n in flow if 'dii' not in text[n]]}")
    fridge = ["clear_fridge", "list_fridge", "update_fridge_inventory"]
    check("every fridge tool says inventory",
          all("inventory" in text[n] for n in fridge),
          f"without it: {[n for n in fridge if 'inventory' not in text[n]]}")
    # skill.md says "staple" too, and clear_fridge's description has the word.
    check("a search for staples offers more than the tool that empties the fridge",
          "staple" in skill and "staple" in text["list_fridge"], f"got {text['list_fridge']}")


# Hermes lists every file under these folders, next to the skill file, as the
# skill's linked files, and skill_view serves each one by that path
# (tools/skills_tool_plugin.py, _SUPPORT_DIRS, since Hermes v0.21.6).
_SKILL_SUPPORT_DIRS = ("references", "templates", "assets", "scripts")


def test_skill_guide_is_linked():
    print("\n-- the files skill.md sends the agent to --")
    # skill.md sits at the plugin root, so that is where Hermes looks.
    text = (_PLUGIN_DIR / "skill.md").read_text(encoding="utf-8")
    named = sorted(set(re.findall(
        rf"\b(?:{'|'.join(_SKILL_SUPPORT_DIRS)})/[\w./-]+\.\w+", text)))
    check("skill.md sends the agent to the DII guide",
          "references/dii.md" in named, f"got {named}")
    unreadable = [p for p in named if not (_PLUGIN_DIR / p).is_file()
                  or not (_PLUGIN_DIR / p).read_text(encoding="utf-8").strip()]
    check("every file skill.md names is there, and not empty",
          unreadable == [], f"missing or empty: {unreadable}")
    # Anything else in those folders would reach the agent as part of the
    # skill, with nothing in skill.md saying what it is for.
    linked = sorted(
        f.relative_to(_PLUGIN_DIR).as_posix()
        for folder in _SKILL_SUPPORT_DIRS if (_PLUGIN_DIR / folder).is_dir()
        for f in (_PLUGIN_DIR / folder).rglob("*") if f.is_file())
    check("Hermes would show the agent no file skill.md does not name",
          [p for p in linked if p not in named] == [], f"linked: {linked}")
    guide_path = _PLUGIN_DIR / "references" / "dii.md"
    guide = guide_path.read_text(encoding="utf-8") if guide_path.is_file() else ""
    dii_tools = [name for name, _, _ in _handlers_pkg.iter_tools()
                 if name.startswith("dii_")
                 or name in ("init_ingredient_session", "finalize_ingredient_session")]
    check("the DII guide names every DII tool",
          len(dii_tools) == 8 and all(f"`{n}`" in guide for n in dii_tools),
          f"not named: {[n for n in dii_tools if f'`{n}`' not in guide]}")


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def main():
    _setup_tmp_data()
    try:
        run(test_list_fridge)
        run(test_list_dishes)
        # These two run against the untouched seed fridge: the fridge tests
        # below add 'pollo', which would make Arroz con Pollo cookable, and
        # would also overwrite the legacy list-shaped fixture file.
        run(test_fridge_legacy_list_migrates)
        run(test_get_missing_for_dish)
        run(test_update_fridge_add)
        run(test_update_fridge_add_duplicate)
        run(test_update_fridge_remove_ignores_counts)
        run(test_update_fridge_remove)
        run(test_get_meal_suggestions)
        run(test_get_quick_shopping_list)
        run(test_get_quick_shopping_list_max_missing)
        run(test_register_cooked_meal)
        run(test_register_cooked_meal_bogus)
        run(test_register_cooked_meal_validates_the_date_first)
        run(test_register_cooked_meal_rollback)
        run(test_delete_history_entry)
        run(test_delete_history_entry_bogus)
        run(test_add_dish_dict)
        run(test_add_dish_list)
        run(test_add_dish_duplicate)
        run(test_add_dish_invalid_inputs)
        run(test_edit_dish)
        run(test_edit_dish_bogus)
        run(test_delete_dish)
        run(test_delete_dish_bogus)
        run(test_add_dishes_batch)
        run(test_clear_fridge)
        run(test_clear_fridge_already_empty)

        # Portion counts. These run on the emptied fridge and set up their own
        # state, so they cannot perturb the assertions above.
        run(test_fridge_counts_and_staples)
        run(test_cook_decrements_instead_of_deleting)
        run(test_cook_leaves_optionals_alone)
        run(test_register_cooked_meal_backdated)
        run(test_register_cooked_meal_backdate_preserves_newer)
        # Sets up its own dishes and fridge entries and removes them at the end.
        run(test_get_quick_shopping_list_basket_sizes)

        # DII
        run(test_dii_full_lifecycle)
        run(test_dii_clear_all)
        run(test_dii_expired_session)
        run(test_dii_rejects_a_malformed_session_id)
        run(test_dii_finalize_twice)
        run(test_dii_finalize_options)
        run(test_dii_finalize_rollback)
        run(test_dii_get_state)
        run(test_dii_add_manual_empty)

        # Regression tests for the review fixes. The state-preserving ones run
        # first; the two that overwrite dishes.json wholesale run last so they
        # cannot perturb the catalog the earlier assertions depend on.
        run(test_missing_required_arg_message)
        run(test_unknown_argument_rejected)
        run(test_history_event_log_on_disk)
        run(test_history_rollback_hard_deletes_the_event)
        run(test_delete_history_entry_releases_the_cooldown)
        run(test_list_cooking_history)
        run(test_list_cooking_history_validation)
        run(test_list_cooking_history_surfaces_corruption)
        run(test_dish_instructions_roundtrip)
        run(test_edit_dish_preserves_instructions)
        run(test_dish_instructions_errors)
        run(test_add_dish_with_instructions)
        run(test_add_dishes_batch_partial_failure)
        run(test_dii_remove_optional_no_recalc)
        run(test_edit_dish_empty_rejected)
        run(test_dii_finalize_empty_selection_no_wipe)
        run(test_dii_store_ttl_and_recovery)
        run(test_dii_session_lock_is_exclusive)
        run(test_dii_finalize_reports_fridge_additions)

        # Online weight tuning (self-contained; runs late so it cannot perturb
        # the fridge/catalog state the earlier assertions depend on).
        run(test_online_weight_tuning)
        run(test_tuning_reports_last_change)

        # Ingredient expiry. Self-contained: uses its own exp_* keys.
        run(test_fridge_expiry_end_to_end)
        run(test_fridge_expiry_validation)
        run(test_fridge_date_goes_with_the_food)
        run(test_damaged_files_are_reported_and_kept)
        run(test_damaged_history_is_reported_and_kept)
        run(test_undo_puts_back_what_the_cook_used)
        run(test_undo_a_past_cook_by_its_date)

        # Ingredient aliases. These register a persistent alias map that the
        # tool boundary consults on every later call, so they run late and
        # clear the map when they are done.
        run(test_merge_ingredient_alias_catalog_only)
        run(test_merge_ingredient_alias_fridge_counts)
        run(test_merge_ingredient_alias_keeps_expiry)
        run(test_merge_ingredient_alias_date_of_what_ran_out)
        run(test_merge_ingredient_alias_essential_wins)
        run(test_merge_ingredient_alias_boundary_resolution)
        run(test_merge_ingredient_alias_unlocks_a_dish)
        run(test_undo_follows_a_merge)
        run(test_merging_again_cleans_up_the_fridge)
        run(test_merging_again_cleans_up_a_recipe)
        run(test_merge_ingredient_alias_errors)

        # A stored ingredient in another form. Self-contained: they use their
        # own sn_* names and remove them at the end.
        run(test_fridge_turns_down_a_stored_name_in_another_form)
        run(test_fridge_turns_down_a_recipe_name_in_another_form)
        run(test_add_dish_turns_down_a_stored_name_in_another_form)
        run(test_edit_dish_and_names_in_another_form)
        run(test_add_dishes_batch_and_names_in_another_form)
        run(test_a_merged_name_left_behind_does_not_block_the_kept_one)

        # Regression tests for the code-review findings.
        run(test_dii_init_resolves_aliases)
        run(test_dii_remove_resolves_aliases)
        run(test_dii_session_follows_a_merge)
        run(test_dii_corrupt_session_backup_is_swept)
        run(test_update_fridge_add_clamps_to_max)
        run(test_update_fridge_reports_new_entries_as_new)
        run(test_update_fridge_expiry_on_staple)
        run(test_uncounted_food_lasts_until_it_runs_out)
        run(test_merge_ingredient_alias_uncounted)
        run(test_merge_alias_clamps_out_of_band_count)
        run(test_init_session_rejects_bad_pre_select)
        run(test_history_unreadable_degrades_and_reports)

        # list_dishes on a fresh install. It repoints the repositories at an
        # empty directory and restores them in its own finally:, so it runs
        # late for the same reason as test_register_wires_every_tool below.
        run(test_list_dishes_empty_catalog)

        # Tool discovery and plugin wiring. Read-only against the catalog, but
        # test_register_wires_every_tool reconfigures the repository and DII
        # singletons globally and restores them in its own finally: — so it
        # runs late, where a slip would damage the least.
        run(test_iter_tools_discovers_every_handler)
        run(test_plugin_yaml_matches_registered_tools)
        run(test_register_wires_every_tool)
        run(test_register_without_register_skill)
        run(test_catalog_lines_read_on_their_own)
        run(test_search_finds_tools_in_the_skills_words)
        run(test_skill_guide_is_linked)

        # These overwrite dishes.json wholesale — keep them last.
        run(test_dii_session_id_traversal_rejected)
        run(test_dish_load_preserves_malformed)

    finally:
        _teardown_tmp_data()

    print(f"\n{'='*40}")
    print(f"  {_passed} passed, {_failed} failed")
    print(f"{'='*40}")
    sys.exit(1 if _failed else 0)


if __name__ == "__main__":
    main()
