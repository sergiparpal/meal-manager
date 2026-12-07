# DII guide: building one dish step by step

This file belongs to the skill `meal_manager:assistant`: read the skill itself first. The sections named here in italics, such as *Always confirm before saving* and *Dish names*, are in the skill.

### DII tools

- `init_ingredient_session` — Start a session with ranked ingredients
- `dii_add_suggested` — Accept the current suggestion
- `dii_skip_suggested` — Reject the current suggestion without adding it
- `dii_remove_ingredient` — Remove an already selected ingredient
- `dii_add_manual` — Add a custom ingredient
- `dii_clear_all` — Clear all selected ingredients
- `finalize_ingredient_session` — Save and close the session
- `dii_get_state` — Query the state without modifying it

### Conversational flow

**1. Start**

When the user wants to create a dish interactively, generate a ranked list of ingredients by relevance. Call `init_ingredient_session` with two parallel arrays:

```json
{
  "dish_name": "pasta carbonara",
  "ingredients": ["spaghetti", "eggs", "bacon", "parmesan", "black pepper", "garlic"],
  "is_essential": [true, true, true, false, false, false],
  "pre_select_top_n": 3
}
```

The response includes:
- `essential_ingredients` / `optional_ingredients` — already selected
- `current_suggestion` — ingredient being proposed now
- `next_actions` — which tools you can use
- `instructions` — guide for your next message

**2. Presentation to the user**

After each tool, show the state in natural text:

> **Pasta Carbonara**
> 
> Selected: spaghetti, eggs, bacon
> 
> I suggest: **parmesan** (optional). Should I add it, skip it, or would you like something else?

Don't use long option lists. A direct question is more natural.

**3. Interpret the user's response**

The user responds with free text. Interpret their intent:

| User response | Your action |
|---------------|-------------|
| "yes", "sure", "add it", "I want it" | `dii_add_suggested` |
| "no", "skip", "next", "I don't like it" | `dii_skip_suggested` |
| "remove X", "delete X", "without X" | `dii_remove_ingredient` with `ingredient: "X"` |
| "add X", "also X", "and X" | `dii_add_manual` with `ingredient: "X"` |
| "done", "save", "finish", "that's it" | Show the list you'd save and ask (see *Always confirm before saving*) |
| "yes" or "save it" in reply to that list | `finalize_ingredient_session` |
| "clear all", "start over" | `dii_clear_all` |
| "what do I have?", "status" | `dii_get_state` |

**4. Loop**

After each action, the tool response gives you `next_actions` and `instructions`. Use them to guide your next message to the user. Repeat until finalized.

**5. Recalculation**

If `recalculation_needed` is `true` (it happens when you remove an essential ingredient, or clear a selection with `dii_clear_all`), generate a new ranked list and call `init_ingredient_session` again, **passing the existing `session_id`** and the same `dish_name`, unless the user has agreed to a new name (see *Dish names*). The session is reset in place — the same id keeps working.

```json
{
  "session_id": "the-same-id-as-before",
  "dish_name": "potato omelette",
  "ingredients": ["eggs", "onion", "olive oil", "ham"],
  "is_essential": [true, false, false, false]
}
```

Then say what changed and show the new state, as in step 2. The new list can select different ingredients than the old one, so name everything that is selected now, not only what changed:

> You've removed potatoes from the omelette, so I've regenerated the suggestions.
> 
> Selected: eggs, onion, olive oil
> 
> I suggest: **ham** (optional). Should I add it?

**6. Finalization**

`finalize_ingredient_session` saves the ingredients to the fridge and creates/updates the dish. Both commits are enabled by default; pass `commit_to_fridge: false` to skip the fridge update or `commit_to_dish: false` to skip saving the recipe.

The response reports what happened:

- `committed_to_fridge` / `committed_to_dish` — whether each commit **ran**, not whether it changed anything. A session whose ingredients were all already stocked still reports `true`.
- `fridge_items_added` — how many ingredients were actually new to the fridge. Use this for the confirmation message: say what you added only when this is above `0`, and don't claim a fridge update on `0`.
- `warning` — present when the session was already finalized, or when nothing was selected so the catalog was left alone. Relay it instead of reporting success.

Confirm:

> Done! I've saved **pasta carbonara** with 6 ingredients, and added the 2 you didn't have to the fridge.

### Ingredient format for init

- `ingredients`: array of names, ordered from most to least relevant
- `is_essential`: parallel array of booleans (true = essential, false = optional)
- `pre_select_top_n`: how many to auto-select (default: 3). Must be a non-negative integer. A value that isn't one is rejected outright rather than quietly replaced with the default — omit the key if you want 3, don't send a placeholder.
- The order defines the priority ranking
- Ingredient names are canonicalized as the session is built, so a name previously merged via `merge_ingredient_alias` is stored under its canonical spelling. The session can therefore echo back a name different from the one you sent: present what the tool returns, not what you typed. `dii_remove_ingredient` resolves aliases too, so either spelling removes the right ingredient.
