"""Realistic in-meeting chat generator.

Each past class gets a chat that feels written by humans — varied
opening greetings, topic-specific student questions, casual
reactions/emojis, late entries, TA helpfulness, and a class-close
exchange. Volume scales with attendance.

Usage:
    chat_lines = build_chat(
        topic_key="fswd_w3_c2",
        topic_title="Functions, Closures, and Scope",
        duration_minutes=90,
        attendees=[Person(...), ...],
        ta_names=["Tyler Morgan", "Hannah Foster"],
        rng=random.Random(...),
    )
    # → list of (offset_seconds, sender_name, body, recipient) tuples
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from . import cast as cast_mod


@dataclass
class ChatLine:
    offset_seconds: int
    sender_name: str
    body: str
    recipient: str = "Everyone"


# ---------------------------------------------------------------------------
# Generic chunks reused across all classes
# ---------------------------------------------------------------------------
_OPENERS_TA = [
    "recording's on 🎥",
    "Recording started — welcome in!",
    "rec is on, audio check?",
    "Hi everyone! Recording is rolling.",
    "👋 audio/video looking good on my end",
    "We're live, hi all!",
]

_OPENERS_STUDENT = [
    "hi everyone 👋",
    "hi 👋",
    "good morning! (it's 9pm here lol)",
    "👋 from Austin",
    "👋",
    "hello!",
    "hey all 🙌",
    "morning! ☕",
    "hi sarah!!",
    "made it on time today 😅",
    "audio's good for me",
    "video's a bit laggy, will re-join",
    "joining from the road, sorry no video",
    "back from last week's office hours, ready for this 💪",
]

_LATE_ENTRY = [
    "sorry I'm late!",
    "missed the first 5 — what did I miss?",
    "joining late, work ran over 😬",
    "late, train delays sorry",
    "running 10 mins behind, catching up",
    "apologies, kid stuff. on now",
]

_REACTIONS = [
    "🎯", "🙌", "🔥", "👏", "lol", "haha", "yes!!", "ahhhh",
    "ohhh", "👀", "oh interesting", "got it", "makes sense",
    "lightbulb 💡", "wait what", "nooo way", "mind blown 🤯",
    "noted", "saving this", "screenshotting",
]

_QUICK_REPLIES_SARAH = [
    "great question",
    "yes — exactly",
    "good catch",
    "we'll cover that next class",
    "anyone else seeing the same thing?",
    "let me share my screen",
    "demo time 🧑‍💻",
    "5 min break in 2 mins",
    "we'll come back to that in Q&A",
    "see chat — I just dropped a link",
    "perfect example of what we just covered",
    "totally — and that's why we use X over Y",
]

_TA_HELPS = [
    "Posted the slides link in chat ⬆️",
    "Recording will be on the portal in ~30 min",
    "@{name} — there's a thread above with that exact question",
    "If you missed the first 10 min, we just intro'd the topic — recording will fill it in",
    "Office hours Friday 1pm if anyone wants more reps",
    "Code from today is on the cohort GitHub repo (fswd47-w{week})",
    "Quiz drops on the portal right after class",
    "Anyone need the Zoom transcript? We auto-generate it",
    "@everyone — pinning the demo link to the top of chat",
]

_CLOSERS_SARAH = [
    "alright wrapping up — see you Wednesday",
    "ok we're at time. great class!",
    "thanks everyone, see you next class",
    "wrapping. action items on the portal.",
    "ok that's a wrap — reach out in office hours if you're stuck",
    "see you all Friday 👋",
]

_CLOSERS_STUDENT = [
    "thanks Sarah! 🙏",
    "thank you!",
    "great class 🔥",
    "🙏🙏🙏",
    "thanks!! see you wed",
    "best class so far",
    "this clicked finally, thank you 🙏",
    "ty!",
    "🙌",
    "thanks both 🙏",
    "cya Wednesday!",
    "thank u! 👋",
]


# ---------------------------------------------------------------------------
# Per-topic technical exchanges. Each entry is a list of (speaker_role, text)
# where speaker_role is "student" / "sarah" / "ta".
# These get mixed in mid-class so the chat feels topic-specific.
# ---------------------------------------------------------------------------
_TopicExchange = list[tuple[str, str]]

_EXCHANGES: dict[str, _TopicExchange] = {
    "fswd_w1_c1": [
        ("student", "<button> vs <div role='button'> — does it really matter?"),
        ("sarah", "yes — keyboard, focus, screen-readers. don't fight the platform."),
        ("student", "is `aria-label` enough if I don't have a visible label?"),
        ("ta", "aria-label is fine for icon-only buttons, but label > aria-label whenever there's text"),
        ("student", "do screen readers actually announce <main> as a landmark?"),
        ("sarah", "yep — that's literally why it exists"),
    ],
    "fswd_w1_c2": [
        ("student", "wait so #id beats .class always?"),
        ("sarah", "always. specificity tuple goes (inline, ids, classes, types)"),
        ("student", "is !important ever ok"),
        ("sarah", "almost never. only to override third-party CSS you don't control."),
        ("student", "what about `all: unset`?"),
        ("sarah", "great in shadow-DOM, but for app code it's a sledgehammer. avoid."),
    ],
    "fswd_w1_c3": [
        ("student", "why are my flex children different heights with align-items: stretch?"),
        ("sarah", "you've probably set explicit heights somewhere. stretch only fills if children are auto-height."),
        ("student", "min-width: 0 — what??"),
        ("ta", "classic flex gotcha 🙃 long text in a child won't shrink without it"),
        ("student", "flex: 1 1 0 vs flex: 1 1 auto?"),
        ("sarah", "auto respects content size; 0 ignores it. usually you want 0."),
    ],
    "fswd_w2_c1": [
        ("student", "auto-fit vs auto-fill — i always forget"),
        ("sarah", "auto-fit collapses empty tracks. auto-fill keeps them. 90% of the time you want auto-fit."),
        ("student", "can I nest grid inside grid?"),
        ("sarah", "absolutely. each grid is its own context."),
        ("student", "should I still learn flexbox if I have grid"),
        ("ta", "yes — flex for 1d (toolbars, button rows), grid for 2d (page layouts)"),
    ],
    "fswd_w2_c2": [
        ("student", "transform vs top — same visual, why one is faster?"),
        ("sarah", "transform doesn't trigger layout. top does."),
        ("student", "will-change just on hover?"),
        ("sarah", "no — adding it on hover is too late. set it before the animation starts."),
        ("student", "what's the GPU layer thing"),
        ("ta", "browser promotes the element to its own composited layer. trade-off: more memory."),
    ],
    "fswd_w3_c1": [
        ("student", "typeof null is object?? why??"),
        ("sarah", "historic bug from JS 1995. they couldn't fix it without breaking the web."),
        ("student", "so === always?"),
        ("sarah", "yes. == has wild rules. [] == false is true. just say no."),
        ("student", "is `Number(x)` better than `+x`?"),
        ("ta", "they do the same thing but Number() reads better. taste."),
        ("student", "why does `0.1 + 0.2 !== 0.3` 😭"),
        ("sarah", "IEEE 754. all languages have this — JS just shows it to you."),
    ],
    "fswd_w3_c2": [
        ("student", "closure vs scope — same thing?"),
        ("sarah", "scope is where variables live. closure is a function carrying its scope around with it."),
        ("student", "the for-loop var bug — i thought we said let fixes it?"),
        ("ta", "let creates a new binding per iteration. var doesn't. demo coming up."),
        ("student", "so React's useState relies on closures?"),
        ("sarah", "exactly. that's literally the mechanism."),
        ("student", "memoize() — does it leak memory if i never clear cache?"),
        ("sarah", "yep. for unbounded keys, use a WeakMap or LRU. great instinct."),
    ],
    "fswd_w3_c3": [
        ("student", "map vs forEach — when which?"),
        ("sarah", "map if you want a new array. forEach if you just have side effects."),
        ("student", "reduce scares me 😅"),
        ("ta", "you're not alone. once you write 3 of them it clicks"),
        ("student", "is `[...arr]` the same as arr.slice()?"),
        ("sarah", "for arrays yes. spread is slightly clearer to read."),
    ],
    "fswd_w4_c1": [
        ("student", "event delegation — works for keyboard events too?"),
        ("sarah", "yes, anything that bubbles. focus/blur don't, use focusin/focusout."),
        ("student", "is innerHTML = '' actually bad?"),
        ("ta", "not bad — replaceChildren() is just slightly faster + safer (no XSS reparse)"),
        ("student", "do I need to remove event listeners on unmount?"),
        ("sarah", "in vanilla yes. in React, return a cleanup from useEffect."),
    ],
    "fswd_w4_c2": [
        ("student", "Promise.all vs allSettled — when which?"),
        ("sarah", "all if you want to fail fast. allSettled if partial success is ok."),
        ("student", "i forgot to return a promise inside .then and now my chain is broken"),
        ("ta", "haha welcome to the club. always return."),
        ("student", "can I cancel a promise"),
        ("sarah", "promises themselves no. wrap with AbortController for fetch — we'll see this Friday."),
    ],
    "fswd_w4_c3": [
        ("student", "fetch doesn't throw on 404?? 🤯"),
        ("sarah", "famous footgun. always check response.ok"),
        ("student", "await inside .map gives me an array of promises 🤔"),
        ("ta", ".map is sync. wrap with Promise.all(arr.map(...))"),
        ("student", "is async/await actually faster than promises"),
        ("sarah", "no — same engine. it's just easier to read."),
        ("student", "abortcontroller for typeahead — show again?"),
        ("sarah", "yes, doing it live in 2 min"),
    ],
    "fswd_w5_c1": [
        ("student", "JSX is HTML right?"),
        ("sarah", "looks like it. compiles to React.createElement calls."),
        ("student", "why capital letter for component names"),
        ("ta", "lowercase = HTML tag. capital = React component. it's how the parser distinguishes."),
        ("student", "why does my console.log print twice in dev"),
        ("sarah", "StrictMode double-invokes. production runs once. it's there to catch bad effects."),
    ],
    "fswd_w5_c2": [
        ("student", "lifting state — how high is too high"),
        ("sarah", "lowest common ancestor. not higher. you'll re-render too much."),
        ("student", "should I always destructure props"),
        ("ta", "personal taste — both work. pick a convention and stick with it."),
        ("student", "props vs state — i'm fuzzy"),
        ("sarah", "props are inputs. state is internal memory. props flow down, events flow up."),
    ],
    "fswd_w5_c3": [
        ("student", "controlled vs uncontrolled — when uncontrolled?"),
        ("sarah", "file inputs. one-shot reads. anything you'd use a ref for."),
        ("student", "index as key — is that REALLY bad"),
        ("sarah", "if your list never reorders or filters, fine. otherwise yes, bad."),
        ("student", "key={crypto.randomUUID()} — is that ok 😅"),
        ("ta", "noooo it changes every render. use a stable id from your data."),
        ("student", "ahhh ok ok ok"),
    ],
    "fswd_w6_c1": [
        ("student", "useEffect with [] runs once right?"),
        ("sarah", "yes. and twice in dev StrictMode."),
        ("student", "why does my setInterval fire forever"),
        ("ta", "you're not cleaning up. return a function from useEffect that clearInterval()s."),
        ("student", "exhaustive-deps yelling at me 😩"),
        ("sarah", "listen to it. 99% of the time it's right."),
        ("student", "but sometimes I genuinely want to skip a dep"),
        ("sarah", "useRef or useEffectEvent (RFC). but try not to."),
    ],
    "fswd_w6_c2": [
        ("student", "useReducer over useState — when?"),
        ("sarah", "if you have ~3+ actions and they interact. or when state transitions are tricky."),
        ("student", "is custom hook just a function with use prefix?"),
        ("ta", "essentially yes. the prefix makes the linter happy + signals intent."),
        ("student", "useCallback — actually needed?"),
        ("sarah", "rarely. only when you pass to memoized children or as effect deps."),
    ],
    "dsa_w1_c1": [
        ("student", "drop the constants — really?"),
        ("sarah", "for asymptotic analysis, yes. constants matter in practice but not in big-O."),
        ("student", "is recursion bad for big-O"),
        ("ta", "no — binary search is O(log n) and recursive. structure matters more than recursion."),
        ("student", "amortized O(1) — what is that"),
        ("sarah", "average over many ops. dynamic array push is amortized O(1) even though some pushes resize."),
    ],
    "dsa_w1_c2": [
        ("student", "two-pointer requires sorted array right?"),
        ("sarah", "often, not always. for two-sum sorted yes. for some patterns you sort first."),
        ("student", "sliding window is just two pointers?"),
        ("ta", "kind of — both move forward. window expands/shrinks based on a condition."),
        ("student", "when does sliding window NOT work"),
        ("sarah", "negative numbers in sums. or when removing the leftmost element doesn't cleanly update state."),
    ],
    "dsa_w2_c1": [
        ("student", "anagram — sort vs hash?"),
        ("sarah", "hash is O(n). sort is O(n log n). hash wins for big strings."),
        ("student", "what about palindrome with non-ascii"),
        ("ta", "you'll want String.prototype.normalize() for unicode. interview-only — usually they say ascii."),
    ],
    "dsa_w2_c2": [
        ("student", "longest substring without repeats — left jumps?"),
        ("sarah", "yes. when you see a repeat, left leaps past the previous occurrence."),
        ("student", "why not increment left one at a time"),
        ("ta", "correct but slower. jumping is O(n) total."),
        ("student", "in JS use Map or plain object?"),
        ("sarah", "Map for hot loops. object is fine but has prototype keys you may collide with."),
    ],
    "dsa_w3_c1": [
        ("student", "dummy node — when do I need one"),
        ("sarah", "any time the head might change. saves a special case at the top."),
        ("student", "Floyd's — why does it work"),
        ("ta", "if there's a cycle, fast catches slow inside it. simple math."),
    ],
    "dsa_w3_c2": [
        ("student", "monotonic stack — i always forget which direction"),
        ("sarah", "depends on the problem. for next greater, push indices, pop while stack top is smaller."),
        ("student", "why push indices not values"),
        ("ta", "so you can compute distance from stack top to current. values lose position info."),
    ],
    "dsa_w4_c1": [
        ("student", "is in-order on a non-BST useful?"),
        ("sarah", "less common but yes — for expression trees, in-order gives infix."),
        ("student", "iterative DFS — stack of what?"),
        ("ta", "stack of nodes you still need to visit. push children before popping current."),
    ],
    "dsa_w4_c2": [
        ("student", "why min-heap for top-K largest"),
        ("sarah", "min at the top means you can pop the smallest of your top-K when a bigger one comes."),
        ("student", "is heapify O(n) really?"),
        ("ta", "yes — counterintuitive but the math works. siftDown from middle to root."),
    ],
    "great_engineer": [
        ("student", "what do you mean by 'good is ambiguous' though"),
        ("sarah", "exactly — there's no single bar. we're talking averages, not exceptions."),
        ("student", "so what are the 5 things you'd actually expect from a strong engineer?"),
        ("sarah", "fundamentals, problem solving, one stack deep, system design basics, communication. covering each in turn today."),
        ("student", "any free resources you'd point us to?"),
        ("ta", "MIT OCW, freeCodeCamp, and the official docs of whatever stack you're learning. that's the trio."),
        ("student", "how do I evaluate my own skills if I'm self-taught"),
        ("sarah", "build something real, then read it back two weeks later. if you can explain every line, you understood it."),
        ("student", "how often should I be honest with myself about gaps"),
        ("sarah", "constantly. unstructured learning hides gaps — the eval step is what catches them."),
    ],
}


def _exchange_for(topic_key: str) -> _TopicExchange:
    """Return topic-specific exchanges, or empty list."""
    return _EXCHANGES.get(topic_key, [])


# ---------------------------------------------------------------------------
# Main builder
# ---------------------------------------------------------------------------
def build_chat(
    topic_key: str,
    topic_title: str,
    duration_minutes: int,
    attendees: list[cast_mod.Person],
    ta_names: list[str],
    rng: random.Random,
) -> list[ChatLine]:
    """Generate a realistic-looking chat for a single past meeting."""
    if not attendees:
        return []
    primary_ta = ta_names[0] if ta_names else "Tyler Morgan"
    secondary_ta = ta_names[1] if len(ta_names) > 1 else "Hannah Foster"

    # Pick a random subset of students who actively chat (most lurk).
    n_active = min(len(attendees), rng.randint(5, 9))
    active = rng.sample(attendees, n_active)

    lines: list[ChatLine] = []

    # ----- Open: 0-90s -----
    lines.append(ChatLine(rng.randint(20, 60),
                          primary_ta, rng.choice(_OPENERS_TA)))
    for _ in range(rng.randint(2, 4)):
        s = rng.choice(active)
        lines.append(ChatLine(rng.randint(45, 130),
                              s.display_name, rng.choice(_OPENERS_STUDENT)))

    # Sarah introduces the topic
    lines.append(ChatLine(rng.randint(140, 220),
                          "Sarah Mitchell",
                          rng.choice([
                              f"Today: {topic_title}. slides incoming.",
                              f"alright — {topic_title}. let's go.",
                              f"{topic_title} today. dropping the starter repo in chat.",
                              f"📚 {topic_title} — same drill as last class, stop me anytime",
                          ])))

    # Mid-class: weave topic-specific exchanges with reactions, late entries, TA helps
    duration_sec = duration_minutes * 60
    body_start = 240
    body_end = duration_sec - 240

    exchanges = list(_exchange_for(topic_key))
    rng.shuffle(exchanges)

    # Use up to 6 exchange turns spread through the body
    n_exchange = min(len(exchanges), 6)
    if n_exchange > 0:
        slot_size = (body_end - body_start) // (n_exchange + 1)
        for i in range(n_exchange):
            role, text = exchanges[i]
            t = body_start + slot_size * (i + 1) + rng.randint(-30, 30)
            if role == "student":
                speaker = rng.choice(active).display_name
            elif role == "ta":
                speaker = rng.choice([primary_ta, secondary_ta])
            else:  # sarah
                speaker = "Sarah Mitchell"
            lines.append(ChatLine(t, speaker, text))

    # Sprinkle reactions / quick replies / late entries / TA helps
    n_extras = rng.randint(4, 7)
    for _ in range(n_extras):
        t = rng.randint(body_start, body_end)
        kind = rng.choice(["reaction", "reaction", "ta_help", "late", "sarah_aside"])
        if kind == "reaction":
            speaker = rng.choice(active).display_name
            body = rng.choice(_REACTIONS)
        elif kind == "ta_help":
            speaker = rng.choice([primary_ta, secondary_ta])
            template = rng.choice(_TA_HELPS)
            body = template.format(
                name=rng.choice(active).first_name,
                week=topic_key.split("_")[1].lstrip("w") if "_w" in topic_key else "1",
            )
        elif kind == "late":
            speaker = rng.choice(active).display_name
            body = rng.choice(_LATE_ENTRY)
        else:
            speaker = "Sarah Mitchell"
            body = rng.choice(_QUICK_REPLIES_SARAH)
        lines.append(ChatLine(t, speaker, body))

    # ----- Close: last 5 min -----
    close_start = duration_sec - 240
    lines.append(ChatLine(close_start + rng.randint(0, 30),
                          "Sarah Mitchell", rng.choice(_CLOSERS_SARAH)))
    n_close = rng.randint(3, 6)
    chosen = rng.sample(active, min(n_close, len(active)))
    for i, s in enumerate(chosen):
        lines.append(ChatLine(close_start + 30 + i * 15 + rng.randint(0, 12),
                              s.display_name, rng.choice(_CLOSERS_STUDENT)))
    lines.append(ChatLine(close_start + 200,
                          secondary_ta,
                          rng.choice([
                              "Recording on the portal in ~30 min 🎥",
                              "transcript drops with the recording. ttyl 👋",
                              "see you all next class 👋",
                          ])))

    # Sort by time (we may have inserted out of order)
    lines.sort(key=lambda l: l.offset_seconds)
    return lines
