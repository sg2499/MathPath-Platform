"""Different questions from one mock set to the next (2026-12-29).

When an admin makes several sets of one mock in one go, each set should not
repeat the questions of the sets before it. IM and MM already look back at
recent mocks; YLM, PM and BM never did, and with their smaller number ranges
one sum could turn up in all ten sets.

This is a preference, never a rule that can fail a paper. A concept spends the
first half of its tries on questions no earlier set has, then takes back the
held ones, least used first, and only then anything the generator makes.

The YLM and PM generators start each sheet with their easiest sums and grow
harder question by question, so a concept asked for one or two only ever gave
the same handful ("add 1 with the complement of 10": six sums). In the second
quarter of the tries the ask therefore grows by one question at a time, which
reaches the next sums of the same concept and digit pattern, no further than
the middle of a sheet.

Outside MockSetBatch() nothing changes at all.
"""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Hashable, Iterator

_UsedByEarlierSets: ContextVar[Counter | None] = ContextVar("mock_set_questions_used", default=None)

_MIDDLE_OF_A_SHEET = 6


@contextmanager
def MockSetBatch() -> Iterator[Counter]:
    """Everything generated inside belongs to one run of sets."""
    Used: Counter = Counter()
    Token = _UsedByEarlierSets.set(Used)
    try:
        yield Used
    finally:
        _UsedByEarlierSets.reset(Token)


class ConceptFreshness:
    """One concept's share of one section, for one set."""

    def __init__(self, MaxAttempts: int) -> None:
        self._Used = _UsedByEarlierSets.get()
        self._FreshOnlyUntil = MaxAttempts // 2
        self._SameAskUntil = MaxAttempts // 4
        self._Held: dict[Hashable, dict[str, Any]] = {}

    def Ask(self, Remaining: int, Attempt: int) -> int:
        """How many questions to ask the generator for on this try."""
        if self._Used is None or not self._SameAskUntil <= Attempt < self._FreshOnlyUntil:
            return Remaining
        return max(Remaining, min(Remaining + Attempt - self._SameAskUntil + 1, _MIDDLE_OF_A_SHEET))

    def HeldBatch(self, Attempt: int) -> list[dict[str, Any]]:
        """The questions held back so far, least used first, once the fresh
        tries are over. Empty at every other moment."""
        if self._Used is None or Attempt != self._FreshOnlyUntil or not self._Held:
            return []
        return [self._Held[Key] for Key in sorted(self._Held, key=lambda Key: self._Used[Key])]

    def Hold(self, Signature: Hashable, Question: dict[str, Any], Attempt: int) -> bool:
        """True when an earlier set already has this question and there are
        still tries left to find one that none has."""
        if self._Used is None or Attempt >= self._FreshOnlyUntil or not self._Used.get(Signature):
            return False
        self._Held.setdefault(Signature, Question)
        return True

    def Take(self, Signature: Hashable) -> None:
        if self._Used is not None:
            self._Used[Signature] += 1
