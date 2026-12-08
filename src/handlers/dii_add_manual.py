"""Tool: dii_add_manual — add a user-typed ingredient outside the funnel."""

from ..dii import add_manual_ingredient
from ._common import normalize_ingredient_name, require_arg, tool_handler

NAME = "dii_add_manual"

SCHEMA = {
    "description": (
        "Add an ingredient the user names while building a recipe step by "
        "step. Use it for one that was not in the suggestion queue, when the "
        "user names a custom ingredient to add directly rather than accepting "
        "the current suggestion."
    ),
    "type": "object",
    "properties": {
        "session_id": {
            "type": "string",
            "description": "Active DII session ID",
        },
        "ingredient": {
            "type": "string",
            "description": "Ingredient name to add",
        },
        "is_essential": {
            "type": "boolean",
            "description": "True if essential, False if optional (default true)",
        },
    },
    "required": ["session_id", "ingredient"],
}


@tool_handler(NAME, SCHEMA)
def HANDLER(args: dict, **kwargs):
    # is_essential bool validation lives in engine.add_manual (the single owner).
    ingredient = normalize_ingredient_name(require_arg(args, "ingredient"))
    is_essential = args.get("is_essential", True)
    return add_manual_ingredient(
        require_arg(args, "session_id"), ingredient, is_essential
    )
