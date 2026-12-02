# Tax Practitioner 30 — Symphony Tool Gym delivery

This delivery contains the selected T01–T30 tasks in the supplied STG reference
layout, one shared practice world, the runnable app/MCP sources, grading helpers,
validation evidence, and all saved Gemini and Sol runs for those tasks.

- `tasks/`: 30 task JSONs with the current complete instructions and October 27 v3
  rubrics, preserving criterion IDs, descriptions and weights.
- `worlds/` and `world_files_zipped/`: one shared world with complete original app
  databases, uploads, recording payloads and the original source evidence index.
- `mcp_servers/`: the eight original application servers and their local backends,
  plus filesystem authoring and grader-only evidence access. No private ECR access
  is needed to run these delivered sources.
- `graders/tax_practitioner/`: source-format artifact parsing, weighted aggregation
  and rubric-judging guidance. Semantic grading remains rubric-based.
- `benchmarking_traces/traces.zip`: 330 saved runs, with original agent traces,
  available hand-in files, grading results and source rubric versions.
- `validation/`: the actual static, source-integrity and runtime validation reports.
- `task_index.csv`, `benchmark_index.csv`, `manifest.json`, `CHECKSUMS.sha256`:
  stable T-label mapping, run provenance and exact delivery inventory.

## Benchmark versions

Every task has 3 GPT-6.1 Sol runs and 8 Gemini 3.8 Flash runs: 90 Sol + 240 Gemini.
Sol was graded on October 27 v3; Gemini was graded on October 21 regraded criteria.
The saved scores are preserved and version-labelled. They are not a controlled
comparison on identical rubrics. No new model rollout or regrading was performed.

The existing Sol-only Drive trace folder and task sheet are separate deliveries.
They were not changed by this STG export.

## Runtime

Use Python 3.13 on linux/amd64. The local validation used 8 CPUs and 24 GiB RAM;
allow 100 GiB disk for full restored databases, output files and grading caches.
The fixture reference timestamp is 2026-09-30T23:59:59Z, with the original session
personas and Outlook display timezone retained.

STG extracts the world zip at container root. App state is under
`/.apps_data/<server>` and workspace files under `/filesystem`; final hand-ins go
in `/filesystem/output`. The archive uses lossless compressed fixtures, with large
fixtures split into ordered parts to meet STG's archive/member limits. Populate
restores the exact original bytes. This reduces delivery size, not source evidence.

From each MCP project root, apply the registration JSON's `env` and run its
`setup_command`, `populate_command`, and `command`/`args`. Run `snapshot_hook` after
agent writes stop and before grading. Each task names the agent and grader servers
explicitly. Every named server resolves to a delivered project.

Use fresh state roots for new task attempts. Repeating populate within an existing
episode preserves the current live DB and already-populated assets. Snapshot hooks
checkpoint SQLite and record complete DB/upload hashes and table counts. The
grader can inspect initial and final state through `tp27_evidence`.

## Validation scope

The reports cover clean dependency setup, repeated setup/populate, original fixture
restoration and hashes, archive CRC/size/path checks, all ten MCP catalogs, all 404
original app tools, representative source reads for every selected task, actual
MCP writes, DOCX/XLSX formula parsing, initial/final evidence separation and protected
harness endpoints. Runtime tools were exercised with network access disabled.

These are local integration checks. STG ingestion and new Gemini/Sol/Grok model
benchmarks were not run as part of this delivery.
