<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
    <img src=".github/assets/banner-light.svg" width="100%" alt="Meal Manager, a Hermes Agent plugin. What’s for dinner? Just ask. It knows your fridge, your recipes and what you ate lately. A cartoon of the girl in the Hermes Agent logo, who never changes her expression. By day she reads “Mom’s Recipes” in an apron that says “Manager” while the pot in front of her is on fire, under a calendar that says “pasta, pasta, pasta, NOT pasta”. At three in the morning, in the dark theme, she is at the fridge eating the leftover pasta.">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/sergiparpal/meal-manager/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/sergiparpal/meal-manager?style=flat-square&label=release&color=2e6b4e"></a>
  <a href="https://github.com/NousResearch/hermes-agent"><img alt="A plugin for Hermes Agent" src="https://img.shields.io/badge/Hermes%20Agent-plugin-2e6b4e?style=flat-square"></a>
  <img alt="Your data is kept in local files" src="https://img.shields.io/badge/your%20data-local%20files-2e6b4e?style=flat-square">
  <img alt="No API keys of its own" src="https://img.shields.io/badge/extra%20API%20keys-none-2e6b4e?style=flat-square">
</p>

<p align="center">
  <strong>A plugin for <a href="https://github.com/NousResearch/hermes-agent">Hermes Agent</a>, the AI assistant you can chat with from your computer, Telegram, WhatsApp and more.</strong><br>
  Tell it what you cook and what you buy; it tells you what to make tonight and what to pick up on the way home.
</p>

<p align="center">
  <a href="#your-first-dinner"><b>A first dinner</b></a> ·
  <a href="#in-hermes-desktop"><b>Watch it</b></a> ·
  <a href="#installation"><b>Install</b></a> ·
  <a href="#what-you-can-say"><b>What you can say</b></a> ·
  <a href="#common-questions"><b>Questions</b></a> ·
  <a href="#for-developers"><b>For developers</b></a>
</p>

## What it does

- 📝 **Tell it your recipes, once.** Name the dishes you usually make. It works out the ingredients and checks them with you before saving anything.
- 🛒 **Shop with a purpose.** Ask what to buy and it names the ingredient that gets you to a meal. Tell it what you bought and it updates the fridge.
- 🍽️ **Ask what's for dinner.** It suggests what you can cook with what you have, favoring dishes you haven't had lately.
- ✅ **Say what you ate.** It logs the meal, updates the fridge, and leaves that dish out of its suggestions for a couple of days.

No forms and no commands to learn: you talk to your assistant as you already do. Your recipes, fridge and cooking history are saved in a few plain files alongside Hermes, and the plugin needs no account and no API key of its own.

<p align="center">
  <img src="https://github.com/user-attachments/assets/842292a3-216c-4ed2-bb04-5c97f48f14e5" width="480" alt="Hermes Desktop, partway through a first evening. The agent has just asked which ingredients the user has on hand. The user types “A dozen eggs, spaghetti, bacon, potatoes, some parmesan and rice. Olive oil and salt I always have.” The agent uses four tools and replies: “I’d make carbonara tonight. You have everything for it, including parmesan. A potato omelette is another option. I’ve saved your ingredients and counted the dozen eggs as about three meals’ worth. I’ve marked olive oil and salt as staples.”">
</p>

<p align="center"><sub>Tell it what's in your fridge and it suggests tonight's dinner. A short cut from <a href="#in-hermes-desktop">the whole first evening</a>, recorded in Hermes Desktop.</sub></p>

---

## Your first dinner

Here is a first evening, from a fresh install to dinner. You only type the lines marked **You**; the agent picks the tools and does the bookkeeping. Its wording will differ from this, but the facts it gives you come from the tools: every reply below matches what the plugin actually returns for this conversation.

> **You:** What should I cook tonight?
>
> **Agent:** You don't have any recipes yet, so there's nothing to suggest. Tell me a few dishes you usually make and I'll set them up.
>
> **You:** Carbonara, potato omelette and chicken with rice.
>
> **Agent:** Here's what I'd save. Does it look right?
>
> - **Spaghetti carbonara:** spaghetti, eggs, bacon; parmesan and black pepper optional
> - **Potato omelette:** eggs, potatoes, olive oil; onion optional
> - **Chicken with rice:** chicken, rice; garlic and peppers optional
>
> **You:** Yes, but no onion in my omelette.
>
> **Agent:** Saved all three, without the onion. What's in your fridge right now?
>
> **You:** A dozen eggs, spaghetti, bacon, potatoes, some parmesan and rice. Olive oil and salt I always have.
>
> **Agent:** Got it. I've counted the eggs as about three meals' worth and the rest as one each. I won't count the olive oil or the salt, so tell me when you run out. Tonight you can make:
>
> 1. **Spaghetti carbonara** — the top pick, since you even have the parmesan
> 2. **Potato omelette**
>
> **You:** Carbonara it is.
>
> **Agent:** Enjoy! I've logged it, so carbonara won't come up again until the day after tomorrow. It used up the spaghetti and the bacon, and there are eggs left for about two more meals.

