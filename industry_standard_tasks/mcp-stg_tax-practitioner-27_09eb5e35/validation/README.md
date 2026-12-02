# Validation evidence

All reports describe actual local checks for this delivery. Runtime validation used
a clean `python:3.13-slim-trixie`-based container, 8 CPUs and 24 GiB RAM. Tool-serving
checks ran after disconnecting the container's external network.

The reports cover 30 task/prompt/rubric mappings, all 330 historical grades and trace
file hashes, exact initial DB restoration, all source SQLite integrity checks, STG
archive limits and CRC, public bounded dependencies, clean/repeated setup, fresh
relocated restores, repeated populate and snapshots. Runtime discovery found the
original 404 app tools, plus five workspace tools and four grader-only tools.
Source reads were replayed for all 30 tasks. Actual file creation, original DOCX/XLSX
parsing, MCP mutation, initial/final separation, source index IDs and private harness
endpoints were checked. Synthetic control artifacts were created only in disposable
validation state, never in the delivered world.

`runtime_probe.py` and `task_probe_cases.json` record the concrete integration
probes. The probe's `/srv/stg` paths refer to the documented disposable validation
mount; registration JSONs use the configurable STG roots. No credentials, model
calls or provider keys are needed to reproduce tool-serving checks after setup.

The historical Gemini and Sol rewards were checked against their own rubric
versions; this export did not regrade or rerun models. STG-service ingestion and a
new model benchmark are outside these local integration checks.
