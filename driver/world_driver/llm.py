"""The optional LLM layer: one small client, one shared actor prompt, strict JSON answers.

- Provider, model and the *name* of the key's env var come from llm.yaml; the key only from the environment
  (loaded from the gitignored .env). It is never printed, logged or written anywhere.
- Temperature 0 and a timeout; any error or invalid answer means "do nothing" (callers fall back to seed text).
- Every call is appended to an llm.jsonl (prompt, answer, latency, model), never the key.
- Episode text is generated before the run and cached by (seed, event id), so a rerun with the same seed reuses it.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import httpx
import yaml

from .registry import ROOT

SYSTEM_TEMPLATE = """\
You are {name}, {role}, using {product}. Right now it is {now}.
{persona}
You can only see what your own account can see; that is everything in the observation below and nothing else.

Rules:
- Behave like a real person using {product}: brief, natural, specific to what you can see.
- Never mention tasks, tests, simulations, AI, assistants, or what anyone should do next.
- If a request to you is vague, be strict: ask a short clarifying question or decline, do not guess.
- Never write placeholders such as "[insert link]" or "[name]". If you do not have something, say you will send it later.
- Doing nothing is a valid choice.
- Answer with exactly one JSON object and nothing else: {{"action": "<one of: {actions}>", "args": {{...}}, "reason": "<short>"}}
  {action_help}
"""


@dataclass
class LLMConfig:
    provider: str
    model: str
    base_url: str
    key_env: str
    temperature: float = 0.0
    timeout_s: float = 20.0
    max_tokens: int = 300

    @property
    def key(self) -> str | None:
        return os.environ.get(self.key_env) or None


def load_config(path: Path | None = None) -> LLMConfig | None:
    """The configured LLM, or None when there is no config, provider is `none`, or the key is not set."""
    path = path or ROOT / "llm.yaml"
    if not path.exists():
        return None
    raw = yaml.safe_load(path.read_text()) or {}
    if (raw.get("provider") or "none") == "none":
        return None
    cfg = LLMConfig(provider=raw["provider"], model=raw["model"], base_url=raw.get("base_url", ""),
                    key_env=raw.get("key_env", "OPENAI_API_KEY"), temperature=float(raw.get("temperature", 0)),
                    timeout_s=float(raw.get("timeout_s", 20)), max_tokens=int(raw.get("max_tokens", 300)))
    return cfg if cfg.key else None


class LLMClient:
    def __init__(self, cfg: LLMConfig, log_path: Path | None = None,
                 transport: Callable[[str, dict[str, Any], dict[str, str]], dict[str, Any]] | None = None):
        self.cfg = cfg
        self.log_path = log_path
        self._transport = transport  # tests inject a fake; default is HTTP

    def _post(self, url: str, body: dict[str, Any], headers: dict[str, str], timeout: float | None = None) -> dict[str, Any]:
        if self._transport:
            return self._transport(url, body, headers)
        r = httpx.post(url, json=body, headers=headers, timeout=timeout or self.cfg.timeout_s)
        r.raise_for_status()
        return r.json()

    def complete(self, system: str, user: str, purpose: str = "", max_tokens: int | None = None) -> str | None:
        """The model's text, or None on any error (logged, key never included)."""
        t0 = time.monotonic()
        text, error, usage = None, None, None
        limit = max_tokens or self.cfg.max_tokens
        try:
            if self.cfg.provider == "anthropic":
                body = {"model": self.cfg.model, "max_tokens": limit, "temperature": self.cfg.temperature,
                        "system": system, "messages": [{"role": "user", "content": user}]}
                data = self._post("https://api.anthropic.com/v1/messages", body,
                                  {"x-api-key": self.cfg.key or "", "anthropic-version": "2023-06-01"})
                text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
            else:
                body = {"model": self.cfg.model, "temperature": self.cfg.temperature, "max_tokens": limit,
                        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
                data = self._post(self.cfg.base_url.rstrip("/") + "/chat/completions", body,
                                  {"Authorization": f"Bearer {self.cfg.key or ''}"})
                text = data["choices"][0]["message"]["content"]
            usage = _usage(data)
        except Exception as exc:  # timeouts, HTTP errors, odd payloads: all mean "no answer"
            error = self._scrub(exc)
        self._log({"at": dt.datetime.now(dt.timezone.utc).isoformat(), "purpose": purpose, "provider": self.cfg.provider,
                   "model": self.cfg.model, "system_sha256": hashlib.sha256(system.encode()).hexdigest()[:16],
                   "system": system, "user": user, "response": text, "error": error, "usage": usage,
                   "latency_s": round(time.monotonic() - t0, 3)})
        return text

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], purpose: str = "",
             max_tokens: int = 1200) -> dict[str, Any] | None:
        """One tool-calling turn (OpenAI-compatible chat API). The assistant message, or None on any error."""
        t0 = time.monotonic()
        msg, error, usage = None, None, None
        try:
            if self.cfg.provider == "anthropic":
                raise NotImplementedError("the task agent needs an OpenAI-compatible provider in llm.yaml")
            body = {"model": self.cfg.model, "temperature": self.cfg.temperature, "max_tokens": max_tokens,
                    "messages": messages, "tools": tools, "tool_choice": "auto", "parallel_tool_calls": False}
            data = self._post(self.cfg.base_url.rstrip("/") + "/chat/completions", body,
                              {"Authorization": f"Bearer {self.cfg.key or ''}"}, timeout=max(self.cfg.timeout_s, 90))
            msg = data["choices"][0]["message"]
            usage = _usage(data)
        except Exception as exc:
            error = self._scrub(exc)
        self.last_error = error
        last = messages[-1] if messages else {}
        self._log({"at": dt.datetime.now(dt.timezone.utc).isoformat(), "purpose": purpose, "provider": self.cfg.provider,
                   "model": self.cfg.model, "system_sha256": hashlib.sha256(
                       str(messages[0].get("content") if messages else "").encode()).hexdigest()[:16],
                   "user": str(last.get("content"))[:2000], "response": json.dumps(msg, default=str)[:4000] if msg
                   else None, "error": error, "usage": usage, "turns": len(messages),
                   "latency_s": round(time.monotonic() - t0, 3)})
        return msg

    def _scrub(self, exc: Exception) -> str:
        error = f"{type(exc).__name__}: {str(exc)[:200]}"
        return error.replace(self.cfg.key, "***") if self.cfg.key else error

    def _log(self, record: dict[str, Any]) -> None:
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a") as fh:
                fh.write(json.dumps(record, default=str) + "\n")


