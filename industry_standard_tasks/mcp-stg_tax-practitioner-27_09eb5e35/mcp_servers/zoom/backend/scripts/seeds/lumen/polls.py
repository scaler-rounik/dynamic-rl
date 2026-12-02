"""Polls/quizzes per topic — used as MeetingPoll rows.

Each topic gets 2 polls. Schema mirrors the questions_json field on
meeting_polls: a JSON array of {name, type, answers, correct_answers}.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PollQuestion:
    title: str
    answers: list[str]
    correct_index: int  # 0-based, -1 means no correct answer (opinion poll)


@dataclass(frozen=True)
class Poll:
    title: str
    questions: list[PollQuestion]


def _q(title: str, answers: list[str], correct_index: int = 0) -> PollQuestion:
    return PollQuestion(title=title, answers=answers, correct_index=correct_index)


# Map topic_key -> list of polls (typically 2)
POLLS_BY_TOPIC: dict[str, list[Poll]] = {
    "fswd_w1_c1": [
        Poll("HTML Foundations Check", [
            _q("Which tag is most appropriate for the main heading of a page?",
               ["<h1>", "<header>", "<title>", "<h2>"], 0),
            _q("What does semantic HTML primarily improve?",
               ["Performance only", "Accessibility and SEO", "CSS specificity", "JavaScript bundle size"], 1),
        ]),
        Poll("Quick Pulse — Course Kickoff", [
            _q("How comfortable are you with HTML so far?",
               ["Very comfortable", "Somewhat comfortable", "Need more practice", "First time seeing it"], -1),
        ]),
    ],
    "fswd_w1_c2": [
        Poll("CSS Specificity Quiz", [
            _q("Which selector has the highest specificity?",
               ["#main .nav a", ".nav a", "a", "div a"], 0),
            _q("In the box model, padding is measured from?",
               ["Outside the border", "Inside the border, around content", "Inside the margin", "Inside the content box"], 1),
        ]),
        Poll("CSS Confidence Pulse", [
            _q("How confident are you writing CSS selectors?",
               ["Very confident", "Confident", "Need practice", "Confused"], -1),
        ]),
    ],
    "fswd_w1_c3": [
        Poll("Flexbox Basics", [
            _q("Which property aligns items along the main axis?",
               ["align-items", "justify-content", "flex-direction", "align-self"], 1),
            _q("What does `flex: 1` shorthand expand to?",
               ["flex-grow:1; flex-shrink:1; flex-basis:0%", "flex-grow:1; flex-shrink:0; flex-basis:auto",
                "flex-grow:0; flex-shrink:1; flex-basis:1px", "Nothing — invalid"], 0),
        ]),
    ],
    "fswd_w2_c1": [
        Poll("CSS Grid Quiz", [
            _q("Which property defines column tracks in a grid?",
               ["grid-rows", "grid-template-columns", "grid-area", "grid-flow"], 1),
            _q("What does `repeat(auto-fit, minmax(200px, 1fr))` create?",
               ["A fixed 4-column grid", "Responsive columns that wrap as space allows",
                "A row template", "A flex container"], 1),
        ]),
    ],
    "fswd_w2_c2": [
        Poll("Animations Pulse", [
            _q("Which property is most performant to animate?",
               ["width", "top", "transform", "margin"], 2),
            _q("What does `will-change: transform` hint to the browser?",
               ["Disable repaints", "Promote to its own layer for upcoming transforms",
                "Run animation on the GPU only", "Nothing useful"], 1),
        ]),
    ],
    "fswd_w2_c3": [
        Poll("Tooling Check", [
            _q("Which command runs Vite's dev server?",
               ["vite serve", "vite dev", "npm run dev (with vite preset)", "vite run"], 2),
            _q("Tailwind utility classes are best when…",
               ["You want global styling", "You want co-located, composition-first styles",
                "You're avoiding all CSS", "You need IE11 support"], 1),
        ]),
    ],
    "fswd_w3_c1": [
        Poll("JS Types Quiz", [
            _q("What is `typeof null` in JavaScript?",
               ["'null'", "'object'", "'undefined'", "'none'"], 1),
            _q("Which is true about `let` vs `const`?",
               ["`let` is block-scoped, `const` is function-scoped",
                "Both are block-scoped; `const` cannot be reassigned",
                "`const` makes objects immutable", "They behave identically"], 1),
        ]),
    ],
    "fswd_w3_c2": [
        Poll("Closures Quiz", [
            _q("A closure is best described as…",
               ["A function that returns another function",
                "A function that captures variables from its surrounding scope",
                "A way to make functions private", "Same as a class"], 1),
            _q("What does `function declaration` differ from `function expression` in?",
               ["Hoisting behavior", "Performance", "They're identical", "Scope rules"], 0),
        ]),
    ],
    "fswd_w3_c3": [
        Poll("Iteration Quiz", [
            _q("Which method does NOT mutate the original array?",
               ["push", "splice", "map", "sort"], 2),
            _q("What does `[1,2,3].reduce((a,b)=>a+b, 0)` return?",
               ["6", "[1,2,3]", "0", "TypeError"], 0),
        ]),
    ],
    "fswd_w4_c1": [
        Poll("DOM & Events Quiz", [
            _q("Event delegation works because of…",
               ["Bubbling up through ancestors", "Capturing only", "Synchronous events", "Frame-perfect timing"], 0),
            _q("Which method removes ALL children of a node fastest?",
               ["node.removeChild() in a loop", "node.innerHTML = ''", "node.replaceChildren()", "node.empty()"], 2),
        ]),
    ],
    "fswd_w4_c2": [
        Poll("Promises Quiz", [
            _q("A Promise can be in how many states?",
               ["1", "2", "3", "4"], 2),
            _q("What's the result of awaiting a non-Promise value?",
               ["Throws an error", "Returns undefined", "Resolves with that value",
                "Wraps it in Promise.reject"], 2),
        ]),
    ],
    "fswd_w4_c3": [
        Poll("Async/Await Quiz", [
            _q("Inside an async function, errors from awaited Promises are caught by…",
               [".catch only", "try/catch", "process.on('uncaughtException')", "They aren't catchable"], 1),
            _q("Default `fetch` behavior on a 404 is…",
               ["Throws", "Resolves; check response.ok", "Rejects with TypeError", "Returns null"], 1),
        ]),
    ],
    "fswd_w5_c1": [
        Poll("React Intro Quiz", [
            _q("JSX is converted to…",
               ["HTML strings", "React.createElement calls", "Template literals", "Direct DOM nodes"], 1),
            _q("Which is NOT a valid JSX rule?",
               ["Components must start with a capital letter",
                "Adjacent JSX must be wrapped in a single parent",
                "You may use `class` for CSS classes",
                "Expressions go inside curly braces"], 2),
        ]),
    ],
    "fswd_w5_c2": [
        Poll("Components & State", [
            _q("Setting state in React triggers…",
               ["A direct DOM mutation", "A re-render of the component",
                "A page refresh", "An immediate effect cleanup"], 1),
            _q("Lifting state up means…",
               ["Calling setState in a parent",
                "Moving shared state to the closest common ancestor",
                "Using Redux", "Caching state in localStorage"], 1),
        ]),
    ],
    "fswd_w5_c3": [
        Poll("Forms & Lists", [
            _q("Why does React need a `key` prop on list items?",
               ["For accessibility", "To efficiently identify items between renders",
                "It's purely cosmetic", "To prevent XSS"], 1),
            _q("A controlled input means…",
               ["The form has been validated", "Its value is driven by React state",
                "You used useRef on it", "The input is `readOnly`"], 1),
        ]),
    ],
    "fswd_w6_c1": [
        Poll("Hooks Quiz", [
            _q("What does useState return?",
               ["A value only", "A setter only", "An array of [value, setter]", "An object {value, set}"], 2),
            _q("An empty dependency array `[]` on useEffect means…",
               ["Runs every render", "Runs once after mount", "Never runs",
                "Runs only on unmount"], 1),
        ]),
    ],
    "dsa_w1_c1": [
        Poll("Big-O Quiz", [
            _q("What is the time complexity of binary search on a sorted array?",
               ["O(1)", "O(log n)", "O(n)", "O(n log n)"], 1),
            _q("Which is the worst-case complexity?",
               ["O(log n)", "O(n)", "O(n²)", "O(2ⁿ)"], 3),
        ]),
    ],
    "dsa_w1_c2": [
        Poll("Two-Pointer Quiz", [
            _q("Two-pointer technique typically requires the input to be…",
               ["Hashed", "Sorted (often)", "Unique", "A linked list"], 1),
            _q("Two-Sum on a sorted array runs in…",
               ["O(n²)", "O(n log n)", "O(n)", "O(log n)"], 2),
        ]),
    ],
    "dsa_w2_c1": [
        Poll("Strings Quiz", [
            _q("Detecting an anagram of two strings of length n is fastest in…",
               ["O(n log n) by sorting", "O(n) by hashing character counts",
                "O(n²) brute force", "It's always O(1)"], 1),
            _q("Which check identifies a palindrome in-place?",
               ["Reverse the string and compare", "Two pointers from ends to middle",
                "Hash both halves", "Sort and compare"], 1),
        ]),
    ],
    "dsa_w2_c2": [
        Poll("Hash Maps Quiz", [
            _q("Average lookup time of a well-designed hash map is…",
               ["O(log n)", "O(n)", "O(1)", "O(n log n)"], 2),
            _q("A hash collision is when…",
               ["Two keys hash to the same bucket", "Two values are equal",
                "The map is empty", "We rehash too often"], 0),
        ]),
    ],
    "dsa_w3_c1": [
        Poll("Linked Lists Quiz", [
            _q("Floyd's cycle detection uses…",
               ["Two pointers at different speeds", "A hash set of nodes",
                "Recursion", "A stack"], 0),
            _q("In-place reversal of a linked list is…",
               ["O(1) extra space, O(n) time", "O(n) extra space, O(n) time",
                "O(log n) extra space", "Impossible"], 0),
        ]),
    ],
    "dsa_w3_c2": [
        Poll("Stacks Quiz", [
            _q("A monotonic stack is useful for which problem?",
               ["Reverse a string", "Next greater element", "Sort an array",
                "Binary search"], 1),
            _q("BFS uses which data structure?",
               ["Stack", "Queue", "Heap", "Hash map"], 1),
        ]),
    ],
    "dsa_w4_c1": [
        Poll("Trees Quiz", [
            _q("In a binary tree, in-order traversal of a BST yields…",
               ["A reversed sorted list", "A sorted (ascending) list",
                "Random order", "Level order"], 1),
            _q("BFS on a tree typically uses…",
               ["A stack", "A queue", "A priority queue", "Recursion only"], 1),
        ]),
    ],
    "dsa_w4_c2": [
        Poll("Heaps Quiz", [
            _q("A max-heap guarantees that…",
               ["Children are smaller than the parent",
                "The tree is fully balanced AVL",
                "Search is O(log n)", "It's the same as a BST"], 0),
            _q("Top-K largest elements problem runs in…",
               ["O(n log k) with a min-heap of size k",
                "O(n²)", "O(k log n)", "O(n log n) only"], 0),
        ]),
    ],
    # ---------------------------------------------------------------------
    # FSWD week 6 — Hooks deep-dive (c1 already defined above; add c2/c3)
    # ---------------------------------------------------------------------
    "fswd_w6_c2": [
        Poll("Custom Hooks & useReducer", [
            _q("A custom hook name must…",
               ["Start with `use`", "End with `Hook`",
                "Be inside a class", "Be async"], 0),
            _q("useReducer shines when…",
               ["State is one number", "State has many actions/transitions",
                "You need refs", "You're avoiding hooks"], 1),
        ]),
        Poll("Pulse — Hooks Confidence", [
            _q("Custom hooks feel natural to you?",
               ["Very", "Somewhat", "Not yet", "Confused"], -1),
        ]),
    ],
    "fswd_w6_c3": [
        Poll("Context API Quiz", [
            _q("React Context is best for…",
               ["High-frequency state updates",
                "Auth, theme, locale — low-frequency global state",
                "Replacing all props", "Animations"], 1),
            _q("Re-renders triggered by Context…",
               ["Hit only direct consumers efficiently",
                "Cascade through every consumer that reads the value",
                "Are batched away by React",
                "Don't happen"], 1),
        ]),
    ],
    "fswd_w7_c1": [
        Poll("React Router Quiz", [
            _q("Nested routes in React Router require…",
               ["A single flat <Route> tree",
                "An <Outlet /> in the parent route element",
                "<Switch>", "Manual location parsing"], 1),
            _q("Useful for type-safe route params:",
               ["Custom hooks like useTypedParams",
                "useParams() always returns typed strings",
                "URLSearchParams alone",
                "Window.location"], 0),
        ]),
    ],
    "fswd_w7_c2": [
        Poll("SWR / TanStack Query", [
            _q("Stale-while-revalidate means…",
               ["Show cached data, refetch in background",
                "Block UI until network finishes",
                "Never cache",
                "Refresh only on focus"], 0),
            _q("Optimistic updates require…",
               ["Server-only state", "Local rollback on failure",
                "JWT auth", "WebSockets"], 1),
        ]),
    ],
    "fswd_w7_c3": [
        Poll("Forms with Zod & RHF", [
            _q("React Hook Form is performant because…",
               ["It uses uncontrolled inputs by default",
                "It re-renders the whole tree on each keystroke",
                "It's slower but typed",
                "It uses Redux internally"], 0),
            _q("Zod's role:",
               ["Routing", "Schema validation with TS inference",
                "State management", "Animations"], 1),
        ]),
    ],
    "fswd_w8_c1": [
        Poll("Node.js Fundamentals", [
            _q("CommonJS export uses…",
               ["export default", "module.exports",
                "global.exports", "package.json"], 1),
            _q("ESM import in Node requires…",
               ["No setup", "package.json `\"type\": \"module\"` or .mjs",
                "Babel only", "TypeScript only"], 1),
        ]),
    ],
    "fswd_w8_c2": [
        Poll("Express Quiz", [
            _q("Express middleware ordering is determined by…",
               ["Filename", "Registration order",
                "Alphabetical", "Random"], 1),
            _q("`req.body` requires…",
               ["Always available", "express.json() / urlencoded middleware",
                "Cookies", "TypeScript"], 1),
        ]),
    ],
    "fswd_w8_c3": [
        Poll("Middleware & Errors", [
            _q("An Express error handler signature has…",
               ["3 args", "4 args (err, req, res, next)",
                "2 args", "It's the same as regular middleware"], 1),
            _q("`next(err)` is used to…",
               ["Skip middlewares only",
                "Forward to the error-handling middleware",
                "Send 500 directly", "Log to console"], 1),
        ]),
    ],
    "fswd_w9_c1": [
        Poll("SQL Fundamentals", [
            _q("A primary key…",
               ["Allows nulls", "Must be unique and not null",
                "Can repeat", "Same as foreign key"], 1),
            _q("Normalization aims to…",
               ["Speed up writes always",
                "Reduce redundancy and update anomalies",
                "Eliminate joins",
                "Avoid indexes"], 1),
        ]),
    ],
    "fswd_w9_c2": [
        Poll("Joins & Indexes", [
            _q("INNER JOIN returns…",
               ["All rows from left",
                "Rows where there's a match in BOTH",
                "Rows from right only",
                "Distinct rows"], 1),
            _q("Indexes generally speed up…",
               ["Writes", "Reads (lookups, ranges)",
                "Schema migrations", "Backups"], 1),
        ]),
    ],
    "fswd_w9_c3": [
        Poll("ORMs Quiz", [
            _q("ORMs trade off…",
               ["Performance for ergonomics",
                "Always faster than raw SQL",
                "Slower writes for slower reads",
                "There's no trade-off"], 0),
            _q("Migrations should be…",
               ["Edited freely after merge",
                "Append-only and reviewed",
                "Manual SQL only",
                "Generated each deploy"], 1),
        ]),
    ],
    "fswd_w10_c1": [
        Poll("Sessions vs JWTs", [
            _q("Server-side sessions store state…",
               ["In a JWT", "On the server (DB / cache)",
                "In localStorage", "In the URL"], 1),
            _q("JWTs are best when…",
               ["You need easy revocation",
                "You want stateless services that scale horizontally",
                "You need server-side rendering only",
                "You can't use HTTPS"], 1),
        ]),
    ],
    "fswd_w10_c2": [
        Poll("OAuth Quiz", [
            _q("Authorization Code with PKCE is recommended for…",
               ["Server-to-server only",
                "Single-page and mobile apps",
                "JWT-only flows",
                "Browser cookies"], 1),
            _q("Refresh tokens are typically…",
               ["Short-lived, rotated each use",
                "Forever-lived public tokens",
                "Always JWT-encoded",
                "Equivalent to access tokens"], 0),
        ]),
    ],
    "fswd_w10_c3": [
        Poll("OWASP Top 10 Quiz", [
            _q("CSRF is mitigated primarily by…",
               ["Input sanitization",
                "Same-site cookies + CSRF tokens",
                "HTTPS only",
                "Bcrypt"], 1),
            _q("Prepared statements prevent…",
               ["XSS", "SQL injection",
                "CSRF", "Clickjacking"], 1),
        ]),
    ],
    "fswd_w11_c1": [
        Poll("Docker Quiz", [
            _q("A multi-stage Dockerfile mainly…",
               ["Speeds up builds",
                "Keeps build deps out of the final image",
                "Disables caching",
                "Replaces docker-compose"], 1),
            _q("Docker layer caching is invalidated when…",
               ["Any source file changes",
                "An earlier layer's input changes",
                "You restart Docker",
                "Never"], 1),
        ]),
    ],
    "fswd_w11_c2": [
        Poll("CI/CD with GitHub Actions", [
            _q("A workflow trigger `on: push` fires…",
               ["On any branch by default unless filtered",
                "Only on main",
                "Only on tags",
                "Manually only"], 0),
            _q("Secrets in Actions are…",
               ["Plaintext in YAML",
                "Encrypted; available via `secrets.NAME`",
                "Stored in package.json",
                "Public to forks by default"], 1),
        ]),
    ],
    "fswd_w11_c3": [
        Poll("Deploys Pulse", [
            _q("Where do you plan to deploy your capstone?",
               ["AWS", "Vercel", "Render", "Fly.io / Railway"], -1),
            _q("Which observability layer matters most early?",
               ["Distributed traces", "Logs",
                "Custom dashboards", "RUM"], 1),
        ]),
    ],
    "fswd_w12_c1": [
        Poll("System Design Quiz", [
            _q("A read-heavy system benefits most from…",
               ["Sharding writes",
                "Read replicas + caching",
                "Smaller indexes",
                "Higher write QPS"], 1),
            _q("A queue between two services helps with…",
               ["Latency only",
                "Decoupling and back-pressure",
                "Always increasing throughput",
                "Schema migrations"], 1),
        ]),
    ],
    "fswd_w12_c2": [
        Poll("Capstone Day 1 Vote", [
            _q("Best demo so far today?",
               ["Project A", "Project B", "Project C", "Too close to call"], -1),
        ]),
    ],
    "fswd_w12_c3": [
        Poll("Capstone Day 2 Vote", [
            _q("People's choice — Day 2?",
               ["Project D", "Project E", "Project F", "Project G"], -1),
        ]),
    ],

    # ---------------------------------------------------------------------
    # DSA missing weeks (5-10)
    # ---------------------------------------------------------------------
    "dsa_w5_c1": [
        Poll("Graphs — BFS", [
            _q("BFS on an unweighted graph finds…",
               ["Maximum path", "Shortest path",
                "Cycles only", "MST"], 1),
            _q("Adjacency list space complexity:",
               ["O(V²)", "O(V + E)",
                "O(E²)", "O(V·E)"], 1),
        ]),
    ],
    "dsa_w5_c2": [
        Poll("Graphs — DFS", [
            _q("DFS uses…",
               ["A queue", "A stack (or recursion)",
                "A heap", "A union-find"], 1),
            _q("Counting connected components in an undirected graph is…",
               ["O(V²)", "O(V + E) with DFS/BFS",
                "O(E log V)", "O(E²)"], 1),
        ]),
    ],
    "dsa_w6_c1": [
        Poll("Recursion & Backtracking", [
            _q("Backtracking template usually requires…",
               ["A do-undo step around the recursive call",
                "A while-true loop",
                "Memoization always",
                "An explicit stack"], 0),
            _q("N-Queens worst-case is roughly…",
               ["O(N²)", "O(N!)",
                "O(2ⁿ)", "O(N log N)"], 1),
        ]),
    ],
    "dsa_w6_c2": [
        Poll("Divide & Conquer", [
            _q("Merge sort time complexity:",
               ["O(n)", "O(n log n)",
                "O(n²)", "O(log n)"], 1),
            _q("Quick sort worst case occurs when…",
               ["Random pivots used",
                "Pivot is always the smallest/largest",
                "Array is small",
                "Comparator is broken"], 1),
        ]),
    ],
    "dsa_w7_c1": [
        Poll("DP — Memoization", [
            _q("Top-down DP fits when…",
               ["Subproblems overlap and are easy to identify by recursion",
                "There are no overlapping subproblems",
                "Recursion is forbidden",
                "You need O(1) space"], 0),
            _q("Memoization typically uses…",
               ["A heap", "A hash map or array keyed by state",
                "A queue", "A trie"], 1),
        ]),
    ],
    "dsa_w7_c2": [
        Poll("DP — Tabulation", [
            _q("Knapsack 0/1 has time complexity…",
               ["O(n)", "O(n·W)",
                "O(2ⁿ)", "O(n log W)"], 1),
            _q("Space-optimization for 1D-style DP usually means…",
               ["Storing only the last row(s)",
                "Storing the whole table",
                "Switching to recursion",
                "Switching language"], 0),
        ]),
    ],
    "dsa_w8_c1": [
        Poll("Greedy Quiz", [
            _q("Greedy is correct when…",
               ["A local choice always leads to a global optimum (provable)",
                "It runs faster than DP",
                "There are no constraints",
                "Inputs are random"], 0),
            _q("Activity selection is solved greedily by…",
               ["Picking the longest activity each time",
                "Picking the activity that ends earliest",
                "Picking the activity that starts earliest",
                "Random selection"], 1),
        ]),
    ],
    "dsa_w8_c2": [
        Poll("Tries Quiz", [
            _q("A trie's main advantage over a hash map for prefix queries:",
               ["O(1) lookup", "O(L) prefix queries where L = length",
                "Uses less memory always", "Sorted iteration"], 1),
            _q("Suffix tree problems often appear in…",
               ["Network routing",
                "Bioinformatics / string-matching",
                "Image compression",
                "Caching"], 1),
        ]),
    ],
    "dsa_w9_c1": [
        Poll("Mock Interview Pulse", [
            _q("Most useful pattern in your last mock?",
               ["Two pointers", "Hash maps",
                "BFS / DFS", "Dynamic programming"], -1),
        ]),
    ],
    "dsa_w9_c2": [
        Poll("Mock Interview — Hard Problems", [
            _q("When stuck on a hard problem, your first move should be…",
               ["Code immediately",
                "Walk through a small example",
                "Ask for the answer",
                "Pick a random pattern"], 1),
        ]),
    ],
    "dsa_w10_c1": [
        Poll("Career Prep Pulse", [
            _q("Your biggest blocker right now is…",
               ["Resume", "Behaviorals",
                "System design", "Coding rounds"], -1),
        ]),
    ],
    "dsa_w10_c2": [
        Poll("Capstone Mock", [
            _q("How prepared do you feel for live interviews?",
               ["Very", "Somewhat", "Need more reps", "Not yet"], -1),
        ]),
    ],
    # FSWD-46 capstone day topics — quick polls
    "capstone_demo": [
        Poll("Best Demo of the Day", [
            _q("Vote for the best demo:",
               ["Project A", "Project B", "Project C", "Project D"], -1),
        ]),
    ],
    "guest_sysdesign": [
        Poll("System Design Lecture Pulse", [
            _q("Which scaling pattern was most new to you?",
               ["Sharding", "Read replicas", "CDN edge caching", "Async queues"], -1),
        ]),
    ],
    "guest_db": [
        Poll("Postgres Lecture Pulse", [
            _q("Which Postgres topic do you want next?",
               ["Replication & failover", "Performance tuning",
                "Indexes deep-dive", "JSONB patterns"], -1),
        ]),
    ],
    "guest_devops": [
        Poll("DevOps Lecture Pulse", [
            _q("Which Kubernetes concept clicked?",
               ["Pods & Deployments", "Services & Ingress",
                "ConfigMaps & Secrets", "Helm charts"], -1),
        ]),
    ],
}


def polls_for(topic_key: str) -> list[Poll]:
    """Return polls for a topic, or an empty list if none defined."""
    return POLLS_BY_TOPIC.get(topic_key, [])
