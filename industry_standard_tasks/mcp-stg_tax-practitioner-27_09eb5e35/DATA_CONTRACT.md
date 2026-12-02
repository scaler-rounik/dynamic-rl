# Tax Practitioner fixture data contract

The world is the complete original Tax Practitioner 27 application seed pinned by
the ECR digest recorded in world metadata. Business record IDs, document IDs,
worksheet/cell IDs, mailbox message/attachment IDs and the original evidence-index
IDs retain their original meanings. No source content was rewritten to change task
difficulty or model performance.

The original eight app backends and MCP `tasks` profiles are delivered together.
The reference timestamp and acting personas come from the pinned combined-app
configuration. The original Outlook display timezone is Asia/Kolkata. Existing
application clock behavior is retained; no new system-time rule is imposed.

Each app manifest records its exact source DB hash, byte size, schema and row
counts. All eight source SQLite integrity checks passed. The grader evidence index
contains 7,540,338 original records and has source SHA-256
`7e24c18920ab57507c3579551782295273ea9aba1cbc2577ce98c92bdc21d193`.

Compressed fixtures are transport storage. Populate recreates the exact original
database bytes. Acrobat's 1,959 original upload payloads are restored from a solid
compressed archive and verified individually. Other app uploads and Zoom recording
payloads are retained. No Outlook attachment bytes were replaced by hash markers.

Agent files live in `/filesystem`, with finished hand-ins under `output/`. App and
grader state stay under their configured `STATE_LOCATION` directories. The Python
workspace tool runs its child under an unprivileged account in the default root-run
container; harness SQL/state/schema endpoints require per-episode authentication.

The current task definitions use October 27 v3 rubrics. The supplementary saved
Gemini scores belong to October 21 regraded rubrics, retained in the trace archive.
The supplementary Sol scores belong to the current v3 rubrics. No cross-version
score was relabelled or recalculated as a new benchmark result.

Provenance and license notes are in world metadata. This format conversion does not
assert a new license grant or change upstream ownership/terms.
