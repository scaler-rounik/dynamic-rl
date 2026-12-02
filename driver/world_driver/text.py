"""Text sources for what simulated people write: seed_reuse, template, llm (pre-generated, stored)."""

from __future__ import annotations

import random
import re
from typing import Any, Callable

from .client import CloneClient
from .sqlutil import ident

_PLACEHOLDER = re.compile(r"\{(\w+)\}")


class TextSource:
    def __init__(self, client: CloneClient, pack: dict[str, Any], llm: Callable[..., str | None] | None = None):
        self.c = client
        self.pack = pack
        self.llm = llm
        self.prefer_llm = False  # "LLM writes people's text": prose columns use the LLM even when set to seed_reuse
        self._counts: dict[tuple[str, str, str], int] = {}

    def seed_reuse(self, table: str, column: str, rng: random.Random, avoid: Any = None,
                   where: str | None = None) -> Any:
        """An existing value of this column, picked deterministically (by rowid order) with the given RNG.
        `where` narrows the pool (e.g. only DM messages, only what real people wrote); an empty pool falls back
        to the whole column."""
        cond = f"{ident(column)} IS NOT NULL AND {ident(column)} != ''" + (f" AND ({where})" if where else "")
        key = (table, column, where or "")
        if key not in self._counts:
            self._counts[key] = int(self.c.scalar(f"SELECT count(*) FROM {ident(table)} WHERE {cond}") or 0)
        n = self._counts[key]
        if n == 0:
            return self.seed_reuse(table, column, rng, avoid) if where else avoid
        value = avoid
        for _ in range(3):
            k = rng.randrange(n)
            value = self.c.scalar(f"SELECT {ident(column)} FROM {ident(table)} WHERE {cond} "
                                  f"ORDER BY rowid LIMIT 1 OFFSET {k}")
            if value != avoid:
                return value
        return value

    def template(self, name: str, ctx: dict[str, Any], rng: random.Random) -> str | None:
        options = ((self.pack.get("text") or {}).get("templates") or {}).get(name) or []
        if not options:
            return None
        chosen = rng.choice(sorted(options))
        return _PLACEHOLDER.sub(lambda m: str(ctx.get(m.group(1), m.group(0))), chosen)

    def write(self, spec: dict[str, Any], table: str, column: str, ctx: dict[str, Any], rng: random.Random,
              avoid: Any = None, where: str | None = None) -> tuple[Any, str]:
        """(value, how) for one text column, by the process's text source with fallbacks."""
        source = spec.get("source") or (self.pack.get("text") or {}).get("source") or "seed_reuse"
        if self.prefer_llm and source == "seed_reuse" and _prose(avoid):
            source = "llm"  # people's prose (a message, a review); codes, colours and system templates stay as they are
        if source == "llm" and self.llm is not None:
            examples = [str(self.seed_reuse(table, column, random.Random(f"ex:{table}:{column}:{i}"), where=where))
                        for i in range(3)]
            out = self.llm(table, column, ctx, rng, examples=examples, now=ctx.get("now"))
            if out:
                return out, "llm"
            source = "seed_reuse"
        if source == "template":
            out = self.template(spec.get("template") or column, ctx, rng)
            if out:
                return out, "template"
        return self.seed_reuse(table, column, rng, avoid, where), "seed_reuse"


def _prose(value: Any) -> bool:
    """Text a person writes: several words, not a code, colour, path or JSON."""
    if not isinstance(value, str):
        return False
    v = value.strip()
    return len(v) >= 8 and " " in v and not v.startswith(("{", "[", "#", "/", "http")) and "\n{" not in v
