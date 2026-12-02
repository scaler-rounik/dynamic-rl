"""Realistic transcript content per topic.

Each entry is a list of (timestamp_seconds, speaker, line) tuples that
get rendered into a VTT-style transcript file body for past classes.
Lines are intentionally compact but topic-accurate so transcripts feel
like a real Lumen Academy lecture.
"""

from __future__ import annotations

TranscriptLine = tuple[int, str, str]


_FSWD_W1_C1: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Welcome to FSWD-47 everyone — really excited to kick this cohort off."),
    (8, "Sarah Mitchell", "Quick housekeeping: classes are Mon/Wed/Fri at 6 PM Pacific, recordings hit your portal within an hour."),
    (22, "Sarah Mitchell", "Today's plan: walk the syllabus, then dive into HTML semantics and accessibility."),
    (35, "Tyler Morgan", "I'll be in the chat all class — drop your questions there, no need to wait."),
    (45, "Sarah Mitchell", "First question for the room: when you write a button, do you reach for <button> or a styled <div>?"),
    (60, "Liam Anderson", "I've used <div> with onClick more than I'd like to admit."),
    (70, "Sarah Mitchell", "Great honesty — and that's exactly why we're starting here. <button> gives you keyboard, focus, and screen-reader behaviour for free."),
    (88, "Sarah Mitchell", "We're going to look at semantic landmarks: <header>, <main>, <nav>, <footer>. These are not cosmetic."),
    (110, "Ava Johnson", "Does it matter if I have multiple <main> elements?"),
    (120, "Sarah Mitchell", "Yes — only one <main> per page. Multiple <section>s are fine, but <main> is unique."),
    (140, "Sarah Mitchell", "Let's look at a real form. Notice how <label for=\"email\"> linked to <input id=\"email\"> makes the whole label clickable and screen-reader friendly."),
    (170, "Mason Davis", "What about placeholder text — is that enough?"),
    (182, "Sarah Mitchell", "No. Placeholder is not a label. It disappears the moment you type. Always pair an input with a real <label>."),
    (210, "Sarah Mitchell", "Action item: build a semantic blog-post layout with header, main with article, aside, and footer. Submit by Wednesday."),
    (240, "Sarah Mitchell", "Next class we tackle the box model and selectors. See you all Wednesday."),
]

_FSWD_W1_C3: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Welcome back. Today is the class everyone tells me changed how they think about CSS — flexbox."),
    (15, "Sarah Mitchell", "The mental model: pick a main axis, decide how items grow, decide how they align."),
    (35, "Sarah Mitchell", "If you remember three properties, you can build 80% of layouts: flex-direction, justify-content, align-items."),
    (55, "Hannah Foster", "I'll drop a flexbox cheatsheet in the chat for reference."),
    (70, "Sarah Mitchell", "Let's build a navbar live. Container is display:flex, justify-content:space-between, align-items:center."),
    (95, "Noah Williams", "What does space-between actually mean when there are only two items?"),
    (108, "Sarah Mitchell", "Great question — it pins the first item to the start, the last to the end, and any leftover items get equal gaps in between."),
    (135, "Sarah Mitchell", "Now the cards. Each card is flex:1 inside a flex container. flex:1 means: grow to fill, shrink if needed, basis 0."),
    (170, "Sophia Brown", "Why do my cards have different heights even with flex:1?"),
    (185, "Sarah Mitchell", "By default align-items is `stretch`. So they should be equal — check if you've set explicit heights anywhere. That overrides stretch."),
    (215, "Sarah Mitchell", "Common bug: forgetting `min-width: 0` on a flex item that contains long text. Without it, the item refuses to shrink."),
    (245, "Sarah Mitchell", "Assignment: rebuild the Stripe pricing page using only flexbox. No grid this week — I want you to feel its limits."),
    (270, "Sarah Mitchell", "Next class we hit grid, then everything you struggled with today gets easy."),
]