*The next day, on the way home:*

> **You:** I'm stopping at the store. What should I buy?
>
> **Agent:** **Chicken.** With the rice you already have, that's chicken with rice tonight. You're also out of spaghetti and bacon, if you want carbonara again later this week.
>
> **You:** Got chicken, and some garlic.
>
> **Agent:** Added. Tonight: **chicken with rice**, and the garlic puts it ahead of the potato omelette.

That is the whole loop: describe your recipes once, then just mention what you buy and what you cook. The plugin keeps track of the fridge, the portions and what you ate recently, and the agent answers from that. Ask *"how do I make it?"* and it reads the recipe back, cooking steps included once you've dictated them. More phrases are in [What you can say](#what-you-can-say).

### In Hermes Desktop

The same evening, recorded in Hermes Desktop. The replies come straight from the agent, so the wording differs from the walkthrough above, but the steps match: it offers to set up recipes, asks before saving them, turns the fridge into suggestions, logs the meal, and a new session picks up where the last one left off.

<details>
<summary><b>Watch the whole evening</b> (2:15)</summary>

<table align="center"><tr><td width="480">

https://github.com/user-attachments/assets/95c83aed-9559-4db6-b025-785f12bd053f

</td></tr></table>

**How it was recorded:** with Meal Manager v0.6.1 on Hermes v0.23.6, with GPT-6.1 Terra at medium reasoning through the ChatGPT Codex subscription, in a fresh profile with Hermes's memory and its background skill and memory review turned off, so nothing from earlier runs could leak in. The app's UI scale and chat text size were set to 150% so the text stays readable at README width. Both sessions ran the same day. Stretches where nothing changes on screen, while the agent works or before each message is sent, are shortened; nothing else is edited. The clip near the top of this page is the fourth message of the first session, cut the same way with shorter waits.

</details>

---

## Installation

