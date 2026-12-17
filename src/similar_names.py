"""Spot an ingredient name that is a stored one in another form.

The catalog and the fridge match ingredients by exact name, so "tomate" saved
next to a stored "tomates" splits one ingredient in two: a recipe that says
one never matches a fridge that says the other, and the counts no longer add
up. skill.md tells the agent to reuse the stored spelling, but an agent that
has not looked at the fridge lately cannot know what it is, while the tool
that is about to save the name always can.

Pure functions, no I/O: the handlers bring the names.
"""

import unicodedata
from collections.abc import Collection


def fold(text: str) -> str:
    """Drop accents and the tilde of ñ: "limón" -> "limon", "piñones" -> "pinones"."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _plurals(word: str) -> set[str]:
    """The plural forms *word* could take, in Spanish or in English."""
    forms = {word + "s", word + "es"}         # tomate -> tomates, limon -> limones
    if word.endswith("z"):
        forms.add(word[:-1] + "ces")         # nuez -> nueces
    if word.endswith("y"):
        forms.add(word[:-1] + "ies")         # berry -> berries
    if word.endswith("f"):
        forms.add(word[:-1] + "ves")         # leaf -> leaves
    return forms


def _words(name: str) -> tuple[str, ...]:
    return tuple(fold(name).split())


def _same_words(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    if len(a) != len(b):
        return False
    for x, y in zip(a, b, strict=True):
        if x == y:
            continue
        shorter, longer = (x, y) if len(x) < len(y) else (y, x)
        if longer not in _plurals(shorter):
            return False
    return True


def is_variant(a: str, b: str) -> bool:
    """Whether *a* and *b* are one ingredient name in two forms.

    Word by word, each pair must be the same word once accents are dropped, or
    one the plural of the other: "pimiento verde" and "pimientos verdes",
    "calabacin" and "calabacín". A different number of words is a different
    ingredient ("tomate" and "tomate pera"), and so is a different word
    ("pimienta" and "pimiento"). A name is not a variant of itself.
    """
    return a != b and _same_words(_words(a), _words(b))


class NameIndex:
    """Stored ingredient names, each with where it is stored.

    The folded words of each name are computed once, on the way in, so looking
    up a call's worth of new names against a whole catalog does not fold every
    stored name again for each of them.
    """

    def __init__(self) -> None:
        self._where: dict[str, str] = {}
        self._words: dict[str, tuple[str, ...]] = {}

    def add(self, name: str, where: str) -> None:
        """Record *name*, unless it is already recorded: the first place wins."""
        if name not in self._where:
            self._where[name] = where
            self._words[name] = _words(name)

    def __contains__(self, name: object) -> bool:
        return name in self._where

    def where(self, name: str) -> str:
        return self._where[name]

    def variant_of(self, name: str, *, ignore: Collection[str] = ()) -> str | None:
        """A recorded name, not in *ignore*, that *name* is another form of, or ``None``."""
        words = _words(name)
        for stored, stored_words in self._words.items():
            if stored != name and stored not in ignore and _same_words(words, stored_words):
                return stored
        return None