_FSWD_W2_C1: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Today: CSS Grid. If you finished the flexbox homework you're going to feel the upgrade immediately."),
    (20, "Sarah Mitchell", "Mental model: flexbox is one-dimensional, grid is two-dimensional. You're choosing the right tool, not picking a winner."),
    (40, "Sarah Mitchell", "The single most useful pattern I'll teach today: `grid-template-columns: repeat(auto-fit, minmax(280px, 1fr))`."),
    (65, "Mia Garcia", "Wait, what does auto-fit mean exactly?"),
    (75, "Sarah Mitchell", "It says: fit as many tracks as you can while each is at least 280px and at most 1fr of the remaining space. The grid wraps automatically."),
    (105, "Sarah Mitchell", "This single line replaces a media-query-and-flex-wrap dance you were probably doing before."),
    (130, "Tyler Morgan", "I've pinned a CodePen demo of this in the chat — try resizing the window."),
    (145, "Lucas Martinez", "When would I still reach for flexbox over grid?"),
    (155, "Sarah Mitchell", "Anything one-dimensional. A toolbar, a navbar, a row of icons. Grid shines for page-level layouts and product cards."),
    (180, "Sarah Mitchell", "Named lines and grid-template-areas — overkill for most apps, but worth knowing for design-heavy work."),
    (215, "Sarah Mitchell", "Action item: take last week's flexbox layout and rewrite it in grid. Compare the diffs."),
]

_FSWD_W3_C1: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Welcome to JavaScript week. Three classes to get you fluent in the language itself — then we layer React on top."),
    (20, "Sarah Mitchell", "Rule one of modern JS: use `const` by default, `let` only when you need to reassign, and `var` essentially never."),
    (45, "Sarah Mitchell", "Why? `const` and `let` are block-scoped. `var` is function-scoped, which is the source of an entire generation of bugs."),
    (70, "Charlotte Hall", "Does `const` make my object immutable?"),
    (80, "Sarah Mitchell", "No — and this trips everyone up. `const` means you can't rebind the variable. The contents of the object are still mutable."),
    (110, "Sarah Mitchell", "If you want true immutability, reach for Object.freeze, or build new objects via spread."),
    (135, "Henry Wright", "What's the deal with `==` vs `===`?"),
    (145, "Sarah Mitchell", "Always use `===`. The double equals does type coercion, and the rules are bonkers — null == undefined is true, [] == false is true. Just don't."),
    (175, "Sarah Mitchell", "Type coercion you DO want: explicit. `Number('5')` not `'5' * 1`. Code reads better."),
    (200, "Sarah Mitchell", "Quick poll incoming on `typeof null` — answer it before checking the docs."),
    (225, "Sarah Mitchell", "Action item: solve the 10 type-coercion gotcha problems on the portal. They look easy but they aren't."),
]

_FSWD_W3_C2: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Today: functions, scope, and closures. This is the class that unlocks every other JS concept."),
    (18, "Sarah Mitchell", "A closure is a function that remembers the variables in scope when it was created — even after the outer function has returned."),
    (45, "Sarah Mitchell", "Live coding: counter factory. function makeCounter() returns a function that increments a private `count`. Each call to makeCounter creates a new closure."),
    (90, "Logan Clark", "So every closure has its own private state?"),
    (100, "Sarah Mitchell", "Exactly. That's why closures are the foundation of modules, event handlers, and React's useState."),
    (130, "Sarah Mitchell", "Common interview gotcha — the `var` in a for-loop closure. We'll do it live so you never get bitten by it."),
    (175, "Brandon Walsh", "If you missed the bug, replay this section. It's worth a re-watch."),
    (195, "Sarah Mitchell", "Function declarations are hoisted with their body. Function expressions only hoist the variable. This matters for ordering."),
    (225, "Sarah Mitchell", "Arrow functions don't bind their own `this`. They inherit it from the enclosing scope. We'll come back to this when we hit React class components."),
    (260, "Sarah Mitchell", "Action item: implement a memoize() function using closures. Tests on the portal."),
]

