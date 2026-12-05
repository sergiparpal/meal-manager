"""Tool: add_dish — add a new recipe to the catalog."""

from ..dish import Dish
from ..repositories import dish_repo, fridge_repo
from ._common import (
    normalize_dish_name,
    normalize_ingredients,
    refuse_similar_names,
    require_arg,
    stored_names_index,
    tool_handler,
)

NAME = "add_dish"

SCHEMA = {
    "description": (
        "Add a new recipe to the catalog. Use when the user wants to teach "
        "the system a new dish. The ingredients dict maps ingredient name to "
        "a boolean: true = essential, false = optional. An ingredient name "
        "that is a stored one in another form (singular or plural, a missing "
        "accent) is turned down and nothing is saved: send it again with the "
        "stored name."
    ),
    "type": "object",
    "properties": {
        "dish_name": {
            "type": "string",
            "description": "name of the new dish",
        },
        "ingredients": {
            "oneOf": [
                {
                    "type": "object",
                    "additionalProperties": {"type": "boolean"},
                    "description": "ingredient name -> true (essential) or false (optional)",
                },
                {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "list of ingredient names (all default to essential)",
                },
            ],
            "description": (
                "Ingredients for the dish. Either an object mapping ingredient "
                "name to boolean (true = essential, false = optional), or a "
                "plain list of ingredient names (all treated as essential)."
            ),
        },
        "instructions": {
            "type": ["string", "null"],
            "description": (
                "Optional cooking steps for the dish. Can also be set later "
                "with set_dish_instructions."
            ),
        },
    },
    "required": ["dish_name", "ingredients"],
}


@tool_handler(NAME, SCHEMA)
def HANDLER(args: dict, **kwargs):
    ingredients = normalize_ingredients(require_arg(args, "ingredients"))
    name = normalize_dish_name(require_arg(args, "dish_name"))
    instructions = args.get("instructions")

    with dish_repo.lock:
        dishes = dish_repo.load()
        if any(d.name == name for d in dishes):
            raise ValueError(f"a dish called '{name}' already exists in the catalog.")
        refuse_similar_names(ingredients, stored_names_index(dishes, fridge_repo.load()))

        new_dish = Dish(name=name, instructions=instructions)
        for ing, essential in ingredients.items():
            new_dish.add_ingredient(ing, essential)
        dishes.append(new_dish)
        dish_repo.save(dishes)

    essential_count = sum(1 for v in new_dish.ingredients.values() if v)
    optional_count = len(new_dish.ingredients) - essential_count
    return f"Added '{name}' to the catalog ({essential_count} essential, {optional_count} optional ingredients)."