You need [Hermes Agent](https://github.com/NousResearch/hermes-agent) and Python 3.12 or newer. Then one command:

```bash
hermes plugins install sergiparpal/meal-manager --enable
```

That is the whole setup: no build step, no dependencies to install, no configuration, and no credentials or API keys of its own. A fresh install starts with an empty fridge and no recipes, so just talk to the agent: *"What should I cook tonight?"*

### Which model to use

Meal Manager was tested end to end through the ChatGPT Codex subscription, in twelve scripted conversations: a first dinner, saving and correcting recipes, shopping, cooking, and deleting. GPT-6.2 Sol was tested with Meal Manager v0.6.1 on Hermes v1.0.2, and the other two with v0.4.0 on Hermes v0.23.1. Other providers have not been tested.

| Model | In those twelve conversations |
|---|---|
| ✅ GPT-6.1 Terra | All twelve right, at low, medium and high reasoning |
| ✅ GPT-6.2 Sol | All twelve right, at low, medium and high reasoning |
| ⚠️ GPT-6 Luna | Not recommended: it sometimes saved an ingredient a second time under another spelling, such as "tomate" next to "tomates", and once deleted a recipe without asking first |

Since v0.6.0 the plugin itself turns down a new name that is only a plural or an accent away from a stored one. In ten conversations where the fridge held "tomates" and the user said they had bought "tomate", Luna then kept one ingredient every time. Asking before deleting is still up to the model.

### Good to know

<details>
<summary><b>Using more than one Hermes profile</b></summary>

Hermes keeps plugins per profile, so the command above installs into the active profile only. To use the plugin in another profile, install it there as well:

```bash
hermes -p <profile> plugins install sergiparpal/meal-manager --enable
```

Each profile's copy keeps its own `data/`, so recipes, fridge and cooking history are separate per profile.

</details>

<details>
<summary><b>Checking that the agent has the skill</b></summary>

Installing registers the twenty-seven tools along with `skill.md` as the skill `meal_manager:assistant`, which tells the agent when and how to use them. Hermes v0.21.6 and later list that skill in the agent's skill index, so the agent knows to load it when the conversation turns to food. It does not appear under **Capabilities → Skills** in Hermes Desktop or in `hermes skills list`, because both list only the skills in Hermes's own skills folders; to check that the agent has it, ask the agent which skills it can load.

</details>

---

## What you can say

Once the plugin is installed in your Hermes agent, you never invoke any tool yourself. You talk to the agent in natural language and it translates your intent into the right tool calls. There are no commands to memorize — say what you mean and the agent will handle the bookkeeping.

Example phrases and what the agent will do behind the scenes:

**Deciding what to cook**

- *"What should I cook tonight?"* — ranks your cookable dishes and proposes the best one.
- *"We had carbonara."* — records the meal, keeps it out of the suggestions for two days, and takes one portion of each of its essential ingredients from the fridge.
- *"Why did my suggestions change?"* — says when the balance between what you have and what you haven't had lately last moved, and which meal moved it.

**Shopping**

- *"I'm heading to the grocery store, what should I buy?"* — lists the ingredients that unlock new dishes, the ones that get you to a meal with the fewest purchases first.
- *"I bought onions, peppers, and chicken."* — updates the fridge and proposes new meal ideas with what you have now.
- *"I bought a packet of flour."* — doesn't count it, since every recipe takes a different amount: it stays in stock until you say you've run out.
- *"We ran out of milk."* — marks it out of stock in the fridge inventory.
- *"Can I make lasagne tonight?"* — reports exactly what that dish is still missing.

**Managing the fridge**

- *"What do I have in the fridge?"* — returns the current inventory.
- *"Show me my fridge as a table, with a number on each row."* — lists everything with row numbers, so you can then say *"remove 4 and set 2 to two portions"*.
- *"Empty the fridge, I'm going on vacation."* — says how many ingredients would go, pantry staples included, and clears them once you say yes.
- *"The milk is good until Friday."* — records the date, and from then on the fridge list points out what is about to expire or already past its date.
- *"Scallions and spring onions are the same thing."* — merges the two names in your recipes and your fridge, and remembers it from then on.

**Teaching new recipes**

- *"I usually make potato omelette."* — the agent infers ingredients from culinary knowledge, shows them for your confirmation, then saves the recipe.
- *"Add lasagna, cannelloni, and paella to my recipes."* — adds several dishes in a single pass.
- *"Carbonara doesn't carry cream, fix the recipe."* — replaces the ingredient list of an existing dish.
- *"Delete the chicken curry recipe."* — asks you to confirm, then removes it from the catalog.
- *"What recipes do I have saved?"* — lists every dish in your catalog and what goes into it.
- *"For the omelette, fry the potatoes slowly, then…"* — saves the cooking steps with the recipe, and *"how do I make it?"* reads them back.

**Looking back**

- *"When did I last make paella?"* — finds it in your cooking history, and *"how often do I make it?"* gets you a count.

**Correcting mistakes**

- *"I didn't actually cook that yesterday."* — takes back yesterday's cook, so the dish can be suggested again without waiting for the cooldown, and puts back in the fridge what that cook used. The cook stays on record, marked as taken back.

**Picking ingredients one at a time**

When you add a new dish without listing its ingredients, the agent starts a step-by-step session. It proposes one ingredient at a time and you reply in plain text:

> **Agent:** I suggest **parmesan** (optional). Add it, skip it, or something else?
>
> **You:** skip — add pepper instead
>
> **Agent:** Added pepper. Next suggestion: **garlic** (optional)…

Reply naturally — *"yes"*, *"skip"*, *"remove X"*, *"also add Y"*, or *"done"* when finished. There's no menu to navigate.

**First time?** If your catalog is empty or has fewer than five dishes, the agent will proactively offer to help populate it — just tell it what you usually cook and it will infer ingredients, confirm them with you, and save everything in one batch.

---

## Common questions

<details>
<summary><b>Does it cost anything?</b></summary>

Meal Manager is free, and so is Hermes Agent: both are open source. What can cost money is the AI model Hermes talks to, and that depends on the provider you set up in Hermes: some charge for what you use, others come with a subscription. Meal Manager was tested through a ChatGPT subscription (see [Which model to use](#which-model-to-use)).

The plugin has no account, fee or API key of its own. It does add to what the agent reads: the list of its tools in every conversation, and in conversations about food, its instructions and your recipes and fridge as well. With a provider that charges for what you use, that extra reading is the plugin's only cost.

</details>

<details>
<summary><b>Does it work in my language?</b></summary>

It should. The agent talks with you in the language you write in, and saves recipes and ingredients under the names you use, accents included. Meal Manager has been tested end to end in English and in Spanish; other languages have not been tested.

The check that stops "tomate" and "tomates" from becoming two ingredients knows Spanish and English plurals, so in other languages it can miss one. If an ingredient ever ends up under two names, tell the agent they are the same thing and it merges them.

</details>

<details>
<summary><b>Where are my recipes kept, and who can see them?</b></summary>

In a few plain JSON files that the tools create when they first need them, in the plugin's `data/` folder on the computer where Hermes runs; each Hermes profile has its own. To keep a copy, copy that folder: in a default setup it is `~/.hermes/plugins/meal_manager/data/`. The formats are described in [How Meal Manager works](docs/how-it-works.md#data-format-reference).

You don't need to open those files to see what's in them. Just ask: *"show me my recipes"*, *"what's in my fridge?"* or *"what have I cooked lately?"*, and the agent lists it in the chat.

The plugin itself never connects to the internet. To answer you, though, the agent reads what it needs from those files, and what it reads becomes part of the conversation, which Hermes sends to your AI provider like everything else you write.

If the file with your recipes, your fridge or your cooking history gets damaged, say after a broken hand edit, the agent tells you, and the next save keeps the damaged file aside instead of writing over it.

</details>

<details>
<summary><b>Do I have to weigh food or count exact amounts?</b></summary>

No. The fridge keeps rough portions: about one meal's worth of an ingredient is one portion, and each meal you log uses one portion of each of its essential ingredients. When a count drifts from what's really there, just say so: *"there's rice for two more meals"*, *"we're out of milk"*.

Food you use a little at a time isn't counted at all: salt, oil and spices, but also a packet of flour or sugar, because every recipe takes a different amount and nobody knows how many it will cover. It stays in stock until you say *"we've run out of flour"*, and the next packet you buy isn't counted either. For anything else you'd rather not count, say so: *"don't count the rice"*.

</details>

<details>
<summary><b>Can I see my fridge as a table and change it by row number?</b></summary>

Yes, just ask: *"Show me what's in my fridge as a table, with a number on each row."* Then use the numbers: *"Remove 4 and set 2 to two portions."* The agent changes only those rows and tells you what it changed. When a row goes, the ones below it move up, so it shows you the table again with the new numbers.

How it looks depends on where you chat. Hermes Desktop shows a real table, the terminal shows text lined up in columns, and on Telegram you'll most likely get a numbered list. The numbers work the same way everywhere.

</details>

<details>
<summary><b>What if the agent gets something wrong?</b></summary>

Tell it, as you would tell a person. It can fix a recipe, correct what's in the fridge, take back a meal you didn't cook and put back what that meal used, or merge two names for the same ingredient; the phrases are under [What you can say](#what-you-can-say). With the [recommended models](#which-model-to-use), it also checks with you before saving a recipe, and before deleting one or emptying the fridge, which can't be undone.

</details>

<details>
<summary><b>How do I get updates?</b></summary>

With Hermes v1.0.4 or later, they arrive on their own. While its gateway is running, Hermes looks for plugin updates once a day, installs them and says so in your next chat. An update that needs your OK, such as one that adds a tool, waits until you run the command below.

To update yourself, on any version of Hermes:

```bash
hermes plugins update meal_manager
```

To turn automatic updates off, for all your plugins:

```bash
hermes plugins auto-update off
```

Both commands act on the active profile. For another one, put `-p <profile>` after `hermes`, as when installing.

</details>

<details>
<summary><b>Will an update erase my recipes?</b></summary>

No. Updating replaces the plugin's code and leaves its `data/` folder alone, so your recipes, fridge and cooking history stay as they are.

</details>

---

## For developers

Meal Manager is plain Python 3.12+ using only the standard library, and it keeps all its state in a few local JSON files.

- [CONTRIBUTING.md](CONTRIBUTING.md) covers working from a local checkout, the tests, the pre-commit hook and CI.
- [docs/how-it-works.md](docs/how-it-works.md) is the inside view: the design, the twenty-seven tools the agent calls, every feature in detail, the project layout and the data files.
- [skill.md](skill.md) is what the agent is told about when and how to call each tool, and [references/dii.md](references/dii.md) is the guide it reads before building a recipe step by step.

---

## License

This project is licensed under the **GNU General Public License v3.0**.

You may copy, distribute and modify the software as long as you track changes/dates in source files. Any modifications to or software including (via compiler) GPL-licensed code must also be made available under the GPL along with build & install instructions.

See the [LICENSE](LICENSE) file for the full license text.

The girl in the banner is the one in the [Hermes Agent](https://github.com/NousResearch/hermes-agent) logo, by Nous Research, used under its MIT license, which is in [`.github/assets/nous-girl.svg`](.github/assets/nous-girl.svg). Meal Manager is a community plugin, not a Nous Research project.