_FSWD_W4_C2: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Welcome back. Today's the day we exorcise callback hell."),
    (18, "Sarah Mitchell", "JavaScript is single-threaded. To stay responsive while doing slow things — network, files — it leans on async."),
    (50, "Sarah Mitchell", "First we suffered through callbacks: `fs.readFile(path, (err, data) => ...)`. Nest a few of those and your code looks like a Christmas tree."),
    (80, "Sarah Mitchell", "Promises clean this up. A Promise is a placeholder for a future value, with a clear API: .then, .catch, .finally."),
    (115, "Isabella Jones", "What are the three states of a promise again?"),
    (125, "Sarah Mitchell", "Pending, fulfilled, rejected. Once it settles into fulfilled or rejected, it stays there forever."),
    (155, "Sarah Mitchell", "Promise.all runs things in parallel and waits for all to fulfill. Promise.allSettled waits for all but doesn't short-circuit on the first reject."),
    (190, "Aiden Baker", "When would I use allSettled over all?"),
    (200, "Sarah Mitchell", "Anytime you genuinely want every result, even partial failures — analytics, dashboards, batch operations."),
    (235, "Sarah Mitchell", "Common bug: forgetting to return a promise inside .then. The chain breaks silently. We'll do that bug live."),
    (270, "Sarah Mitchell", "Next class — async/await sugar on top of all this. Action item: rewrite the callback exercises with promises."),
]

_FSWD_W4_C3: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Async/await today. Spoiler: it's just syntactic sugar over promises, but really good sugar."),
    (20, "Sarah Mitchell", "`async` makes a function return a promise; `await` pauses the function until the awaited promise settles."),
    (50, "Sarah Mitchell", "Mental model: replace `.then(x => ...)` with `const x = await ...`. Code reads top to bottom again."),
    (80, "Madison Adams", "How do I handle errors with await?"),
    (90, "Sarah Mitchell", "try/catch around the await. Just like sync code. That's the magic."),
    (115, "Sarah Mitchell", "Live: fetch a list of users, then for each user fetch their posts. We'll do it sequentially first, then refactor to parallel with Promise.all."),
    (160, "Owen Rivera", "How much faster is the parallel version?"),
    (175, "Sarah Mitchell", "Up to N times faster, where N is the number of users. The latency is no longer additive."),
    (200, "Sarah Mitchell", "Common gotcha: awaiting inside .map() doesn't await the array. The map returns an array of promises. Use Promise.all."),
    (230, "Sarah Mitchell", "Default fetch behavior: 4xx and 5xx do NOT throw. You have to check response.ok yourself. Bites everyone once."),
    (260, "Sarah Mitchell", "Action item: rebuild the GitHub user explorer with async/await. Bonus: cache requests for 5 minutes."),
]

_FSWD_W5_C1: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "React week begins. Three classes to make you dangerous, then the hooks deep-dive next week."),
    (20, "Sarah Mitchell", "Why React? Three things: components, declarative rendering, and a healthy ecosystem."),
    (45, "Sarah Mitchell", "JSX is not HTML. It compiles to React.createElement calls. Today we're going to look at the compiled output to demystify it."),
    (75, "Grace Nelson", "Why does my JSX break when I have two top-level elements?"),
    (85, "Sarah Mitchell", "JSX expressions can only return one root. Wrap them in <> </> — that's the React.Fragment shorthand."),
    (110, "Sarah Mitchell", "Component names must start with a capital. Lowercase is reserved for native HTML tags. <button> is a tag, <Button> is your component."),
    (135, "Megan Russell", "Pro tip in the chat — VS Code's auto-import will save you a lot of typing."),
    (155, "Sarah Mitchell", "Live: build a counter with useState. We'll talk about why setting state is asynchronous and what the dev tools show."),
    (200, "Jackson Hill", "Why do I see two console logs when I click once?"),
    (210, "Sarah Mitchell", "StrictMode in dev intentionally double-invokes to surface side effects. In production it's a single render."),
    (240, "Sarah Mitchell", "Action item: build a tip calculator. Bill amount, tip percent, total. Pure props and useState."),
]