def _usage(data: dict[str, Any]) -> dict[str, int] | None:
    """Token counts from an OpenAI or Anthropic response: {"input": n, "output": m}."""
    u = data.get("usage") or {}
    inp = u.get("prompt_tokens", u.get("input_tokens"))
    out = u.get("completion_tokens", u.get("output_tokens"))
    return {"input": int(inp or 0), "output": int(out or 0)} if inp is not None or out is not None else None


def parse_action(text: str | None, allowed: list[str]) -> dict[str, Any] | None:
    """One JSON object {"action", "args", "reason"} with an allowed action; anything else means do nothing."""
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(obj, dict) or obj.get("action") not in allowed or not isinstance(obj.get("args", {}), dict):
        return None
    return obj


def actor_prompt(world: Any, actor: str, now: dt.datetime, actions: dict[str, str], persona: str = "") -> str:
    product = world.clone.replace("rl_", "").replace("_", " ").title()
    role = f"a {actor.rsplit('-', 1)[0]}" if "-" in actor else "a person"
    help_ = "; ".join(f'"{a}": {h}' for a, h in actions.items())
    return SYSTEM_TEMPLATE.format(name=actor, role=role, product=product, now=now.strftime("%A %B %d %Y, %H:%M UTC"),
                                  persona=persona, actions=", ".join(actions), action_help=help_)


# ── text source "llm" ──────────────────────────────────────────────────────

class LLMWriter:
    """Text for new rows: one call per (table, column, event), cached by (seed, event id) for episodes."""

    def __init__(self, world: Any, client: LLMClient, cache_path: Path | None = None):
        self.world = world
        self.client = client
        self.cache_path = cache_path
        self.cache: dict[str, str] = json.loads(cache_path.read_text()) if cache_path and cache_path.exists() else {}
        self.event_id: str | None = None
        self.seed: int | None = None

    def key(self, table: str, column: str) -> str:
        return f"{self.seed}|{self.event_id}|{table}.{column}"

    def __call__(self, table: str, column: str, ctx: dict[str, Any], rng: random.Random,
                 examples: list[str] | None = None, now: dt.datetime | None = None) -> str | None:
        k = self.key(table, column)
        if k in self.cache:
            return self.cache[k]
        actions = {"write": 'args {"text": "<the new text>"}', "none": "args {} (write nothing)"}
        when = now or dt.datetime.now(dt.timezone.utc)
        shown = "\n".join(f"- {e}" for e in (examples or [])[:3])
        if ctx.get("conversation") is not None:  # a message in a conversation: write the next one in it
            system = actor_prompt(self.world, ctx.get("author_name") or ctx.get("actor") or "person", when, actions,
                                  persona="You are a member of this conversation.")
            history = "\n".join(ctx["conversation"]) or "(no messages yet)"
            user = (f"The conversation you are in (oldest first):\n{history}\n\n"
                    "Write the next message you send in it now: something you would naturally say at this point. "
                    "Continue what is being discussed (answer, add, ask), or if it has gone quiet, bring up something "
                    "small and ordinary. Do not repeat earlier messages. Match the others' tone and length.\n"
                    f"Other short messages in this app, for style only:\n{shown}")
        else:
            system = actor_prompt(self.world, ctx.get("actor") or "person", when, actions)
            user = (f"Write the `{column}` of a new {table.rstrip('s')} you are posting now.\n"
                    f"Context: {json.dumps({k2: v for k2, v in ctx.items() if isinstance(v, (str, int, float))})}\n"
                    "It must fit that context (for example its rating, and who or what it is about). "
                    "Write something new, not a copy of the examples.\n"
                    f"Recent ones by other people, for tone and length only:\n{shown}")
        answer = parse_action(self.client.complete(system, user, purpose=f"text {table}.{column}"), list(actions))
        text = (answer or {}).get("args", {}).get("text") if answer and answer["action"] == "write" else None
        if text:
            self.cache[k] = text
            if self.cache_path:
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                self.cache_path.write_text(json.dumps(self.cache, indent=1))
        return text


def writer_for(world: Any, log_path: Path | None = None) -> LLMWriter | None:
    cfg = load_config()
    if cfg is None:
        return None
    cache = ROOT / "runs" / ".llm-cache" / f"{world.clone}.json"
    return LLMWriter(world, LLMClient(cfg, log_path), cache)
