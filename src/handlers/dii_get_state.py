"""Tool: dii_get_state — read DII session state without mutating it."""

from ..dii import get_session_state
from ._common import require_arg, tool_handler

NAME = "dii_get_state"

SCHEMA = {
    "description": (
        "Get the state of a recipe being built step by step, without "
        "changing it. Returns the full session state including next_actions "
        "and instructions to guide the interaction flow."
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
    return get_session_state(require_arg(args, "session_id"))
