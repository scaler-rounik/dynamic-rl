# Backend Template

This FastAPI backend exposes application APIs, `/api/state` snapshot endpoints, and services consumed by the MCP server. Key features:

- SQLite database located at `backend/data/data.db`
- SQLAlchemy ORM with a single `dummy_rl_env_mock_table` for snapshot storage
- `/api/state` GET/POST endpoints (hidden from the public schema) for snapshot import/export
- `scripts/generate_state_schema.py` helper to keep frontend/MCP schemas in sync

## Running Locally

```bash
./build.sh
cp .env.example .env  # customize credentials if desired
./run.sh
```

`scripts/generate_state_schema.py` outputs `app/state_schema.json` for sharing with the frontend and MCP clients.
