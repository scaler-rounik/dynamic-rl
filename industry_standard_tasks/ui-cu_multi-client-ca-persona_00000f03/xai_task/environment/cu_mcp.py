#!/usr/bin/env python3
"""Computer-use MCP server (stdio) over /usr/local/bin/sky_linux: the agent's tools in a `tools: cu` persona.

The agent works like a person at the screen: screenshot, click, move, drag, scroll, press_key and type_text, nothing
else. The server never runs a shell: each tool runs sky_linux with a fixed subcommand and a JSON argument on stdin.

Keys are an allowlist (no Alt / Super / Ctrl+Alt, no browser shortcuts that open the address bar, devtools, files or
new windows): sky_linux itself accepts alt+f4 and ctrl+alt+t, which would close the kiosk or open a terminal.
sky_linux has no backspace key, so `backspace` is sent as shift+left then delete.

Protocol: MCP over stdio, one JSON-RPC 2.0 message per line (initialize, tools/list, tools/call, ping).
Every call is appended (without image data) to $CU_MCP_LOG (default /home/ubuntu/cu-mcp/calls.jsonl).
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import time

SKY = "/usr/local/bin/sky_linux"
ENV = {**os.environ, "DISPLAY": os.environ.get("DISPLAY", ":0"),
       "XAUTHORITY": os.environ.get("XAUTHORITY", "/opt/xvfb/.Xauthority")}
LOG = os.environ.get("CU_MCP_LOG", "/home/ubuntu/cu-mcp/calls.jsonl")
W, H = (int(v) for v in os.environ.get("CU_SCREEN", "1024x576").split("x")[:2])
MAX_TEXT = 5000

# key names the agent may use -> sky_linux's names (it refuses escape, backspace, pageup, pagedown)
ALIAS = {"escape": "esc", "enter": "return", "pageup": "pgup", "page_up": "pgup", "pagedown": "pgdn",
         "page_down": "pgdn", "del": "delete", "control": "ctrl", "arrowup": "up", "arrowdown": "down",
         "arrowleft": "left", "arrowright": "right", "spacebar": "space"}
NAMED = {"return", "tab", "esc", "delete", "space", "up", "down", "left", "right", "home", "end", "pgup", "pgdn",
         "f5", "backspace"}
CHARS = re.compile(r"^[a-z0-9`\-=\[\]\\;',./]$")
# ctrl (+shift) combos a person needs on a web form; everything else with ctrl is refused (ctrl+l address bar, t/n new
# tab/window, w/q close, o open file, s save, p print, u view source, j downloads, h history, shift+i/j/c devtools)
CTRL_OK = {"a", "c", "v", "x", "z", "y", "f", "r", "0", "home", "end", "left", "right", "up", "down", "tab",
           "pgup", "pgdn", "return", "delete", "backspace"}
CTRL_SHIFT_OK = {"z", "tab", "left", "right", "home", "end"}


def log(rec: dict) -> None:
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), **rec}) + "\n")
    except OSError:
        pass


def sky(cmd: str, arg: dict | None = None, timeout: int = 60) -> str:
    p = subprocess.run([SKY, cmd], input=json.dumps(arg or {}) + "\n", capture_output=True, text=True, env=ENV,
                       timeout=timeout)
    if p.returncode:
        raise ValueError((p.stdout + p.stderr).strip()[-300:] or f"sky_linux {cmd} failed")
    return p.stdout.strip()


def key_combo(raw: str) -> list[str]:
    """The sky_linux key strings to send for one allowed combo (backspace becomes two), or ValueError."""
    parts = [ALIAS.get(p, p) for p in raw.strip().lower().replace(" ", "").split("+") if p]
    if not parts:
        raise ValueError("empty key")
    *mods, base = parts
    if len(set(mods)) != len(mods) or any(m not in ("ctrl", "shift") for m in mods):
        raise ValueError(f"key {raw!r} refused: only ctrl and shift modifiers are available")
    if base not in NAMED and not CHARS.match(base):
        raise ValueError(f"key {raw!r} refused: not an available key")
    if "ctrl" in mods and base not in (CTRL_SHIFT_OK if "shift" in mods else CTRL_OK):
        raise ValueError(f"key {raw!r} refused: that shortcut is not available")
    if base == "backspace":
        if mods:
            raise ValueError("backspace takes no modifiers")
        return ["shift+left", "delete"]
    return ["+".join(mods + [base])]


def point(a: dict, kx: str = "x", ky: str = "y") -> tuple[int, int]:
    x, y = int(a[kx]), int(a[ky])
    if not (0 <= x < W and 0 <= y < H):
        raise ValueError(f"({x}, {y}) is outside the {W}x{H} screen")
    return x, y


def screenshot(_a: dict) -> list[dict]:
    out = json.loads(sky("get_screenshot"))
    path = out[0]["filepath"]
    with open(path, "rb") as f:
        data = f.read()
    try:
        os.remove(path)
    except OSError:
        pass
    mime = "image/png" if path.endswith(".png") else "image/jpeg"
    return [{"type": "text", "text": f"Screenshot of the {W}x{H} screen; click coordinates are screen pixels."},
            {"type": "image", "data": base64.b64encode(data).decode(), "mimeType": mime}]


def click(a: dict) -> str:
    x, y = point(a)
    button = a.get("button", "left")
    if button not in ("left", "right", "middle"):
        raise ValueError("button must be left, right or middle")
    n = int(a.get("clicks", 1))
    if not 1 <= n <= 3:
        raise ValueError("clicks must be 1, 2 or 3")
    sky("click", {"x": x, "y": y, "mouse_button": button, "click_count": n})
    return f"clicked {button} x{n} at ({x}, {y})"


def move(a: dict) -> str:
    x, y = point(a)
    sky("move", {"x": x, "y": y})
    return f"moved to ({x}, {y})"


def drag(a: dict) -> str:
    fx, fy = point(a, "from_x", "from_y")
    tx, ty = point(a, "to_x", "to_y")
    sky("drag", {"from_x": fx, "from_y": fy, "to_x": tx, "to_y": ty})
    return f"dragged ({fx}, {fy}) -> ({tx}, {ty})"


def scroll(a: dict) -> str:
    d = a.get("direction")
    if d not in ("up", "down", "left", "right"):
        raise ValueError("direction must be up, down, left or right")
    px = int(a.get("pixels", 400))
    if not 1 <= px <= 5000:
        raise ValueError("pixels must be 1-5000")
    arg = {"direction": d, "pixels": px}
    if "x" in a or "y" in a:
        arg["x"], arg["y"] = point(a)
    sky("scroll", arg)
    return f"scrolled {d} {px}px" + (f" at ({arg['x']}, {arg['y']})" if "x" in arg else "")


def press_key(a: dict) -> str:
    keys = key_combo(str(a.get("key", "")))
    n = int(a.get("repeat", 1))
    if not 1 <= n <= 50:
        raise ValueError("repeat must be 1-50")
    for _ in range(n):
        for k in keys:
            sky("press_key", {"key": k})
    return f"pressed {a['key']}" + (f" x{n}" if n > 1 else "")


def type_text(a: dict) -> str:
    t = str(a.get("text", ""))
    if not t or len(t) > MAX_TEXT:
        raise ValueError(f"text must be 1-{MAX_TEXT} characters")
    sky("type_text", {"text": t}, timeout=120)
    return f"typed {len(t)} characters"


XY = {"x": {"type": "integer", "description": f"screen x, 0-{W - 1}"},
      "y": {"type": "integer", "description": f"screen y, 0-{H - 1}"}}
TOOLS = {
    "screenshot": (screenshot, "Take a screenshot of the whole screen. Coordinates in the image are the screen "
                               "pixels the other tools use.", {}, []),
    "click": (click, "Click at a screen position.",
              {**XY, "button": {"type": "string", "enum": ["left", "right", "middle"], "default": "left"},
               "clicks": {"type": "integer", "minimum": 1, "maximum": 3, "default": 1,
                          "description": "2 for a double click"}}, ["x", "y"]),
    "move": (move, "Move the mouse pointer (hover) without clicking.", XY, ["x", "y"]),
    "drag": (drag, "Press the left button at one point, move to another and release.",
             {"from_x": XY["x"], "from_y": XY["y"], "to_x": XY["x"], "to_y": XY["y"]},
             ["from_x", "from_y", "to_x", "to_y"]),
    "scroll": (scroll, "Scroll with the mouse wheel, at a position if given (else where the pointer is).",
               {"direction": {"type": "string", "enum": ["up", "down", "left", "right"]},
                "pixels": {"type": "integer", "minimum": 1, "maximum": 5000, "default": 400}, **XY}, ["direction"]),
    "press_key": (press_key, "Press a key or shortcut, e.g. Enter, Tab, Escape, Backspace, Delete, Up, PageDown, "
                             "Home, ctrl+a, ctrl+c, ctrl+v, shift+tab, ctrl+tab. Only ctrl and shift modifiers.",
                  {"key": {"type": "string"},
                   "repeat": {"type": "integer", "minimum": 1, "maximum": 50, "default": 1}}, ["key"]),
    "type_text": (type_text, "Type text into the focused field.",
                  {"text": {"type": "string", "maxLength": MAX_TEXT}}, ["text"]),
}


def handle(msg: dict) -> dict | None:
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:                      # notifications (initialized, cancelled): no reply
        return None
    if method == "initialize":
        result = {"protocolVersion": params.get("protocolVersion", "2024-11-05"),
                  "capabilities": {"tools": {"listChanged": False}},
                  "serverInfo": {"name": "computer-use", "version": "1.0"}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [{"name": n, "description": d,
                             "inputSchema": {"type": "object", "properties": props, "required": req,
                                             "additionalProperties": False}}
                            for n, (_f, d, props, req) in TOOLS.items()]}
    elif method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        t0 = time.time()
        try:
            if name not in TOOLS:
                raise ValueError(f"unknown tool {name!r}")
            out = TOOLS[name][0](args)
            content = out if isinstance(out, list) else [{"type": "text", "text": out}]
            result, ok = {"content": content, "isError": False}, True
        except (ValueError, KeyError, TypeError, subprocess.TimeoutExpired, OSError) as e:
            result, ok = {"content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}, False
        log({"tool": name, "args": args, "ok": ok, "s": round(time.time() - t0, 2),
             **({} if ok else {"error": result["content"][0]["text"][:300]})})
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            reply = handle(msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
