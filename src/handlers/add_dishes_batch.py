"""Tool: add_dishes_batch — bulk-add recipes, skipping duplicates."""

from ..dish import Dish
from ..repositories import dish_repo, fridge_repo
from ._common import (
    MAX_BATCH_SIZE,
    normalize_dish_name,
    normalize_ingredients,
    require_arg,
    similar_name_conflicts,
    similar_names_message,
    stored_names_index,
    tool_handler,
)

NAME = "add_dishes_batch"

SCHEMA = {
    "description": (
        "Add multiple new recipes to the catalog in a single call. Use when "
        "the user wants to add several dishes at once, e.g. during initial "
        "catalog setup. Skips dishes that already exist. Each dish's "
        "ingredients can be an object (name -> bool) or a plain list of "
        "names (all treated as essential). A dish with an ingredient name "
        "that is a stored one in another form (singular or plural, a missing "
        "accent), including one another dish in the same call uses, is not "
        "added and comes back under failed: send it again with the stored name."
    ),
    "type": "object",
    "properties": {
        "dishes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "name of the dish",
                    },
                    "ingredients": {
                        "oneOf": [
                            {
                                "type": "object",
                                "additionalProperties": {"type": "boolean"},
                            },
                            {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                        ],
                        "description": (
                            "Ingredients as object (name -> bool) or list "
                            "(all essential)."
                        ),
                    },
                    "instructions": {
                        "type": ["string", "null"],
                        "description": "optional cooking steps for the dish",
                    },
                },
                "required": ["name", "ingredients"],
            },
            "description": "list of dishes to add",
        },
    },
    "required": ["dishes"],
}


@tool_handler(NAME, SCHEMA)
def HANDLER(args: dict, **kwargs):
    dishes_input = require_arg(args, "dishes")
    if not isinstance(dishes_input, list):
        raise ValueError("dishes must be an array")
    if len(dishes_input) > MAX_BATCH_SIZE:
        raise ValueError(f"Too many dishes in batch (max {MAX_BATCH_SIZE})")

    with dish_repo.lock:
        dishes = dish_repo.load()
        existing = {d.name for d in dishes}
        # Grows with each dish added, so the dishes of one batch cannot split
        # an ingredient between them either.
        stored = stored_names_index(dishes, fridge_repo.load())

        added = []
        skipped = []
        failed = []
        for entry in dishes_input:
            # A single malformed entry must not discard the whole batch:
            # record it and keep going so valid dishes still commit.
            try:
                if not isinstance(entry, dict):
                    raise ValueError("each dish must be an object")
                name = normalize_dish_name(require_arg(entry, "name"))
                if name in existing:
                    skipped.append(name)
                    continue
                ingredients = normalize_ingredients(require_arg(entry, "ingredients"))
                conflicts = similar_name_conflicts(ingredients, stored)
                if conflicts:
                    raise ValueError(similar_names_message(conflicts))
                new_dish = Dish(name=name, instructions=entry.get("instructions"))
                for ing, essential in ingredients.items():
                    new_dish.add_ingredient(ing, essential)
                dishes.append(new_dish)
                existing.add(name)
                added.append(name)
                for ing in new_dish.ingredients:
                    stored.add(ing, f"already in the recipe '{name}'")
            except ValueError as exc:
                entry_name = entry.get("name") if isinstance(entry, dict) else None
                failed.append({"name": entry_name, "error": str(exc)})

        if added:
            dish_repo.save(dishes)

    return {"added": added, "skipped": skipped, "failed": failed}
