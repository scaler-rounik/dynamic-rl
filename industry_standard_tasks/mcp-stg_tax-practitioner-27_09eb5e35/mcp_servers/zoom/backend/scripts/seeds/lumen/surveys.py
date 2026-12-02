"""Survey definitions for Lumen Academy.

Each survey is attached to one or more past meetings via SurveyMeetingLink.
Survey type codes match the existing model: 2=Poll, 3=Quiz, 4=Survey.
Question type codes: 0=single, 1=multi, 4=short answer, 5=long answer.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SChoice:
    label: str
    weight: float = 0.0


@dataclass(frozen=True)
class SQuestion:
    name: str
    type: int  # 0 single, 1 multi, 4 short, 5 long
    required: bool = True
    choices: tuple[SChoice, ...] = ()
    correct_index: int = -1  # 0-based; -1 = no correct answer (poll/opinion)


@dataclass(frozen=True)
class SurveyDef:
    key: str
    name: str
    description: str
    type: int  # 2 poll, 3 quiz, 4 survey
    questions: tuple[SQuestion, ...]
    in_trash: bool = False
    starred: bool = False


_RATING_CHOICES = (
    SChoice("1 — Strongly disagree", 1),
    SChoice("2", 2),
    SChoice("3 — Neutral", 3),
    SChoice("4", 4),
    SChoice("5 — Strongly agree", 5),
)

_NPS_CHOICES = tuple(SChoice(str(i), float(i)) for i in range(11))


SURVEYS: list[SurveyDef] = [
    SurveyDef(
        key="fswd47_wk1_feedback",
        name="FSWD-47 Week 1 Feedback",
        description="Tell us how week 1 of FSWD-47 landed — pacing, content, and what to adjust for week 2.",
        type=4,
        questions=(
            SQuestion("How would you rate week 1 overall?", 0, True, _RATING_CHOICES),
            SQuestion("Pacing felt:", 0, True, (
                SChoice("Too slow"), SChoice("Just right", 5), SChoice("Too fast"),
            )),
            SQuestion("Which class was most valuable?", 1, False, (
                SChoice("Course Kickoff & HTML Foundations"),
                SChoice("CSS Box Model & Selectors"),
                SChoice("CSS Layout — Flexbox"),
            )),
            SQuestion("Anything Sarah or the TAs should adjust for week 2?", 5, False),
        ),
    ),
    SurveyDef(
        key="fswd47_wk2_feedback",
        name="FSWD-47 Week 2 Feedback",
        description="Quick pulse on the CSS-mastery week.",
        type=4,
        questions=(
            SQuestion("How comfortable do you feel with CSS Grid now?", 0, True, _RATING_CHOICES),
            SQuestion("Animations & transitions class clarity:", 0, True, _RATING_CHOICES),
            SQuestion("Did the build-tools class clarify or confuse?", 0, True, (
                SChoice("Clarified a lot", 5), SChoice("Slight clarity"),
                SChoice("Neutral"), SChoice("More confused than before"),
            )),
            SQuestion("Which CSS topic do you want more practice on?", 1, False, (
                SChoice("Grid"), SChoice("Flexbox"),
                SChoice("Animations"), SChoice("Tailwind / SCSS"),
                SChoice("Responsive design"),
            )),
            SQuestion("Pace of week 2 felt:", 0, True, (
                SChoice("Too slow"), SChoice("Just right", 5), SChoice("Too fast"),
            )),
            SQuestion("Open feedback for week 2:", 5, False),
        ),
    ),
    SurveyDef(
        key="fswd47_wk3_feedback",
        name="FSWD-47 Week 3 Feedback — JavaScript",
        description="JS fundamentals week pulse — closures, types, iteration.",
        type=4,
        questions=(
            SQuestion("Closures clicked for you this week?", 0, True, _RATING_CHOICES),
            SQuestion("How comfortable are you with array methods (map/filter/reduce)?", 0, True, _RATING_CHOICES),
            SQuestion("Hardest concept in week 3:", 0, True, (
                SChoice("Type coercion gotchas"), SChoice("Closures and scope"),
                SChoice("Array methods (map/filter/reduce)"), SChoice("Hoisting"),
                SChoice("`this` and arrow functions"),
            )),
            SQuestion("Live coding pace was:", 0, True, (
                SChoice("Too slow"), SChoice("Just right", 5), SChoice("Too fast"),
            )),
            SQuestion("Did the closure exercises help cement the concept?", 0, True, _RATING_CHOICES),
            SQuestion("Suggestions to improve the JS foundation week:", 5, False),
        ),
    ),
    SurveyDef(
        key="fswd47_wk4_feedback",
        name="FSWD-47 Week 4 Feedback — Async & DOM",
        description="DOM, callbacks, promises, and async/await pulse.",
        type=4,
        starred=True,
        questions=(
            SQuestion("Promises feel natural now?", 0, True, _RATING_CHOICES),
            SQuestion("Async/await pace:", 0, True, (
                SChoice("Too slow"), SChoice("Just right", 5), SChoice("Too fast"),
            )),
            SQuestion("Were the live coding sessions effective?", 0, True, _RATING_CHOICES),
            SQuestion("What concept needs another pass?", 5, False),
        ),
    ),
    SurveyDef(
        key="fswd47_wk5_feedback",
        name="FSWD-47 Week 5 Feedback — React Basics",
        description="React intro week — JSX, components, props, forms, lists.",
        type=4,
        questions=(
            SQuestion("React intro confidence:", 0, True, _RATING_CHOICES),
            SQuestion("Component thinking is clicking:", 0, True, _RATING_CHOICES),
            SQuestion("Forms and controlled inputs feel comfortable:", 0, True, _RATING_CHOICES),
            SQuestion("Trickiest concept in week 5:", 0, True, (
                SChoice("JSX rules"), SChoice("Lifting state up"),
                SChoice("Controlled inputs"), SChoice("List keys"),
                SChoice("StrictMode double-invoke"),
            )),
            SQuestion("How was the live coding pace?", 0, True, (
                SChoice("Too slow"), SChoice("Just right", 5), SChoice("Too fast"),
            )),
            SQuestion("What single thing would have made week 5 better?", 5, False),
        ),
    ),
    SurveyDef(
        key="fswd47_mid_pulse",
        name="FSWD-47 Mid-Cohort Pulse",
        description="Halfway through — overall sentiment, instructor feedback, ops feedback.",
        type=4,
        starred=True,
        questions=(
            SQuestion("Overall, how is the cohort going?", 0, True, _RATING_CHOICES),
            SQuestion("How likely are you to recommend Lumen Academy to a friend?", 0, True, _NPS_CHOICES),
            SQuestion("Sarah's teaching effectiveness:", 0, True, _RATING_CHOICES),
            SQuestion("TA support effectiveness:", 0, True, _RATING_CHOICES),
            SQuestion("Top thing we should keep doing:", 5, False),
            SQuestion("Top thing we should change:", 5, False),
        ),
    ),
    SurveyDef(
        key="dsa12_wk1_feedback",
        name="DSA-12 Week 1 Feedback",
        description="DSA cohort kickoff feedback — Big-O and two-pointer week.",
        type=4,
        questions=(
            SQuestion("Big-O explanation clarity:", 0, True, _RATING_CHOICES),
            SQuestion("Two-pointer pattern is sticking:", 0, True, _RATING_CHOICES),
            SQuestion("Comfort level with classifying snippet complexity:", 0, True, _RATING_CHOICES),
            SQuestion("Pace of week 1:", 0, True, (
                SChoice("Too slow"), SChoice("Just right", 5), SChoice("Too fast"),
            )),
            SQuestion("How many portal problems did you solve?", 0, True, (
                SChoice("0–2"), SChoice("3–5"), SChoice("6–8"), SChoice("9+"),
            )),
            SQuestion("Open feedback for week 1:", 5, False),
        ),
    ),
    SurveyDef(
        key="dsa12_wk2_feedback",
        name="DSA-12 Week 2 Feedback",
        description="Strings and hash maps week.",
        type=4,
        questions=(
            SQuestion("Hash-map pattern clarity:", 0, True, _RATING_CHOICES),
            SQuestion("Sliding-window-with-hashmap pattern feels:", 0, True, (
                SChoice("Crystal clear", 5), SChoice("Mostly clear"),
                SChoice("Neutral"), SChoice("Fuzzy"), SChoice("Lost"),
            )),
            SQuestion("Hardest problem this week:", 0, True, (
                SChoice("Longest substring without repeats"),
                SChoice("Group anagrams"),
                SChoice("Valid palindrome"),
                SChoice("Two-sum variants"),
            )),
            SQuestion("Time you spent on portal problems this week:", 0, True, (
                SChoice("< 2 hrs"), SChoice("2–4 hrs"),
                SChoice("4–6 hrs"), SChoice("6+ hrs"),
            )),
            SQuestion("Did the live walk-through of substrings help?", 0, True, _RATING_CHOICES),
            SQuestion("Open notes:", 5, False),
        ),
    ),
    SurveyDef(
        key="dsa12_wk3_feedback",
        name="DSA-12 Week 3 Feedback",
        description="Linked lists, stacks, monotonic patterns.",
        type=4,
        questions=(
            SQuestion("In-place linked-list reversal — confident?", 0, True, _RATING_CHOICES),
            SQuestion("Floyd's cycle detection clarity:", 0, True, _RATING_CHOICES),
            SQuestion("Monotonic stacks make sense to you:", 0, True, _RATING_CHOICES),
            SQuestion("Which problem felt hardest?", 0, True, (
                SChoice("Reverse linked list"),
                SChoice("Detect cycle"),
                SChoice("Next greater element"),
                SChoice("Largest rectangle in histogram"),
            )),
            SQuestion("Pace of week 3:", 0, True, (
                SChoice("Too slow"), SChoice("Just right", 5), SChoice("Too fast"),
            )),
            SQuestion("What needs more reps?", 5, False),
        ),
    ),
    SurveyDef(
        key="dsa12_wk4_feedback",
        name="DSA-12 Week 4 Feedback — Trees",
        description="Trees, traversals, BSTs, heaps.",
        type=4,
        questions=(
            SQuestion("Recursion-on-trees confidence:", 0, True, _RATING_CHOICES),
            SQuestion("Iterative DFS feels:", 0, True, (
                SChoice("Natural", 5), SChoice("Manageable"),
                SChoice("Tricky"), SChoice("I avoid it"),
            )),
            SQuestion("Top-K with heap is clear:", 0, True, _RATING_CHOICES),
            SQuestion("Which traversal do you find most error-prone?", 0, True, (
                SChoice("Pre-order"), SChoice("In-order"),
                SChoice("Post-order"), SChoice("Level-order (BFS)"),
            )),
            SQuestion("Mental energy for week 4 felt:", 0, True, (
                SChoice("Easy"), SChoice("Just right", 5),
                SChoice("Heavy"), SChoice("Overwhelming"),
            )),
            SQuestion("Anything to revisit before graphs week?", 5, False),
        ),
    ),
    SurveyDef(
        key="fswd46_capstone_feedback",
        name="FSWD-46 Capstone Feedback",
        description="Final feedback from FSWD-46 graduating cohort.",
        type=4,
        starred=True,
        questions=(
            SQuestion("How would you rate your capstone experience?", 0, True, _RATING_CHOICES),
            SQuestion("How prepared do you feel for job interviews?", 0, True, _RATING_CHOICES),
            SQuestion("Would you hire Lumen Academy alumni?", 0, True, (
                SChoice("Definitely yes"), SChoice("Probably yes"),
                SChoice("Maybe"), SChoice("Probably no"), SChoice("Definitely no"),
            )),
            SQuestion("Most valuable capstone moment:", 5, False),
            SQuestion("What was missing from the program?", 5, False),
        ),
    ),
    SurveyDef(
        key="fswd46_alumni_panel_feedback",
        name="FSWD-46 Alumni Panel Feedback",
        description="Alumni-panel session feedback.",
        type=4,
        questions=(
            SQuestion("Was the alumni panel useful?", 0, True, _RATING_CHOICES),
            SQuestion("Which alumni perspective resonated most?", 0, True, (
                SChoice("Job-search journey"),
                SChoice("First 30 days on the job"),
                SChoice("Salary negotiation"),
                SChoice("Day-to-day workflow"),
                SChoice("Imposter syndrome"),
            )),
            SQuestion("Did the panel change anything about your job-search plans?", 0, True, (
                SChoice("Yes — significantly"), SChoice("Yes — a bit"),
                SChoice("No"), SChoice("Not sure yet"),
            )),
            SQuestion("Length of the panel felt:", 0, True, (
                SChoice("Too short"), SChoice("Just right", 5), SChoice("Too long"),
            )),
            SQuestion("Would you want another alumni panel?", 0, True, _RATING_CHOICES),
            SQuestion("Most useful insight from the panel:", 5, False),
        ),
    ),
    SurveyDef(
        key="guest_sysdesign_feedback",
        name="Guest Lecture Feedback — David Brooks (System Design)",
        description="Feedback on David Brooks's guest lecture.",
        type=4,
        questions=(
            SQuestion("How valuable was the guest lecture?", 0, True, _RATING_CHOICES),
            SQuestion("Pace of the lecture:", 0, True, (
                SChoice("Too slow"), SChoice("Just right", 5), SChoice("Too fast"),
            )),
            SQuestion("Would you want a follow-up session?", 0, True, (
                SChoice("Yes — same speaker"), SChoice("Yes — same topic, new speaker"),
                SChoice("No — once was enough"),
            )),
            SQuestion("Open feedback:", 5, False),
        ),
    ),
    SurveyDef(
        key="guest_db_feedback",
        name="Guest Lecture Feedback — Emily Carter (Postgres)",
        description="Feedback on Emily Carter's Postgres in production lecture.",
        type=4,
        questions=(
            SQuestion("How valuable was the lecture?", 0, True, _RATING_CHOICES),
            SQuestion("Topics covered well:", 1, False, (
                SChoice("Indexes"), SChoice("Vacuum and bloat"),
                SChoice("Replication"), SChoice("Backups and PITR"),
                SChoice("Query plans (EXPLAIN)"),
            )),
            SQuestion("How comfortable do you feel running Postgres in prod now?", 0, True, _RATING_CHOICES),
            SQuestion("Lecture pace:", 0, True, (
                SChoice("Too slow"), SChoice("Just right", 5), SChoice("Too fast"),
            )),
            SQuestion("Want a follow-up on advanced Postgres?", 0, True, (
                SChoice("Yes — same speaker"), SChoice("Yes — different speaker"),
                SChoice("No, this was enough"),
            )),
            SQuestion("Open feedback:", 5, False),
        ),
    ),
    SurveyDef(
        key="info_session_followup",
        name="Prospective Student Info Session — Follow-up",
        description="Quick follow-up after the prospective student info session.",
        type=4,
        questions=(
            SQuestion("How likely are you to apply to FSWD-48?", 0, True, _NPS_CHOICES),
            SQuestion("Was the curriculum overview clear?", 0, True, _RATING_CHOICES),
            SQuestion("Biggest blocker to applying:", 0, True, (
                SChoice("Cost"), SChoice("Time commitment"),
                SChoice("Curriculum fit"), SChoice("Outcomes uncertainty"),
                SChoice("None — applying soon"),
            )),
            SQuestion("How did you hear about Lumen Academy?", 0, True, (
                SChoice("Friend / referral"), SChoice("Search engine"),
                SChoice("Social media"), SChoice("Career-change forum"),
                SChoice("Alumni post"),
            )),
            SQuestion("What additional info would help your decision?", 1, False, (
                SChoice("More outcomes data"), SChoice("Sample lecture recording"),
                SChoice("1:1 with an instructor"), SChoice("Alumni reference call"),
                SChoice("Detailed pricing breakdown"),
            )),
            SQuestion("Open question for Sarah:", 5, False),
        ),
    ),
    SurveyDef(
        key="instructor_pulse",
        name="Sarah's Teaching Pulse",
        description="Anonymous pulse on Sarah's teaching style.",
        type=4,
        questions=(
            SQuestion("Live coding sessions are effective:", 0, True, _RATING_CHOICES),
            SQuestion("Pace of explanations:", 0, True, (
                SChoice("Too slow"), SChoice("Just right", 5), SChoice("Too fast"),
            )),
            SQuestion("One thing Sarah should keep doing:", 5, False),
            SQuestion("One thing Sarah could improve:", 5, False),
        ),
    ),
    # ---------------------------------------------------------------------
    # Polls (type=2) — short, opinion-style, single-question class polls.
    # ---------------------------------------------------------------------
    SurveyDef(
        key="poll_pacing_pulse",
        name="Class Pacing Pulse",
        description="Quick pulse poll Sarah runs at the end of class.",
        type=2,
        questions=(
            SQuestion("How was today's pacing?", 0, True, (
                SChoice("Too slow"), SChoice("Just right"), SChoice("Too fast"),
            )),
        ),
    ),
    SurveyDef(
        key="poll_topic_preference",
        name="Optional Topic — Vote",
        description="Cohort vote on the bonus topic for next Friday's office hours.",
        type=2,
        questions=(
            SQuestion("Which bonus topic should we cover?", 0, True, (
                SChoice("TypeScript Generics Deep-Dive"),
                SChoice("Web Performance & Lighthouse"),
                SChoice("Testing — Vitest + Playwright"),
                SChoice("Git Internals — Rebases and Cherry-Picks"),
            )),
        ),
    ),
    SurveyDef(
        key="poll_energy_check",
        name="Energy Check",
        description="Anonymous one-question energy check before the second hour.",
        type=2,
        questions=(
            SQuestion("How are you feeling right now?", 0, True, (
                SChoice("🔥 On fire"), SChoice("👍 Good"),
                SChoice("😐 Average"), SChoice("😴 Fading"),
            )),
        ),
    ),
    SurveyDef(
        key="poll_recap_request",
        name="Need a Recap?",
        description="Show of hands — should we recap the previous class first?",
        type=2,
        questions=(
            SQuestion("Recap last class?", 0, True, (
                SChoice("Yes — full recap"), SChoice("Quick highlights only"),
                SChoice("No — let's go"),
            )),
        ),
    ),
    SurveyDef(
        key="poll_capstone_track",
        name="FSWD-47 Capstone Track Vote",
        description="Pick your capstone track preference.",
        type=2,
        questions=(
            SQuestion("Which track interests you most?", 0, True, (
                SChoice("Full-Stack SaaS Product"),
                SChoice("Real-Time Collaborative App"),
                SChoice("Data-Driven Dashboard"),
                SChoice("AI-Powered Tool"),
            )),
        ),
    ),
    SurveyDef(
        key="poll_office_hours_time",
        name="Office Hours — Best Time?",
        description="Single-question poll to pick a new office-hours slot.",
        type=2,
        questions=(
            SQuestion("Best office-hours slot for you?", 0, True, (
                SChoice("Tue 12 PM PT"), SChoice("Wed 12 PM PT"),
                SChoice("Fri 1 PM PT (current)"), SChoice("Sat 10 AM PT"),
            )),
        ),
    ),

    # ---------------------------------------------------------------------
    # Quizzes (type=3) — graded with correct answers.
    # ---------------------------------------------------------------------
    SurveyDef(
        key="quiz_js_fundamentals",
        name="JavaScript Fundamentals — Quick Quiz",
        description="5-question check after the JS Fundamentals week (Wk 3).",
        type=3,
        starred=True,
        questions=(
            SQuestion("What is `typeof null` in JavaScript?", 0, True, (
                SChoice("'null'"), SChoice("'object'"),
                SChoice("'undefined'"), SChoice("'none'"),
            ), correct_index=1),
            SQuestion("Which is block-scoped?", 0, True, (
                SChoice("var"), SChoice("let"), SChoice("function"),
                SChoice("None of the above"),
            ), correct_index=1),
            SQuestion("`[1,2,3].reduce((a,b)=>a+b, 0)` returns:", 0, True, (
                SChoice("6"), SChoice("[1,2,3]"), SChoice("0"), SChoice("TypeError"),
            ), correct_index=0),
            SQuestion("Which method does NOT mutate the original array?", 0, True, (
                SChoice("push"), SChoice("splice"), SChoice("map"), SChoice("sort"),
            ), correct_index=2),
            SQuestion("`==` vs `===`:", 0, True, (
                SChoice("Identical behavior"),
                SChoice("`===` does type coercion, `==` does not"),
                SChoice("`==` does type coercion, `===` does not"),
                SChoice("Both perform a strict comparison"),
            ), correct_index=2),
        ),
    ),
    SurveyDef(
        key="quiz_react_hooks",
        name="React Hooks — Mastery Check",
        description="6-question quiz after the React Hooks deep-dive (Wk 6).",
        type=3,
        questions=(
            SQuestion("What does useState return?", 0, True, (
                SChoice("A value only"), SChoice("A setter only"),
                SChoice("An array of [value, setter]"),
                SChoice("An object {value, set}"),
            ), correct_index=2),
            SQuestion("An empty dependency array `[]` on useEffect means:", 0, True, (
                SChoice("Runs every render"),
                SChoice("Runs once after mount"),
                SChoice("Never runs"),
                SChoice("Runs only on unmount"),
            ), correct_index=1),
            SQuestion("Custom hooks must:", 0, True, (
                SChoice("Start with `use`"), SChoice("Be inside a class"),
                SChoice("Return JSX"), SChoice("Always be async"),
            ), correct_index=0),
            SQuestion("useReducer is preferable when:", 0, True, (
                SChoice("State is a single boolean"),
                SChoice("State transitions are complex with multiple actions"),
                SChoice("You need refs"),
                SChoice("Performance is critical"),
            ), correct_index=1),
            SQuestion("Why does an effect run twice in dev?", 0, True, (
                SChoice("React bug"), SChoice("StrictMode validates cleanup"),
                SChoice("Concurrent mode hard-failure"),
                SChoice("Two components are mounted"),
            ), correct_index=1),
            SQuestion("Functional updater `setX(prev => ...)` fixes:", 0, True, (
                SChoice("Performance issues"), SChoice("Hydration mismatches"),
                SChoice("Stale closure bugs"),
                SChoice("Type errors only"),
            ), correct_index=2),
        ),
    ),
    SurveyDef(
        key="quiz_async_js",
        name="Async JavaScript — Quiz",
        description="5-question quiz after the callbacks/promises/async-await arc (Wk 4).",
        type=3,
        questions=(
            SQuestion("A Promise can be in how many states?", 0, True, (
                SChoice("1"), SChoice("2"), SChoice("3"), SChoice("4"),
            ), correct_index=2),
            SQuestion("What's the result of awaiting a non-Promise value?", 0, True, (
                SChoice("Throws"), SChoice("Returns undefined"),
                SChoice("Resolves with that value"),
                SChoice("Wraps it in Promise.reject"),
            ), correct_index=2),
            SQuestion("Default `fetch` behavior on 404:", 0, True, (
                SChoice("Throws"), SChoice("Resolves; check response.ok"),
                SChoice("Rejects with TypeError"), SChoice("Returns null"),
            ), correct_index=1),
            SQuestion("`Promise.all` short-circuits on:", 0, True, (
                SChoice("First fulfilled"), SChoice("First rejected"),
                SChoice("All fulfilled only"),
                SChoice("Never short-circuits"),
            ), correct_index=1),
            SQuestion("Inside an async function, await errors are caught by:", 0, True, (
                SChoice(".catch only"), SChoice("try/catch"),
                SChoice("Top-level error handler"),
                SChoice("They aren't catchable"),
            ), correct_index=1),
        ),
    ),
    SurveyDef(
        key="quiz_dsa_bigO",
        name="DSA — Big-O & Patterns Quiz",
        description="6-question DSA-12 mid-cohort quiz.",
        type=3,
        starred=True,
        questions=(
            SQuestion("Binary search on a sorted array runs in:", 0, True, (
                SChoice("O(1)"), SChoice("O(log n)"),
                SChoice("O(n)"), SChoice("O(n log n)"),
            ), correct_index=1),
            SQuestion("Two-pointer technique typically requires the input to be:", 0, True, (
                SChoice("Hashed"), SChoice("Sorted (often)"),
                SChoice("Unique"), SChoice("A linked list"),
            ), correct_index=1),
            SQuestion("Average lookup time of a hash map:", 0, True, (
                SChoice("O(log n)"), SChoice("O(n)"),
                SChoice("O(1)"), SChoice("O(n log n)"),
            ), correct_index=2),
            SQuestion("Floyd's cycle detection uses:", 0, True, (
                SChoice("Two pointers at different speeds"),
                SChoice("A hash set of nodes"),
                SChoice("Recursion"), SChoice("A stack"),
            ), correct_index=0),
            SQuestion("In-order traversal of a BST yields:", 0, True, (
                SChoice("Reversed sorted list"),
                SChoice("Sorted (ascending) list"),
                SChoice("Random order"), SChoice("Level order"),
            ), correct_index=1),
            SQuestion("Top-K largest elements with a min-heap of size k runs in:", 0, True, (
                SChoice("O(n log k)"), SChoice("O(n²)"),
                SChoice("O(k log n)"), SChoice("O(n log n) only"),
            ), correct_index=0),
        ),
    ),
    SurveyDef(
        key="quiz_html_css",
        name="HTML & CSS — Foundations Quiz",
        description="4-question quiz after Week 1 of FSWD-47.",
        type=3,
        questions=(
            SQuestion("Which has the highest CSS specificity?", 0, True, (
                SChoice("#main .nav a"), SChoice(".nav a"),
                SChoice("a"), SChoice("div a"),
            ), correct_index=0),
            SQuestion("Padding is measured from:", 0, True, (
                SChoice("Outside the border"),
                SChoice("Inside the border, around content"),
                SChoice("Inside the margin"),
                SChoice("Inside the content box"),
            ), correct_index=1),
            SQuestion("Property to align items along the main axis in flexbox:", 0, True, (
                SChoice("align-items"), SChoice("justify-content"),
                SChoice("flex-direction"), SChoice("align-self"),
            ), correct_index=1),
            SQuestion("Most performant CSS property to animate:", 0, True, (
                SChoice("width"), SChoice("top"),
                SChoice("transform"), SChoice("margin"),
            ), correct_index=2),
        ),
    ),
    SurveyDef(
        key="quiz_sql_basics",
        name="SQL — Basics Quiz",
        description="Quick SQL fundamentals quiz.",
        type=3,
        questions=(
            SQuestion("Which join returns rows when there's a match in BOTH tables?", 0, True, (
                SChoice("LEFT JOIN"), SChoice("RIGHT JOIN"),
                SChoice("INNER JOIN"), SChoice("FULL OUTER JOIN"),
            ), correct_index=2),
            SQuestion("An index speeds up:", 0, True, (
                SChoice("Writes"), SChoice("Reads (lookups and ranges)"),
                SChoice("Schema migrations"),
                SChoice("Backups"),
            ), correct_index=1),
            SQuestion("A primary key:", 0, True, (
                SChoice("Allows nulls"),
                SChoice("Must be unique and not null"),
                SChoice("Can repeat"),
                SChoice("Is the same as a foreign key"),
            ), correct_index=1),
            SQuestion("`SELECT COUNT(*) FROM t WHERE x IS NULL` counts:", 0, True, (
                SChoice("All rows"),
                SChoice("Rows where x is exactly NULL"),
                SChoice("Rows where x is empty string"),
                SChoice("Always 0"),
            ), correct_index=1),
        ),
    ),

    # ---------------------------------------------------------------------
    # More library Quizzes — one per cohort week not yet covered.
    # ---------------------------------------------------------------------
    SurveyDef(
        key="quiz_css_mastery",
        name="CSS Mastery — Quiz",
        description="4-question quiz for the CSS Grid / animations / tooling week.",
        type=3,
        questions=(
            SQuestion("Which creates a responsive auto-wrapping grid?", 0, True, (
                SChoice("repeat(auto-fit, minmax(200px, 1fr))"),
                SChoice("repeat(4, 1fr)"),
                SChoice("auto"),
                SChoice("inherit"),
            ), correct_index=0),
            SQuestion("Most performant property to animate:", 0, True, (
                SChoice("width"), SChoice("top"),
                SChoice("transform"), SChoice("margin"),
            ), correct_index=2),
            SQuestion("`align-items: stretch` on flex container makes children…", 0, True, (
                SChoice("Same width"), SChoice("Same height (cross-axis fill)"),
                SChoice("Centered"), SChoice("Hidden"),
            ), correct_index=1),
            SQuestion("Tailwind utilities are best when…", 0, True, (
                SChoice("You want global styles"),
                SChoice("You want co-located, composition-first styles"),
                SChoice("You can't use CSS"),
                SChoice("IE11 is required"),
            ), correct_index=1),
        ),
    ),
    SurveyDef(
        key="quiz_functions_closures",
        name="Functions & Closures — Quiz",
        description="5-question quiz on the closures class.",
        type=3,
        questions=(
            SQuestion("A closure is best described as…", 0, True, (
                SChoice("A function that returns another function"),
                SChoice("A function capturing variables from its enclosing scope"),
                SChoice("A way to make functions private"),
                SChoice("Same as a class"),
            ), correct_index=1),
            SQuestion("Function declarations are…", 0, True, (
                SChoice("Hoisted with body"),
                SChoice("Hoisted variable only"),
                SChoice("Not hoisted"),
                SChoice("Always async"),
            ), correct_index=0),
            SQuestion("Arrow functions and `this`:", 0, True, (
                SChoice("Bind their own this"),
                SChoice("Inherit this from lexical scope"),
                SChoice("Throw on this access"),
                SChoice("Always undefined"),
            ), correct_index=1),
            SQuestion("Memoization uses what technique?", 0, True, (
                SChoice("Recursion"), SChoice("Closure over a cache"),
                SChoice("Generators"), SChoice("Promises"),
            ), correct_index=1),
            SQuestion("`let` in a for-loop callback…", 0, True, (
                SChoice("Creates a new binding per iteration"),
                SChoice("Behaves like `var`"),
                SChoice("Throws an error"),
                SChoice("Is forbidden"),
            ), correct_index=0),
        ),
    ),
    SurveyDef(
        key="quiz_dom_events",
        name="DOM & Events — Quiz",
        description="4-question quiz after DOM/events class.",
        type=3,
        questions=(
            SQuestion("Event delegation works because of…", 0, True, (
                SChoice("Bubbling"), SChoice("Capturing only"),
                SChoice("Frame timing"), SChoice("Polling"),
            ), correct_index=0),
            SQuestion("Fastest way to remove all children of a node:", 0, True, (
                SChoice("removeChild loop"), SChoice("innerHTML = ''"),
                SChoice("replaceChildren()"), SChoice("textContent = ''"),
            ), correct_index=2),
            SQuestion("`event.target` vs `event.currentTarget`:", 0, True, (
                SChoice("Always the same"),
                SChoice("target is what was clicked; currentTarget is the listener owner"),
                SChoice("Reverse of above"),
                SChoice("Both refer to body"),
            ), correct_index=1),
            SQuestion("`addEventListener('click', fn, { once: true })` does what?", 0, True, (
                SChoice("Listens forever"),
                SChoice("Listens then auto-removes"),
                SChoice("Throws"),
                SChoice("Listens only on capture phase"),
            ), correct_index=1),
        ),
    ),
    SurveyDef(
        key="quiz_components_props",
        name="Components & Props — Quiz",
        description="4-question quiz on React composition basics.",
        type=3,
        questions=(
            SQuestion("Lifting state up means…", 0, True, (
                SChoice("Calling setState in a parent"),
                SChoice("Moving shared state to the closest common ancestor"),
                SChoice("Using Redux"),
                SChoice("Caching state in localStorage"),
            ), correct_index=1),
            SQuestion("Setting state triggers…", 0, True, (
                SChoice("Direct DOM mutation"),
                SChoice("Re-render of the component"),
                SChoice("Page refresh"),
                SChoice("Effect cleanup only"),
            ), correct_index=1),
            SQuestion("Why does React need a `key` on list items?", 0, True, (
                SChoice("Accessibility"),
                SChoice("To efficiently identify items between renders"),
                SChoice("Cosmetic"),
                SChoice("Prevent XSS"),
            ), correct_index=1),
            SQuestion("A controlled input means…", 0, True, (
                SChoice("It's been validated"),
                SChoice("Its value is driven by React state"),
                SChoice("You used useRef"),
                SChoice("It's readOnly"),
            ), correct_index=1),
        ),
    ),
    SurveyDef(
        key="quiz_routing_data",
        name="Routing & Data Fetching — Quiz",
        description="4-question quiz on React Router and data layer.",
        type=3,
        questions=(
            SQuestion("Stale-while-revalidate means…", 0, True, (
                SChoice("Show cached data, refetch in background"),
                SChoice("Block UI until network finishes"),
                SChoice("Never cache"),
                SChoice("Refresh only on focus"),
            ), correct_index=0),
            SQuestion("Nested React Router routes need…", 0, True, (
                SChoice("A flat route table"),
                SChoice("An <Outlet /> in the parent route element"),
                SChoice("<Switch>"),
                SChoice("Manual location parsing"),
            ), correct_index=1),
            SQuestion("Optimistic updates require…", 0, True, (
                SChoice("Server-only state"),
                SChoice("Local rollback on failure"),
                SChoice("JWT auth"),
                SChoice("WebSockets"),
            ), correct_index=1),
            SQuestion("React Hook Form's perf advantage comes from…", 0, True, (
                SChoice("Uncontrolled inputs by default"),
                SChoice("Re-rendering everything"),
                SChoice("Redux internals"),
                SChoice("It's slower"),
            ), correct_index=0),
        ),
    ),
    SurveyDef(
        key="quiz_node_express",
        name="Node & Express — Quiz",
        description="5-question quiz on Node fundamentals and Express.",
        type=3,
        questions=(
            SQuestion("CommonJS export uses…", 0, True, (
                SChoice("export default"), SChoice("module.exports"),
                SChoice("global.exports"), SChoice("package.json"),
            ), correct_index=1),
            SQuestion("ESM in Node requires…", 0, True, (
                SChoice("No setup"),
                SChoice("`\"type\": \"module\"` or .mjs"),
                SChoice("Babel only"),
                SChoice("TypeScript only"),
            ), correct_index=1),
            SQuestion("`req.body` requires…", 0, True, (
                SChoice("Always available"),
                SChoice("express.json() / urlencoded middleware"),
                SChoice("Cookies"),
                SChoice("TypeScript"),
            ), correct_index=1),
            SQuestion("Express error handler signature has…", 0, True, (
                SChoice("3 args"),
                SChoice("4 args (err, req, res, next)"),
                SChoice("2 args"),
                SChoice("Same as regular middleware"),
            ), correct_index=1),
            SQuestion("`next(err)` does what?", 0, True, (
                SChoice("Skips middlewares only"),
                SChoice("Forwards to error-handling middleware"),
                SChoice("Sends 500 directly"),
                SChoice("Logs to console"),
            ), correct_index=1),
        ),
    ),
    SurveyDef(
        key="quiz_auth_security",
        name="Auth & Security — Quiz",
        description="5-question quiz on auth + OWASP basics.",
        type=3,
        questions=(
            SQuestion("Server-side sessions store state…", 0, True, (
                SChoice("In a JWT"),
                SChoice("On the server (DB / cache)"),
                SChoice("In localStorage"),
                SChoice("In the URL"),
            ), correct_index=1),
            SQuestion("JWTs are best when…", 0, True, (
                SChoice("You need easy revocation"),
                SChoice("You want stateless services that scale horizontally"),
                SChoice("You need SSR only"),
                SChoice("You can't use HTTPS"),
            ), correct_index=1),
            SQuestion("CSRF is mitigated primarily by…", 0, True, (
                SChoice("Input sanitization"),
                SChoice("Same-site cookies + CSRF tokens"),
                SChoice("HTTPS only"),
                SChoice("Bcrypt"),
            ), correct_index=1),
            SQuestion("Prepared statements prevent…", 0, True, (
                SChoice("XSS"),
                SChoice("SQL injection"),
                SChoice("CSRF"),
                SChoice("Clickjacking"),
            ), correct_index=1),
            SQuestion("OAuth 2.0 PKCE is recommended for…", 0, True, (
                SChoice("Server-to-server only"),
                SChoice("SPAs and mobile apps"),
                SChoice("JWT-only flows"),
                SChoice("Browser cookies only"),
            ), correct_index=1),
        ),
    ),
    SurveyDef(
        key="quiz_devops",
        name="DevOps — Docker & CI/CD Quiz",
        description="5-question quiz on Docker, CI/CD, and deployment.",
        type=3,
        questions=(
            SQuestion("Multi-stage Dockerfile mainly…", 0, True, (
                SChoice("Speeds up builds"),
                SChoice("Keeps build deps out of final image"),
                SChoice("Disables caching"),
                SChoice("Replaces docker-compose"),
            ), correct_index=1),
            SQuestion("Docker layer caching is invalidated when…", 0, True, (
                SChoice("Any source file changes"),
                SChoice("An earlier layer's input changes"),
                SChoice("You restart Docker"),
                SChoice("Never"),
            ), correct_index=1),
            SQuestion("GitHub Actions secrets are…", 0, True, (
                SChoice("Plaintext in YAML"),
                SChoice("Encrypted; available via `secrets.NAME`"),
                SChoice("Stored in package.json"),
                SChoice("Public to forks by default"),
            ), correct_index=1),
            SQuestion("Blue-green deploy strategy means…", 0, True, (
                SChoice("Two identical environments; switch traffic atomically"),
                SChoice("Deploy at sunrise"),
                SChoice("Use only green-themed environments"),
                SChoice("Always rollback"),
            ), correct_index=0),
            SQuestion("Container vs VM — containers…", 0, True, (
                SChoice("Boot a full OS each"),
                SChoice("Share the host kernel"),
                SChoice("Are slower than VMs"),
                SChoice("Need a hypervisor"),
            ), correct_index=1),
        ),
    ),
    SurveyDef(
        key="quiz_system_design",
        name="System Design — Foundations Quiz",
        description="5-question quiz after the System Design class.",
        type=3,
        questions=(
            SQuestion("A read-heavy system benefits most from…", 0, True, (
                SChoice("Sharding writes"),
                SChoice("Read replicas + caching"),
                SChoice("Smaller indexes"),
                SChoice("Higher write QPS"),
            ), correct_index=1),
            SQuestion("A queue between two services helps with…", 0, True, (
                SChoice("Latency only"),
                SChoice("Decoupling and back-pressure"),
                SChoice("Always increasing throughput"),
                SChoice("Schema migrations"),
            ), correct_index=1),
            SQuestion("CDN edge caches improve…", 0, True, (
                SChoice("Database write latency"),
                SChoice("Static-asset latency for global users"),
                SChoice("In-memory cache size"),
                SChoice("CI build time"),
            ), correct_index=1),
            SQuestion("CAP theorem says you trade between…", 0, True, (
                SChoice("CPU, Availability, Performance"),
                SChoice("Consistency, Availability, Partition tolerance"),
                SChoice("Caching, Auth, Privacy"),
                SChoice("Cost, Availability, Performance"),
            ), correct_index=1),
            SQuestion("Idempotent endpoints…", 0, True, (
                SChoice("Always return 201"),
                SChoice("Produce the same effect when called multiple times"),
                SChoice("Are read-only by definition"),
                SChoice("Can't be cached"),
            ), correct_index=1),
        ),
    ),
    SurveyDef(
        key="quiz_dsa_strings",
        name="DSA — Strings & Hashing Quiz",
        description="5-question quiz on the strings/hashmap week.",
        type=3,
        questions=(
            SQuestion("Anagram detection is fastest in…", 0, True, (
                SChoice("O(n log n) by sorting"),
                SChoice("O(n) by hashing character counts"),
                SChoice("O(n²) brute force"),
                SChoice("O(1)"),
            ), correct_index=1),
            SQuestion("Best in-place palindrome check uses…", 0, True, (
                SChoice("Reverse and compare"),
                SChoice("Two pointers from ends to middle"),
                SChoice("Hash both halves"),
                SChoice("Sort and compare"),
            ), correct_index=1),
            SQuestion("Average lookup of a hash map:", 0, True, (
                SChoice("O(log n)"), SChoice("O(n)"),
                SChoice("O(1)"), SChoice("O(n log n)"),
            ), correct_index=2),
            SQuestion("A hash collision is when…", 0, True, (
                SChoice("Two keys hash to the same bucket"),
                SChoice("Two values are equal"),
                SChoice("The map is empty"),
                SChoice("We rehash too often"),
            ), correct_index=0),
            SQuestion("Sliding window with a hash map best fits…", 0, True, (
                SChoice("Sorting"),
                SChoice("Longest substring with constraints"),
                SChoice("Detecting cycles"),
                SChoice("Topological sort"),
            ), correct_index=1),
        ),
    ),
    SurveyDef(
        key="quiz_dsa_linked_stacks",
        name="DSA — Linked Lists & Stacks Quiz",
        description="5-question quiz on linked lists, stacks, and monotonic patterns.",
        type=3,
        questions=(
            SQuestion("Floyd's cycle detection uses…", 0, True, (
                SChoice("Two pointers at different speeds"),
                SChoice("A hash set of nodes"),
                SChoice("Recursion"),
                SChoice("A stack"),
            ), correct_index=0),
            SQuestion("In-place reversal of a linked list:", 0, True, (
                SChoice("O(1) extra space, O(n) time"),
                SChoice("O(n) extra space"),
                SChoice("O(log n) extra space"),
                SChoice("Impossible"),
            ), correct_index=0),
            SQuestion("A monotonic stack is useful for…", 0, True, (
                SChoice("Reverse a string"),
                SChoice("Next greater element"),
                SChoice("Sort an array"),
                SChoice("Binary search"),
            ), correct_index=1),
            SQuestion("BFS uses…", 0, True, (
                SChoice("Stack"), SChoice("Queue"),
                SChoice("Heap"), SChoice("Hash map"),
            ), correct_index=1),
            SQuestion("Off-by-one bugs in linked lists are most often around…", 0, True, (
                SChoice("Empty list / single element edge"),
                SChoice("Capacity"),
                SChoice("Hashing"),
                SChoice("Random access"),
            ), correct_index=0),
        ),
    ),
    SurveyDef(
        key="quiz_dsa_trees_heaps",
        name="DSA — Trees & Heaps Quiz",
        description="5-question quiz on trees, BSTs, and heaps.",
        type=3,
        questions=(
            SQuestion("In-order traversal of a BST yields:", 0, True, (
                SChoice("Reversed sorted list"),
                SChoice("Sorted ascending list"),
                SChoice("Random order"),
                SChoice("Level order"),
            ), correct_index=1),
            SQuestion("BFS uses which data structure?", 0, True, (
                SChoice("Stack"), SChoice("Queue"),
                SChoice("Heap"), SChoice("Set"),
            ), correct_index=1),
            SQuestion("A max-heap guarantees…", 0, True, (
                SChoice("Children are smaller than the parent"),
                SChoice("Tree is balanced AVL"),
                SChoice("Search is O(log n)"),
                SChoice("Same as a BST"),
            ), correct_index=0),
            SQuestion("Top-K largest with a min-heap of size k runs in…", 0, True, (
                SChoice("O(n log k)"), SChoice("O(n²)"),
                SChoice("O(k log n)"), SChoice("O(n log n)"),
            ), correct_index=0),
            SQuestion("Iterative DFS uses…", 0, True, (
                SChoice("A queue"), SChoice("An explicit stack"),
                SChoice("A heap"), SChoice("Recursion only"),
            ), correct_index=1),
        ),
    ),
    SurveyDef(
        key="quiz_dsa_graphs",
        name="DSA — Graphs Quiz",
        description="4-question quiz on graph representation and traversal.",
        type=3,
        questions=(
            SQuestion("BFS on an unweighted graph finds…", 0, True, (
                SChoice("Maximum path"),
                SChoice("Shortest path"),
                SChoice("Cycles only"),
                SChoice("Minimum spanning tree"),
            ), correct_index=1),
            SQuestion("Adjacency-list space complexity:", 0, True, (
                SChoice("O(V²)"), SChoice("O(V + E)"),
                SChoice("O(E²)"), SChoice("O(V·E)"),
            ), correct_index=1),
            SQuestion("Counting connected components in an undirected graph is:", 0, True, (
                SChoice("O(V²)"),
                SChoice("O(V + E) with DFS/BFS"),
                SChoice("O(E log V)"),
                SChoice("O(E²)"),
            ), correct_index=1),
            SQuestion("Topological sort works on…", 0, True, (
                SChoice("Any graph"),
                SChoice("Directed acyclic graphs only"),
                SChoice("Trees only"),
                SChoice("Undirected graphs only"),
            ), correct_index=1),
        ),
    ),
    SurveyDef(
        key="quiz_dsa_dp",
        name="DSA — Dynamic Programming Quiz",
        description="5-question DP quiz.",
        type=3,
        questions=(
            SQuestion("DP applies when…", 0, True, (
                SChoice("Subproblems are independent"),
                SChoice("Subproblems overlap and have optimal substructure"),
                SChoice("There is no recursion"),
                SChoice("Brute force is fastest"),
            ), correct_index=1),
            SQuestion("Knapsack 0/1 has time complexity…", 0, True, (
                SChoice("O(n)"), SChoice("O(n·W)"),
                SChoice("O(2ⁿ)"), SChoice("O(n log W)"),
            ), correct_index=1),
            SQuestion("Top-down vs bottom-up DP:", 0, True, (
                SChoice("Top-down uses tabulation"),
                SChoice("Top-down uses recursion + memoization"),
                SChoice("Bottom-up uses recursion"),
                SChoice("They're the same"),
            ), correct_index=1),
            SQuestion("Longest Increasing Subsequence — best known time:", 0, True, (
                SChoice("O(n²)"),
                SChoice("O(n log n)"),
                SChoice("O(n)"),
                SChoice("O(2ⁿ)"),
            ), correct_index=1),
            SQuestion("Space-optimization in 1D DP often means…", 0, True, (
                SChoice("Storing only the last row(s)"),
                SChoice("Switching to recursion"),
                SChoice("Using a heap"),
                SChoice("Storing the whole table"),
            ), correct_index=0),
        ),
    ),

    # ---------------------------------------------------------------------
    # Additional Polls (type=2)
    # ---------------------------------------------------------------------
    SurveyDef(
        key="poll_difficulty_check",
        name="Class Difficulty Check",
        description="Anonymous one-tap check after the harder weeks.",
        type=2,
        questions=(
            SQuestion("How challenging was today's content?", 0, True, (
                SChoice("Too easy"), SChoice("Comfortable"),
                SChoice("Just right — stretch"), SChoice("Very challenging"),
                SChoice("Lost"),
            )),
        ),
    ),
    SurveyDef(
        key="poll_pair_up_vote",
        name="Pair-Up Project Vote",
        description="Vote on whether the next assignment should be solo or paired.",
        type=2,
        questions=(
            SQuestion("Solo or paired for the next project?", 0, True, (
                SChoice("Solo"), SChoice("Paired"),
                SChoice("Pair only if you want"),
            )),
        ),
    ),
    SurveyDef(
        key="poll_project_idea",
        name="Capstone Idea Reaction",
        description="Quick gut-check on a capstone idea Sarah floated in class.",
        type=2,
        questions=(
            SQuestion("Excitement level for this idea:", 0, True, (
                SChoice("Very excited"), SChoice("Curious"),
                SChoice("Neutral"), SChoice("Not for me"),
            )),
        ),
    ),
    SurveyDef(
        key="poll_break_vote",
        name="Mid-Class Break Vote",
        description="Take a 5-min break or push through?",
        type=2,
        questions=(
            SQuestion("Break or push through?", 0, True, (
                SChoice("5-min break"), SChoice("Push through"),
            )),
        ),
    ),

    # Trashed / abandoned drafts
    SurveyDef(
        key="trashed_old_template",
        name="[Draft] Old End-of-Cohort Template",
        description="Pre-2026 end-of-cohort feedback template — replaced by NPS-driven version.",
        type=4,
        in_trash=True,
        questions=(
            SQuestion("How was the cohort?", 0, True, _RATING_CHOICES),
        ),
    ),
    SurveyDef(
        key="trashed_typo_draft",
        name="FSWD-47 Wk 1 Feedbck",
        description="Duplicate with typo — superseded.",
        type=4,
        in_trash=True,
        questions=(
            SQuestion("Wk1 rating", 0, True, _RATING_CHOICES),
        ),
    ),
]
