# Tax Practitioner grading helpers

The current task JSONs carry the complete October 27 v3 binary rubrics and their
original weights. Their semantic requirements are evaluated by STG's rubric judge.
There is no replacement deterministic semantic grader and no external model call
inside this helper package.

`aggregation.aggregate_verdicts(task, verdicts)` validates a complete set of binary
criterion verdicts with rationale and evidence, then computes the original weighted
mean. It raises on missing, duplicate, unknown or malformed verdicts. A missing
evidence source or a judge exception must be treated as a grading error, not a zero.
Its `passed` field means every supplied binary criterion passed; no new task-level
pass threshold is imposed on historical benchmark scores.

`source_parse_deliverables.py` is the original benchmark DOCX/XLSX parser. The
grader-only `tp27_evidence` server exposes it through `inspect_deliverable`, alongside
read-only initial/final database queries and the original evidence index. Query
`app="evidence_index"` for rubric references to `records.id`. Query an app by its
server name for original business records, cells, messages and attachments.

Inspect the actual hand-in under `/filesystem/output`, including workbook formulas,
periods, evidence locators and document content. Preserve the source IDs and grading
requirements. Do not infer a semantic pass solely from file existence. The exact
criteria live in `tasks/*.json`; the optional benchmark trace archive also retains
both historical rubric versions for reproducing saved scores.

All 330 saved benchmark rewards were checked against their own original criterion
weights and verdicts. Gemini used the October 21 regraded rubric; Sol used October
27 v3. Their scores must remain associated with those versions.
