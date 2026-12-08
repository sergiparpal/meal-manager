"""Tool: dii_skip_suggested — reject the current DII suggestion."""

from ..dii import skip_suggested_ingredient
from ._common import require_arg, tool_handler

NAME = "dii_skip_suggested"

SCHEMA = {
    "description": (
        "Skip the suggested ingredient while building a recipe step by step. "
        "Rejects it without adding it and advances to the next suggestion."
    ),
    "type": "object",
    "properties": {
        "session_id": {
            "type": "string",
            "description": "Active DII session ID",
        },
    },
    "required": ["session_id"],
}


@tool_handler(NAME, SCHEMA)
def HANDLER(args: dict, **kwargs):
    return skip_suggested_ingredient(require_arg(args, "session_id"))