_FSWD_W5_C3: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Forms day. The class where 'why is my input read-only?' becomes 'oh, it's controlled'."),
    (20, "Sarah Mitchell", "Controlled input: value comes from state, onChange updates state. The DOM is just a mirror."),
    (50, "Sarah Mitchell", "Uncontrolled inputs use refs. Useful for file inputs and one-shot reads, but most form code is cleaner controlled."),
    (80, "Chloe Cooper", "Should I have one piece of state per field, or one form object?"),
    (90, "Sarah Mitchell", "For 1-3 fields, individual state. For 5+ or anything dynamic, an object. We'll see React Hook Form next week and that decision goes away."),
    (120, "Sarah Mitchell", "Lists: every list item needs a stable, unique key. Index as key is fine if your list never reorders or filters. Otherwise it'll bite you."),
    (155, "Daniel Murphy", "What's an example of an index-as-key bug?"),
    (165, "Sarah Mitchell", "Imagine a todo list, you delete the second item. React reuses the first DOM node for what was the third. State leaks across rows."),
    (200, "Sarah Mitchell", "Conditional rendering — short-circuit with && for simple cases, ternary for two branches, early return for big differences."),
    (235, "Sarah Mitchell", "Action item: build a contact list with add/remove/filter. Use proper keys. Tests on portal."),
]

_FSWD_W5_C2: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Components and props day. By the end you'll see why 'composition' is a word people keep saying."),
    (20, "Sarah Mitchell", "Props are the inputs to a component. They flow down. State that lives in a child stays in the child."),
    (50, "Sarah Mitchell", "When two siblings need the same data, you 'lift state up' — move it to their nearest common parent."),
    (80, "Layla Carter", "What if I lift it too high?"),
    (90, "Sarah Mitchell", "Then everything re-renders too often. We solve that with memoisation later. Don't pre-optimise."),
    (115, "Sarah Mitchell", "Live: split a hardcoded card into <Card>, <CardHeader>, <CardBody>. Notice how reuse becomes obvious."),
    (160, "Benjamin King", "Should I always destructure props in the parameter list?"),
    (170, "Sarah Mitchell", "I do. Reads better and TypeScript narrows nicer. But it's pure style — pick a convention and stick to it."),
    (205, "Sarah Mitchell", "Action item: refactor last week's tip calculator into three components — input, total display, summary."),
]

_FSWD_W6_C1: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Hooks deep-dive week. Today useState and useEffect. Take notes."),
    (20, "Sarah Mitchell", "Rules of hooks: only call them at the top level of a component or another hook. Never in a condition or loop."),
    (50, "Sarah Mitchell", "useState is conceptually simple — but the trap is closures. Setting state inside a closure may use a stale value."),
    (85, "Liam Anderson", "What's the fix for the stale closure bug?"),
    (95, "Sarah Mitchell", "Use the functional updater: setCount(c => c + 1). It receives the latest value at apply-time."),
    (125, "Sarah Mitchell", "useEffect runs after render, with cleanup running before the next run or on unmount. Always cleanup subscriptions."),
    (160, "Tyler Morgan", "I'll drop a 'common useEffect bugs' list in the chat — bookmark it."),
    (180, "Ava Johnson", "Why does my effect run twice in dev?"),
    (190, "Sarah Mitchell", "StrictMode again. It double-invokes effects to verify your cleanup is correct. Production runs them once."),
    (220, "Sarah Mitchell", "Dependency array — list every reactive value you read. ESLint's react-hooks/exhaustive-deps will flag misses."),
    (250, "Sarah Mitchell", "Action item: build a debounced search input using useEffect with proper cleanup."),
]

