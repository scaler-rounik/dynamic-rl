"""Curriculum metadata for Lumen Academy cohorts.

Each Topic records the canonical title and description used to populate
class meetings. Detailed per-topic content (polls, transcripts, summaries)
is keyed by `topic.key` in polls.py / transcripts.py / summaries.py.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Topic:
    key: str
    title: str
    description: str


# ---------------------------------------------------------------------------
# Full Stack Web Development — 12 weeks, 3 classes/week.
# ---------------------------------------------------------------------------
FSWD_TOPICS: list[Topic] = [
    Topic("fswd_w1_c1", "Course Kickoff & HTML Foundations",
          "Welcome to FSWD-47. Course overview, expectations, and HTML semantics, document structure, and accessibility basics."),
    Topic("fswd_w1_c2", "CSS Box Model & Selectors",
          "Box model, specificity, the cascade, and writing maintainable CSS selectors."),
    Topic("fswd_w1_c3", "CSS Layout — Flexbox",
          "Flexbox container and item properties, alignment, and building responsive navbars and cards."),
    Topic("fswd_w2_c1", "CSS Grid & Responsive Design",
          "Grid templates, auto-fit/auto-fill, and combining Grid with media queries for fully responsive layouts."),
    Topic("fswd_w2_c2", "CSS Animations & Transitions",
          "Transitions, keyframe animations, transforms, and performance pitfalls of animating layout properties."),
    Topic("fswd_w2_c3", "SCSS, Tailwind, & Build Tools",
          "Modern CSS workflows: SCSS partials, Tailwind utility-first, and how Vite processes your styles."),
    Topic("fswd_w3_c1", "JavaScript Variables, Types, and Operators",
          "let vs const, primitive types, type coercion gotchas, and writing predictable expressions."),
    Topic("fswd_w3_c2", "Functions, Closures, and Scope",
          "Function declarations vs expressions, lexical scope, closures, and the call stack."),
    Topic("fswd_w3_c3", "Arrays, Objects, and Iteration",
          "Array methods (map/filter/reduce), object destructuring, spread/rest, and idiomatic iteration."),
    Topic("fswd_w4_c1", "DOM Manipulation & Events",
          "querySelector, event delegation, the event loop, and avoiding common DOM performance issues."),
    Topic("fswd_w4_c2", "Asynchronous JavaScript — Callbacks & Promises",
          "Why async exists, the callback hell problem, and the Promise model from the ground up."),
    Topic("fswd_w4_c3", "Async/Await & Fetch API",
          "async/await syntactic sugar, error handling with try/catch, and using fetch() for real API calls."),
    Topic("fswd_w5_c1", "Intro to React & JSX",
          "Why React exists, JSX under the hood, and rendering your first components."),
    Topic("fswd_w5_c2", "Components, Props, and State",
          "Composing components with props, lifting state up, and the unidirectional data flow."),
    Topic("fswd_w5_c3", "Forms, Lists, and Conditional Rendering",
          "Controlled inputs, list keys, and patterns for conditional UI."),
    Topic("fswd_w6_c1", "useState and useEffect Deep Dive",
          "Rules of hooks, dependency arrays, cleanup functions, and the most common useEffect bugs."),
    Topic("fswd_w6_c2", "Custom Hooks & useReducer",
          "Extracting reusable logic with custom hooks, and when useReducer is the right call."),
    Topic("fswd_w6_c3", "Context API & State Patterns",
          "useContext for prop drilling, when Context is and isn't a good fit, and intro to Zustand."),
    Topic("fswd_w7_c1", "React Router & Navigation",
          "Routes, nested routes, params, loaders, and avoiding common navigation pitfalls."),
    Topic("fswd_w7_c2", "Data Fetching with SWR / TanStack Query",
          "Why request caches matter, optimistic updates, and stale-while-revalidate patterns."),
    Topic("fswd_w7_c3", "Forms with React Hook Form & Zod",
          "Performant forms, schema validation with Zod, and end-to-end type safety."),
    Topic("fswd_w8_c1", "Node.js Fundamentals & npm",
          "Node runtime, modules (CommonJS vs ESM), and managing dependencies with npm/pnpm."),
    Topic("fswd_w8_c2", "Building REST APIs with Express",
          "Routing, controllers, request lifecycle, and structuring an Express application."),
    Topic("fswd_w8_c3", "Middleware, Validation, and Error Handling",
          "Express middleware order, request validation with Zod, and centralised error handlers."),
    Topic("fswd_w9_c1", "SQL Fundamentals & Schema Design",
          "Relational basics, normalisation, primary/foreign keys, and writing your first queries."),
    Topic("fswd_w9_c2", "Joins, Indexes, and Query Performance",
          "INNER/LEFT joins, when indexes help vs hurt, and reading EXPLAIN plans."),
    Topic("fswd_w9_c3", "ORMs — Prisma & SQLAlchemy",
          "Mapping tables to objects, migrations, and the trade-offs of an ORM vs raw SQL."),
    Topic("fswd_w10_c1", "Sessions, Cookies, and JWTs",
          "How auth actually works, when to use sessions vs JWTs, and avoiding the most common security mistakes."),
    Topic("fswd_w10_c2", "OAuth, OpenID, and Social Login",
          "OAuth 2.0 flows, OpenID Connect, and integrating Sign in with Google/GitHub."),
    Topic("fswd_w10_c3", "OWASP Top 10 & Web Security",
          "XSS, CSRF, SQL injection, and the defensive patterns that prevent each."),
    Topic("fswd_w11_c1", "Docker & Containerization",
          "Containers vs VMs, writing Dockerfiles, and multi-stage builds for production images."),
    Topic("fswd_w11_c2", "CI/CD with GitHub Actions",
          "Workflows, jobs, secrets, and shipping a green-checkmark deploy pipeline."),
    Topic("fswd_w11_c3", "Deploying to AWS, Vercel, and Render",
          "Choosing a deploy target, environment configuration, and observability basics."),
    Topic("fswd_w12_c1", "System Design Fundamentals",
          "Designing for scale: load balancers, caching layers, queues, and read/write trade-offs."),
    Topic("fswd_w12_c2", "Capstone Presentations — Day 1",
          "Live demos and code walkthroughs from the first half of the cohort."),
    Topic("fswd_w12_c3", "Capstone Presentations — Day 2",
          "Live demos and code walkthroughs from the second half of the cohort."),
]

# ---------------------------------------------------------------------------
# Data Structures & Algorithms — 10 weeks, 2 classes/week.
# ---------------------------------------------------------------------------
DSA_TOPICS: list[Topic] = [
    Topic("dsa_w1_c1", "Big-O Notation & Algorithm Analysis",
          "Time and space complexity, common growth rates, and analysing simple algorithms."),
    Topic("dsa_w1_c2", "Arrays & Two-Pointer Patterns",
          "Two-pointer template, sliding window intro, and walking through classic problems live."),
    Topic("dsa_w2_c1", "String Manipulation Patterns",
          "Anagrams, palindromes, and applying hash maps to string frequency problems."),
    Topic("dsa_w2_c2", "Hash Maps & Sets — Frequency Patterns",
          "When a hash map turns O(n²) into O(n), and the patterns that show up in interviews."),
    Topic("dsa_w3_c1", "Linked Lists — Reversal & Cycle Detection",
          "Reversing in place, Floyd's tortoise-and-hare, and avoiding off-by-one bugs."),
    Topic("dsa_w3_c2", "Stacks & Queues — Monotonic Patterns",
          "Monotonic stack/queue and the problems where they unlock O(n) solutions."),
    Topic("dsa_w4_c1", "Binary Trees & Traversals",
          "Pre/in/post-order traversals, recursive vs iterative, and level-order with BFS."),
    Topic("dsa_w4_c2", "Binary Search Trees & Heaps",
          "BST invariants, heap property, and using a priority queue to solve top-k problems."),
    Topic("dsa_w5_c1", "Graph Representation & BFS",
          "Adjacency list vs matrix and BFS for shortest path on unweighted graphs."),
    Topic("dsa_w5_c2", "DFS & Connected Components",
          "Recursive and iterative DFS, cycle detection, and counting connected components."),
    Topic("dsa_w6_c1", "Recursion & Backtracking",
          "Building a backtracking template and applying it to subsets, permutations, and N-Queens."),
    Topic("dsa_w6_c2", "Divide & Conquer",
          "Merge sort, quick sort, and the recurrences that explain their running time."),
    Topic("dsa_w7_c1", "Dynamic Programming I — Memoization",
          "Top-down DP, identifying overlapping subproblems, and converting recursion to memoization."),
    Topic("dsa_w7_c2", "Dynamic Programming II — Tabulation",
          "Bottom-up DP, classic problems (knapsack, LIS), and space-optimisation tricks."),
    Topic("dsa_w8_c1", "Greedy Algorithms",
          "When greedy works (and when it doesn't), proof by exchange, and intervals problems."),
    Topic("dsa_w8_c2", "Tries & Advanced Strings",
          "Building a trie, prefix queries, and suffix-array intuition."),
    Topic("dsa_w9_c1", "Mock Interviews — Patterns Recap",
          "Live mock interview, debrief, and a tour of the most common interview patterns."),
    Topic("dsa_w9_c2", "Mock Interviews — Hard Problems",
          "Working through a hard problem live with hints, and how to recover from a stuck moment."),
    Topic("dsa_w10_c1", "Career Prep — Resume & Behavioral",
          "Resume review, STAR-format behavioural answers, and the questions that always show up."),
    Topic("dsa_w10_c2", "Capstone Mock Interview Day",
          "Final mock interview round with feedback and next-step planning."),
]

# Topic helpers ------------------------------------------------------------

ALL_TOPICS: dict[str, Topic] = {t.key: t for t in (FSWD_TOPICS + DSA_TOPICS)}


def topic(key: str) -> Topic:
    return ALL_TOPICS[key]


# ---------------------------------------------------------------------------
# One-off / non-curriculum class topics (office hours, guest lectures, etc.)
# ---------------------------------------------------------------------------
ONE_OFF_TOPICS: dict[str, Topic] = {
    "office_hours": Topic("office_hours", "FSWD-47 Office Hours — Drop-in Q&A",
                          "Open Q&A with Sarah and the TAs. Bring assignment questions, blockers, or career advice topics."),
    "ta_sync": Topic("ta_sync", "Sarah ↔ TAs Weekly Sync",
                     "Weekly TA sync — student progress flags, grading calibration, and content updates."),
    "team_standup": Topic("team_standup", "Lumen Academy Team Standup",
                          "Weekly ops standup — admissions pipeline, instructor coverage, hiring partner updates."),
    "guest_sysdesign": Topic("guest_sysdesign", "Guest Lecture — Designing Twitter at Scale",
                             "David Brooks shares lessons from designing high-throughput timeline systems."),
    "guest_db": Topic("guest_db", "Guest Lecture — Postgres in Production",
                      "Emily Carter on indexes, vacuum, and the operational realities of running Postgres."),
    "guest_devops": Topic("guest_devops", "Guest Lecture — Modern DevOps with Kubernetes",
                          "Andrew Mitchell on container orchestration and progressive delivery."),
    "info_session": Topic("info_session", "Lumen Academy — Prospective Student Info Session",
                          "Curriculum overview, outcomes, financing options, and live Q&A for prospective students."),
    "mock_interview": Topic("mock_interview", "Mock Interview — Coding & System Design",
                            "60-minute simulated interview with detailed feedback."),
    "code_review": Topic("code_review", "Code Review Session — Capstone Projects",
                         "Live code review of student capstones with concrete refactoring suggestions."),
    "capstone_demo": Topic("capstone_demo", "FSWD-46 Capstone Presentations",
                           "Final capstone demos from the FSWD-46 cohort."),
    "alumni_panel": Topic("alumni_panel", "FSWD-46 Alumni Panel — Life After Lumen",
                          "Recent grads share their job-search journeys and first-90-days-on-the-job lessons."),
    "hiring_intro": Topic("hiring_intro", "Hiring Partner Intro — Aurora Soft",
                          "Engineering team intro and live coding-culture Q&A from Aurora Soft."),
    "1_1_student": Topic("1_1_student", "1:1 Student Check-in",
                         "30-minute private check-in covering progress, blockers, and goals."),
    "1_1_ta": Topic("1_1_ta", "1:1 with TA",
                    "Weekly 1:1 between Sarah and an individual TA."),
    "fswd48_kickoff_prep": Topic("fswd48_kickoff_prep", "FSWD-48 Kickoff Prep — Curriculum Walkthrough",
                                  "Internal walkthrough of the FSWD-48 syllabus and updated capstone rubric."),
    "great_engineer": Topic(
        "great_engineer",
        "How to be a great software engineer",
        "Career talk on the five things expected from a strong engineer, "
        "where to learn them, and how to honestly evaluate your own progress.",
    ),
}


def one_off(key: str) -> Topic:
    return ONE_OFF_TOPICS[key]
