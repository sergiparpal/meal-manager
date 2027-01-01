# Contributing

Contributions are welcome. To get started:

1. Fork the repository.
2. Create a feature branch (`git checkout -b feature/my-feature`).
3. Point git at the versioned hooks once, so both suites run before every commit: `git config core.hooksPath .githooks`.
4. Make your changes and verify them with `python3 test_unit.py` and `python3 test_integration.py`.
5. Commit your changes and open a Pull Request. CI runs both scripts on the pull request automatically.

Please ensure all ingredient and dish names follow the lowercase/stripped normalization convention used throughout the codebase.

How the plugin works inside (the design, the tools, every feature in detail and the data files) is in [docs/how-it-works.md](docs/how-it-works.md).

## Working from a local checkout

To hack on the plugin itself — or to try a change before it lands — clone the repository:

```bash
git clone https://github.com/sergiparpal/meal-manager.git
```

Verify your interpreter is in range (`python3 --version` should report 3.12+), then run both suites to confirm the checkout is healthy:

```bash
python3 test_unit.py
```

```bash
python3 test_integration.py
```

Neither suite touches the real `data/` directory — see [Running the Integration Test](#running-the-integration-test).

To install your working copy into Hermes, point the installer at the checkout with a `file://` URL. It is cloned like any other Git remote (after a local-scheme warning), so commit your changes first — the working tree itself is not copied:

```bash
hermes plugins install file:///absolute/path/to/meal-manager --enable
```

No package manager or virtual environment is required to *run* the plugin — it has zero external runtime dependencies. Contributors who want to run the type, lint, or coverage checks locally do need a virtualenv for those tools; see [Continuous Integration](#continuous-integration).

## Interactive Examples

Each tool lives in its own module under `src/handlers/` and exposes a `HANDLER` callable. Since the package uses relative imports, standalone invocation requires bootstrapping it via `importlib`:

```bash
# Get dinner suggestions based on current fridge contents
python3 -c "
import sys, importlib, pathlib
sys.path.insert(0, str(pathlib.Path('.').resolve().parent))
m = importlib.import_module('.src.handlers.get_meal_suggestions', pathlib.Path('.').resolve().name)
print(m.HANDLER({}))
"
```

Swap `get_meal_suggestions` for any other module under `src/handlers/`, for example:

- `update_fridge_inventory.HANDLER({'action': 'add', 'ingredients': ['chicken', 'rice']})`
- `update_fridge_inventory.HANDLER({'action': 'set', 'ingredients': {'milk': {'count': 2, 'expires_on': '2026-08-01'}}})`
- `get_quick_shopping_list.HANDLER({})`
- `register_cooked_meal.HANDLER({'dish_name': 'rice with chicken'})`
- `set_dish_instructions.HANDLER({'dish_name': 'rice with chicken', 'instructions': 'Brown the chicken, add rice, simmer 20 min.'})`
- `get_dish_recipe.HANDLER({'dish_name': 'rice with chicken'})`
- `list_cooking_history.HANDLER({'dish_name': 'rice with chicken'})`
- `merge_ingredient_alias.HANDLER({'from_name': 'tomatoes', 'to_name': 'tomato'})`

## Running the Integration Test

```bash
python3 test_integration.py
```

This script creates a throw-away temp directory, points the repositories and DII session store at it via `configure()`, seeds its own fixtures, and exercises all twenty-seven tools end-to-end. The real `data/` files are never touched — the temp directory is deleted on teardown.

For the fastest feedback on pure domain logic, run `python3 test_unit.py`. It covers the dataclass, scoring, shopping, weight-tuning, cooking-event, alias, expiry, similar-name, and ingredient-normalization helpers, plus the data lock and the atomic writes, without touching `data/`.

## Continuous Integration

Both scripts also run in GitHub Actions ([`.github/workflows/tests.yml`](.github/workflows/tests.yml)) on every push to `main`, on every pull request, and on manual dispatch. The `tests` job runs on `ubuntu-latest` across a Python **3.12, 3.13, and 3.14** matrix — the project declares 3.12+, so the whole supported range is tested rather than just the floor, which is free to do with no runtime dependencies to install. Each leg runs `test_unit.py` followed by `test_integration.py`, and `fail-fast` is off so one failing version does not hide the others.

Two further jobs run alongside it, both using development-only tools that the plugin itself never imports:

- **`types`** — `mypy` over the whole package. The repository directory name contains a hyphen, which is not a valid Python package name, so the job symlinks the workspace under a valid one and points `MYPYPATH` at it.
- **`coverage`** — both suites under `coverage`, gated at `--fail-under=93`. This is a ratchet against silent decay, not a target: raise it when coverage rises, never lower it to make a build pass.

All three feed `ci-complete`, the single required status check — so any job added later must join its `needs:` list or it will not actually gate anything.

The `tests` job ends by checking that the suites left the checkout exactly as they found it: no `data/` under the repo root, and a clean `git status`. Both are needed. `data/` is gitignored, so `git status` stays quiet if a suite creates it, and a fresh checkout has none — its mere existence is the failure. The porcelain check then catches a suite writing anywhere else. The invariant was already stated in `AGENTS.md`; this is what makes it fail loudly instead of quietly eating a contributor's own `data/`.

## The pre-commit hook

The same two scripts also run before every commit, in about a second. The hook is versioned, but git only picks it up once you point it there — once per clone:

```bash
git config core.hooksPath .githooks
```

[`.githooks/pre-commit`](.githooks/pre-commit) runs `test_unit.py` and `test_integration.py`, stays quiet unless one fails, and needs no virtualenv. It deliberately does **not** run `mypy` or `coverage`: those are pinned development tools a fresh checkout does not have, and a hook that fails on a clean clone is a hook people turn off. They stay in CI, which is where the gate is.

Skip it with `git commit --no-verify` — reasonable for a docs-only commit, and not a way past a red suite: `main` requires `ci-complete`, so the commit still cannot merge.

A handful of checks in `test_unit.py` keep both nets honest: that the hook exists and is executable, that it runs both suites and needs nothing installed, that CI runs both suites and covers the declared Python floor, that every action in every workflow is pinned to a full SHA, and that every job feeds `ci-complete`. None of those failures announce themselves — a hook without its executable bit is skipped in silence, and a job left outside the gate simply never blocks anything.

## The README banner and the social preview

The banner at the top of the README is two SVG files, [`.github/assets/banner-light.svg`](.github/assets/banner-light.svg) and [`banner-dark.svg`](.github/assets/banner-dark.svg), and GitHub shows the one that matches the reader's theme: the same kitchen by day and at three in the morning. Their text is drawn as outlines so that it looks the same on every system, which also means it cannot be edited in the SVG. To change a word, edit [`.github/assets/make_banner.py`](.github/assets/make_banner.py) and run it again. Like `mypy` and `coverage`, it is a development tool that nothing in the plugin imports, and it has its own requirements: `fonttools`, `uharfbuzz` and `resvg-py` in a virtualenv, the Inter 4.0 fonts (`apt install fonts-inter` on Debian and Ubuntu), and two more from Google Fonts, Shrikhand for the title and Gochi Hand for the handwriting.

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install fonttools==4.69.1 uharfbuzz==0.57.0 resvg-py==0.5.0
```

```bash
curl -fL --create-dirs --output-dir .venv/fonts -O https://raw.githubusercontent.com/google/fonts/fd556f7502cdcff465a4e4af4b0375ff799a2783/ofl/shrikhand/Shrikhand-Regular.ttf -O https://raw.githubusercontent.com/google/fonts/47be017e2beab9d6980d93a2c49d85e4ed837867/ofl/gochihand/GochiHand-Regular.ttf
```

```bash
.venv/bin/python .github/assets/make_banner.py
```

With those versions it redraws the committed banners byte for byte. If the fonts are somewhere else, pass their folder with `--fonts`. When the words or the scene change, update the banner's `alt` text in the README too.

The kitchens are drawn in [`.github/assets/banner_scene.py`](.github/assets/banner_scene.py). The girl's head is the official drawing from the Hermes Agent repository, kept with its license in [`nous-girl.svg`](.github/assets/nous-girl.svg): do not redraw it, because her never changing her face is the joke. Keep the props true to the plugin. The calendar shows what was cooked and what not to repeat, not a menu for the week, because the plugin does not plan one.

The same run draws the social preview, the card shown where a link to the repository is shared: [`social-preview-light.png`](.github/assets/social-preview-light.png) and [`social-preview-dark.png`](.github/assets/social-preview-dark.png), 1280×640, with the banner's words and the same two kitchens, drawn again with her bigger and fewer things around her, because it is mostly seen small. On Linux x86-64 those versions redraw them byte for byte too. GitHub does not read the social preview from the repository and takes a single image: upload one by hand under Settings → General → Social preview, and again whenever it changes.