_DSA_W1_C1: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Welcome to DSA-12. Ten weeks, twenty live sessions, and a whole lot of whiteboard."),
    (20, "Sarah Mitchell", "Today is foundational: how do we even talk about how fast an algorithm is?"),
    (40, "Sarah Mitchell", "Big-O is an upper bound on growth as input size n approaches infinity. We drop constants and lower-order terms."),
    (75, "Ryan Powell", "Why drop constants?"),
    (85, "Sarah Mitchell", "Because hardware varies. We care about how an algorithm scales, not its absolute speed on your laptop."),
    (115, "Sarah Mitchell", "The growth-rate ladder, slowest to fastest: O(1), O(log n), O(n), O(n log n), O(n²), O(2ⁿ), O(n!)."),
    (150, "Sarah Mitchell", "If you can identify which step of the ladder a snippet is on, you've already passed half the interview."),
    (180, "Scarlett Long", "Is recursion always slow?"),
    (190, "Sarah Mitchell", "Not at all. Binary search is O(log n) and it's recursive. The structure of the recursion matters more than the recursion itself."),
    (220, "Sarah Mitchell", "Action item: classify the 12 snippets on the portal by their Big-O. We'll review answers Thursday."),
]

_DSA_W1_C2: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Two-pointer day. The first pattern that consistently turns O(n²) into O(n)."),
    (20, "Sarah Mitchell", "Setup: an array, two indices, often starting at the ends and moving inward — or both starting at zero with different speeds."),
    (50, "Sarah Mitchell", "Classic problem: two-sum on a sorted array. Set left=0, right=n-1. If sum is too small, left++. Too big, right--."),
    (85, "Hudson Flores", "What if the array isn't sorted?"),
    (95, "Sarah Mitchell", "Sort first if you can, that's O(n log n). Or pivot to a hash map for unsorted O(n)."),
    (125, "Sarah Mitchell", "Sliding window is the cousin pattern: a left and right pointer that both move forward. We'll preview that today."),
    (160, "Mila Washington", "When does sliding window NOT work?"),
    (170, "Sarah Mitchell", "When the contribution of an element to the window can't be cleanly removed when it leaves. Subtle, but you'll feel it on negative-number problems."),
    (205, "Sarah Mitchell", "Action item: 5 two-pointer problems on the portal. Don't peek at solutions for 30 minutes."),
]

_DSA_W2_C2: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Hash maps day. The data structure with the worst hidden constant and the best amortised promise."),
    (20, "Sarah Mitchell", "Average lookup is O(1). Worst case is O(n) if everything collides — but with a good hash, that's vanishingly rare."),
    (50, "Sarah Mitchell", "The pattern that comes up everywhere: count frequencies. Then check, find duplicates, group, dedupe."),
    (85, "Asher Butler", "Is it ever bad to use a hash map?"),
    (95, "Sarah Mitchell", "When iteration order matters — old JS objects didn't guarantee it. Use Map. When memory is tight — hash maps cost more than arrays."),
    (130, "Sarah Mitchell", "Live problem: longest substring without repeating characters. We'll combine sliding window with a hash map."),
    (170, "Riley Simmons", "Wait, why does the left pointer jump and not increment?"),
    (180, "Sarah Mitchell", "Because once we see a repeat, the left has to leap past the previous occurrence. Incrementing one at a time is correct but slower."),
    (215, "Sarah Mitchell", "Action item: 6 hash-map problems on the portal. Time yourselves."),
]

