"""Lecture summaries (AI Companion-style) per topic.

Each entry is a list of SummarySection records: section_type, title, body.
section_type values match what the front-end consumes: overview / key_topics /
action_items / next_steps / quotes / qna.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Section:
    section_type: str
    title: str
    body: str


def _ov(body: str) -> Section: return Section("overview", "Overview", body)
def _kt(body: str) -> Section: return Section("key_topics", "Key Concepts", body)
def _ai(body: str) -> Section: return Section("action_items", "Action Items", body)
def _ns(body: str) -> Section: return Section("next_steps", "Next Steps", body)
def _qn(body: str) -> Section: return Section("qna", "Q&A Highlights", body)


SUMMARIES: dict[str, list[Section]] = {
    "fswd_w1_c1": [
        _ov("Cohort kickoff for FSWD-47. Sarah walked through course logistics and dove into HTML semantics, accessibility, and document structure."),
        _kt("Semantic landmarks (<header>, <main>, <nav>, <footer>); the importance of <button> over click-handled <div>; pairing <label for> with <input id> for screen readers."),
        _ai("Build a semantic blog-post layout (header, main with article, aside, footer) and submit by Wednesday."),
        _qn("Multiple <main>s? Only one per page. Is placeholder a label substitute? No, never."),
        _ns("Wednesday: CSS box model and selector specificity. Skim the MDN box-model page beforehand."),
    ],
    "fswd_w1_c2": [
        _ov("Box model and selectors. Built mental models for specificity calculations and how the cascade actually resolves conflicts."),
        _kt("Specificity tuple (inline, IDs, classes, types); content/padding/border/margin geometry; box-sizing: border-box as the modern default."),
        _ai("Refactor the kickoff blog-post layout to use border-box on every element via a universal selector."),
        _qn("When does !important make sense? Almost never — only as a final override against third-party CSS you don't control."),
        _ns("Friday: flexbox. Open the starter repo and skim the layout we'll be building."),
    ],
    "fswd_w1_c3": [
        _ov("Flexbox class. Built a navbar and a card row live to internalise the main-axis/cross-axis mental model."),
        _kt("flex-direction, justify-content, align-items as the 80% trio; flex:1 shorthand; the min-width:0 fix for shrinkable text inside flex items."),
        _ai("Rebuild the Stripe pricing page using only flexbox. Submit before Monday."),
        _qn("Why are my flex children different heights? align-items defaults to stretch — explicit heights override it."),
        _ns("Monday: CSS Grid. We'll see when grid is the right tool over flexbox."),
    ],
    "fswd_w2_c1": [
        _ov("CSS Grid. Built a responsive product gallery with a single repeat(auto-fit, minmax) line, no media queries needed."),
        _kt("Grid is two-dimensional vs flexbox's one; auto-fit vs auto-fill; named grid-template-areas for design-heavy layouts."),
        _ai("Convert last week's flex layout to grid. Compare diff sizes and reflect on which read better."),
        _qn("When do I still use flexbox? One-dimensional things — toolbars, navbars, button rows."),
        _ns("Wednesday: animations and transitions. Pre-read the MDN transform-vs-position performance article."),
    ],
    "fswd_w2_c2": [
        _ov("CSS animations and transitions. Covered transition timing, keyframe animations, and the performance pitfalls of layout-property animations."),
        _kt("transform and opacity are GPU-friendly; animating top/left/width forces layout each frame; will-change as a hint, not a guarantee."),
        _ai("Rebuild the loading spinner exercise using transform: rotate keyframes — measure FPS in DevTools."),
        _ns("Friday: SCSS, Tailwind, and modern build tools — bring your editor."),
    ],
    "fswd_w2_c3": [
        _ov("Modern CSS workflows: SCSS partials and modules, Tailwind utility-first, and how Vite processes everything."),
        _kt("SCSS @use and @forward replacing @import; Tailwind's @apply for component classes; PostCSS plugins in the Vite pipeline."),
        _ai("Convert the navbar exercise to Tailwind and to SCSS modules. Note differences in maintainability."),
        _ns("Next week: JavaScript. Refresh the MDN intro doc — we move fast."),
    ],
    "fswd_w3_c1": [
        _ov("JavaScript week begins. Variables, types, and operators with an emphasis on what to do and what to avoid."),
        _kt("const default, let when reassigning, var rarely; === over ==; typeof null is 'object' (historic bug); explicit type conversions read better."),
        _ai("Solve the 10 type-coercion gotcha problems. Don't peek at the docs for at least 20 minutes."),
        _qn("Does const make objects immutable? No — only the binding is fixed; the object itself is still mutable. Use Object.freeze if you need true immutability."),
        _ns("Wednesday: functions, scope, and closures."),
    ],
    "fswd_w3_c2": [
        _ov("Functions, scope, and closures. The class that unlocks every other JS concept — including how React hooks work."),
        _kt("Closures capture variables from their enclosing scope; declaration vs expression hoisting; arrow functions inherit this from lexical scope."),
        _ai("Implement memoize() using a closure over a cache. Tests on portal."),
        _qn("Why does my for-loop callback log the wrong number? Classic var-in-closure bug — switch to let or use an IIFE."),
        _ns("Friday: arrays, objects, and idiomatic iteration. We'll cover map/filter/reduce in depth."),
    ],
    "fswd_w3_c3": [
        _ov("Arrays, objects, and iteration. Walked through map/filter/reduce, destructuring, and the spread/rest patterns that show up in every codebase."),
        _kt("map returns a new array; filter shrinks; reduce can do either when used with an accumulator object; destructuring + defaults for safe defaults."),
        _ai("Refactor the data-pipeline exercise — replace 5 explicit loops with declarative array methods."),
        _ns("Next week: DOM, events, and async."),
    ],
    "fswd_w4_c1": [
        _ov("DOM manipulation and events. Built a delegated click handler for a dynamic list and discussed event bubbling vs capturing."),
        _kt("event.target vs event.currentTarget; delegation pattern for dynamic content; replaceChildren as the fast clear-list method."),
        _ai("Rewrite the static todo-list with delegated event handling and replaceChildren on filter changes."),
        _ns("Wednesday: callbacks and Promises — the foundation for async/await."),
    ],
    "fswd_w4_c2": [
        _ov("Async JavaScript foundations. Covered why callbacks exist, where they break down, and the Promise model that replaces them."),
        _kt("Pending → fulfilled or rejected, and they latch; Promise.all parallelism vs Promise.allSettled tolerance; the silent-return-failure inside .then."),
        _ai("Rewrite the callback-style exercise as a Promise chain. Save your before/after for next class."),
        _qn("When use allSettled over all? When you want every result regardless of partial failures — analytics, dashboards."),
        _ns("Friday: async/await sugar — bring your refactored code from this exercise."),
    ],
    "fswd_w4_c3": [
        _ov("Async/await deep-dive. Refactored the GitHub explorer to use async/await with parallel fetching via Promise.all."),
        _kt("await pauses async functions until settle; try/catch instead of .catch; sequential awaits are slow — Promise.all unlocks parallelism."),
        _ai("Build a typeahead search with debounce + AbortController to cancel in-flight requests when the user types again."),
        _qn("Why does fetch not throw on 4xx? Spec — only network failures reject. You must check response.ok yourself."),
        _ns("Next week: React begins. Reset your environment and pull the starter."),
    ],
    "fswd_w5_c1": [
        _ov("Intro to React and JSX. Built a counter component live and looked at the compiled JSX output to demystify the runtime."),
        _kt("JSX → React.createElement; Fragments for adjacent elements; component naming — capital letters are mandatory; StrictMode double-invokes in dev."),
        _ai("Build a tip calculator with Bill, Tip%, and Total. Pure useState, no effects yet."),
        _ns("Wednesday: components, props, and lifting state up."),
    ],
    "fswd_w5_c2": [
        _ov("Components, props, and the lifting state up pattern. Refactored the tip calculator into composable pieces."),
        _kt("Props flow down, events flow up; lift to the lowest common ancestor; destructure props in the function signature for clarity."),
        _ai("Refactor your kickoff project into 3 components. Submit a diff alongside the original."),
        _ns("Friday: forms, controlled inputs, lists, and conditional rendering."),
    ],
    "fswd_w5_c3": [
        _ov("Forms, lists, and conditional rendering. Built a contact list with add/remove/filter using stable keys."),
        _kt("Controlled inputs mirror state; index-as-key is dangerous when lists reorder; ternary vs && for conditional rendering — readability rules."),
        _ai("Build a contact list with add/remove/filter and proper keys. Tests on portal."),
        _qn("One state per field or one form object? Small forms: separate. Larger or dynamic: object. React Hook Form makes this moot — coming next week."),
        _ns("Next week: useState/useEffect deep-dive, custom hooks, and useReducer."),
    ],
    "fswd_w6_c1": [
        _ov("Hooks deep-dive. useState quirks (stale closures), useEffect lifecycle (cleanup, double-invoke in dev), and the dependency-array discipline."),
        _kt("Functional updaters fix stale closures; cleanup functions prevent leaks; ESLint exhaustive-deps as a non-negotiable lint rule."),
        _ai("Build a debounced search input with useEffect. Cleanup must clear the timeout."),
        _qn("Why two effect runs in dev? StrictMode validates your cleanup is correct. Production runs once."),
        _ns("Wednesday: custom hooks and useReducer."),
    ],
    "dsa_w1_c1": [
        _ov("DSA-12 kickoff. Big-O foundations — what it means, why we drop constants, and the growth-rate ladder."),
        _kt("Time and space complexity; O(1), O(log n), O(n), O(n log n), O(n²), O(2ⁿ), O(n!); recursion is not inherently slow."),
        _ai("Classify the 12 portal snippets by Big-O. Submit before Thursday's class."),
        _ns("Thursday: arrays and the two-pointer pattern."),
    ],
    "dsa_w1_c2": [
        _ov("Two-pointer pattern. Walked through two-sum on a sorted array and previewed the sliding-window cousin."),
        _kt("Two pointers from ends, or both starting at 0 with different speeds; sort-first to enable the pattern; sliding window sums for max-length problems."),
        _ai("5 portal problems. Cap solving time at 30 minutes per problem, then peek hints if stuck."),
        _ns("Tuesday: strings and the patterns that show up around them."),
    ],
    "dsa_w2_c1": [
        _ov("String manipulation patterns. Anagrams via frequency counts, palindromes via two pointers."),
        _kt("Strings as char-frequency arrays; in-place reverse with two pointers; locale and Unicode pitfalls when comparing case."),
        _ai("Solve 4 anagram/palindrome variants on the portal."),
        _ns("Thursday: hash maps and frequency patterns at scale."),
    ],
    "dsa_w2_c2": [
        _ov("Hash maps and the sliding-window-with-hashmap pattern. Solved longest substring without repeating characters live."),
        _kt("Average O(1) lookup; collisions and worst-case O(n); jumping the left pointer past previous occurrences for substring problems."),
        _ai("6 hash-map problems on portal. Time yourselves — note where the pattern feels natural vs forced."),
        _ns("Next week: linked lists and stacks."),
    ],
    "dsa_w3_c1": [
        _ov("Linked lists. In-place reversal and Floyd's cycle detection — two patterns that show up everywhere."),
        _kt("In-place reversal with prev/curr/next; Floyd's tortoise-and-hare; off-by-one on dummy nodes is the most common bug."),
        _ai("Implement reverse, hasCycle, and merge-two-sorted-lists. Tests on portal."),
        _ns("Thursday: stacks and queues, including the monotonic patterns."),
    ],
    "dsa_w3_c2": [
        _ov("Stacks and queues with a focus on monotonic patterns. Solved next-greater-element live."),
        _kt("Monotonic stack invariants; the trick of pushing indices instead of values; queue for BFS, stack for DFS."),
        _ai("4 monotonic-stack problems. One bonus: largest rectangle in histogram (worth attempting)."),
        _ns("Next week: trees."),
    ],
    "dsa_w4_c1": [
        _ov("Binary trees and traversals. Wrote pre/in/post recursively and iteratively, plus level-order BFS."),
        _kt("In-order on a BST yields sorted output; iterative DFS uses an explicit stack; BFS uses a queue and processes by level."),
        _ai("Implement all three DFS orders both ways. Bonus: zig-zag level order."),
        _ns("Thursday: BSTs and heaps."),
    ],
    "dsa_w4_c2": [
        _ov("BSTs and heaps. Top-K largest with a min-heap of size K — the canonical interview pattern."),
        _kt("BST invariants; heap property (parent <=/>= children); priority queues for ordered access; n log k for top-k."),
        _ai("Solve top-k frequent words and merge-k-sorted-lists with a heap."),
        _ns("Next week: graphs."),
    ],
}


def summary_for(topic_key: str, topic_title: str) -> list[Section]:
    """Return summary sections for a topic; fall back to a generic 4-section
    summary built from the title."""
    sections = SUMMARIES.get(topic_key)
    if sections is not None:
        return sections
    return [
        _ov(f"Live session covering {topic_title}. Sarah walked the high-level mental model, did a live exercise, and ran through Q&A."),
        _kt(f"Core ideas underpinning {topic_title}, common pitfalls, and the patterns that show up in real codebases."),
        _ai("Submit the portal exercise before the next class. Office hours Friday for blockers."),
        _ns("Next class continues this thread — preview material is on the portal."),
    ]