_DSA_W4_C1: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Trees week. We'll build the muscle for recursion that pays off in graphs and DP next."),
    (20, "Sarah Mitchell", "A tree is a connected acyclic graph. Roots have no parent, leaves have no children, the rest is recursion."),
    (50, "Sarah Mitchell", "Three traversals — pre-order, in-order, post-order. The order in which you process the current node relative to its children."),
    (85, "Eli Bryant", "Which traversal gives sorted order on a BST?"),
    (95, "Sarah Mitchell", "In-order. Left, current, right. That's the property that makes BSTs useful for ordered iteration."),
    (130, "Sarah Mitchell", "BFS uses a queue, DFS uses a stack — or recursion, which uses the call stack implicitly."),
    (165, "Christian Griffin", "When would I use BFS over DFS on a tree?"),
    (175, "Sarah Mitchell", "When you want shortest-path-by-levels, or to process a tree level by level. DFS is more common in code, BFS in interviews."),
    (210, "Sarah Mitchell", "Action item: implement all three DFS orders both recursively and iteratively. Tests on portal."),
]

# ---------------------------------------------------------------------------
# Generic transcript for topics we don't have a bespoke one for. The seed
# script substitutes the topic title and key terms in.
# ---------------------------------------------------------------------------
_GENERIC: list[TranscriptLine] = [
    (0, "Sarah Mitchell", "Welcome back, everyone. Today's session covers {TOPIC}."),
    (15, "Sarah Mitchell", "Quick agenda: I'll motivate the problem, walk a working example, then we'll do a live exercise."),
    (40, "Sarah Mitchell", "Recap from last class — keep last week's exercise notes open, we'll build directly on top."),
    (70, "Tyler Morgan", "I'll drop the slides and a starter repo in the chat as we go."),
    (90, "Sarah Mitchell", "Let's start with the high-level mental model. The why first; the syntax second."),
    (130, "Sarah Mitchell", "Live coding: open the starter, follow along. Pause the recording if you fall behind."),
    (180, "Sarah Mitchell", "Common pitfalls: I've seen at least three of you hit this in office hours, so let's name them now."),
    (220, "Sarah Mitchell", "Q&A — drop questions in chat, I'll work through them in order."),
    (260, "Sarah Mitchell", "Action items posted on the portal. Office hours Friday if you get stuck."),
]


_REGISTRY: dict[str, list[TranscriptLine]] = {
    "fswd_w1_c1": _FSWD_W1_C1,
    "fswd_w1_c3": _FSWD_W1_C3,
    "fswd_w2_c1": _FSWD_W2_C1,
    "fswd_w3_c1": _FSWD_W3_C1,
    "fswd_w3_c2": _FSWD_W3_C2,
    "fswd_w4_c2": _FSWD_W4_C2,
    "fswd_w4_c3": _FSWD_W4_C3,
    "fswd_w5_c1": _FSWD_W5_C1,
    "fswd_w5_c2": _FSWD_W5_C2,
    "fswd_w5_c3": _FSWD_W5_C3,
    "fswd_w6_c1": _FSWD_W6_C1,
    "dsa_w1_c1": _DSA_W1_C1,
    "dsa_w1_c2": _DSA_W1_C2,
    "dsa_w2_c2": _DSA_W2_C2,
    "dsa_w4_c1": _DSA_W4_C1,
}


def transcript_for(topic_key: str, topic_title: str) -> list[TranscriptLine]:
    """Return transcript lines for a topic. Falls back to a generic template
    with the topic title interpolated."""
    entry = _REGISTRY.get(topic_key)
    if entry is not None:
        return entry
    return [(t, who, line.replace("{TOPIC}", topic_title)) for (t, who, line) in _GENERIC]


def lines_to_vtt(lines: list[TranscriptLine]) -> str:
    """Render transcript lines as a WebVTT-style string body."""
    out = ["WEBVTT", ""]
    for i, (start, speaker, text) in enumerate(lines, 1):
        end = start + 12
        sh, sm, ss = start // 3600, (start % 3600) // 60, start % 60
        eh, em, es = end // 3600, (end % 3600) // 60, end % 60
        out.append(str(i))
        out.append(f"{sh:02d}:{sm:02d}:{ss:02d}.000 --> {eh:02d}:{em:02d}:{es:02d}.000")
        out.append(f"{speaker}: {text}")
        out.append("")
    return "\n".join(out)
