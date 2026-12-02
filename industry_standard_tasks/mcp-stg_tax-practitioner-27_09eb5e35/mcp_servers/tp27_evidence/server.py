"""Grader-only access to original initial state, committed final state and outputs."""
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import io
from mcp.server.fastmcp import FastMCP
from source_parse_deliverables import _docx as parse_docx, _xlsx as parse_xlsx

STATE = Path(os.environ['STATE_LOCATION']).resolve()
APPS = Path(os.environ['APP_STATES_ROOT']).resolve()
FS = Path(os.environ['APP_FS_ROOT']).resolve()
STATE.mkdir(parents=True, exist_ok=True)
SERVICES = ['quickbooks', 'taxjar', 'excel', 'whatsapp', 'zoom', 'word', 'acrobat', 'outlook']
mcp = FastMCP('tp27_evidence', host='0.0.0.0', port=int(os.environ['MCP_PORT']))

class JoinedParts(io.RawIOBase):
    def __init__(self, paths):
        self.parts = [p.open('rb') for p in paths]
        self.index = 0
    def readable(self):
        return True
    def readinto(self, buffer):
        while self.index < len(self.parts):
            data = self.parts[self.index].read(len(buffer))
            if data:
                memoryview(buffer)[:len(data)] = data
                return len(data)
            self.index += 1
        return 0
    def close(self):
        for p in self.parts:
            p.close()
        super().close()

def dbpath(app, version):
    if app == 'evidence_index':
        if version not in ['initial', 'final']:
            raise ValueError('Invalid evidence index version')
        manifest = json.loads((STATE / 'index_manifest.json').read_text())
        p = STATE / 'evidence_index.sqlite'
        if not p.exists():
            import zstandard
            tmp = p.with_suffix('.initializing')
            h = hashlib.sha256()
            try:
                with (STATE / manifest['seed_file']).open('rb') as raw, zstandard.ZstdDecompressor(max_window_size=1024**3).stream_reader(raw) as source, tmp.open('wb') as target:
                    while block := source.read(8 * 1024 * 1024):
                        h.update(block)
                        target.write(block)
                if h.hexdigest() != manifest['database_sha256']:
                    raise RuntimeError('Source evidence index checksum mismatch')
                tmp.replace(p)
            finally:
                tmp.unlink(missing_ok=True)
        return p
    if app not in SERVICES:
        raise ValueError('Unknown application')
    state = APPS / app
    if version == 'final':
        p = state / 'data.db'
        if not p.is_file():
            raise FileNotFoundError('Application has not been populated')
        return p
    if version != 'initial':
        raise ValueError('version must be initial or final')
    p = STATE / (app + '.initial.sqlite')
    if not p.exists():
        h = hashlib.sha256()
        tmp = p.with_suffix('.initializing')
        try:
            metadata = json.loads((state / 'seed_manifest.json').read_text())
            archive = state / metadata.get('seed_file', 'seed.sqlite.gz')
            if metadata.get('seed_compression') == 'zstd' or archive.suffix == '.zst':
                import zstandard
                parts = [state / n for n in metadata.get('seed_parts', [archive.name])]
                reader = zstandard.ZstdDecompressor(max_window_size=1024**3).stream_reader(io.BufferedReader(JoinedParts(parts)))
            else:
                reader = gzip.open(archive, 'rb')
            with reader as source, tmp.open('wb') as target:
                while block := source.read(8 * 1024 * 1024):
                    h.update(block)
                    target.write(block)
            if h.hexdigest() != metadata['database_sha256']:
                raise RuntimeError('Initial evidence checksum mismatch')
            tmp.replace(p)
        finally:
            tmp.unlink(missing_ok=True)
    return p

@mcp.tool()
def database_schema(app: str, version: str = 'initial') -> list[dict]:
    """Return an app's SQLite schema, or app='evidence_index' for the original source index."""
    p = dbpath(app, version)
    with sqlite3.connect(f'file:{p}?mode=ro', uri=True) as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master WHERE type IN ('table','index','trigger') ORDER BY type,name")]

@mcp.tool()
def query_database(app: str, sql: str, version: str = 'initial', max_rows: int = 200) -> dict:
    """Run a read-only SELECT against initial source evidence or final committed state.

    Use app='evidence_index' for the source records IDs cited in task rubrics.
    Use parameter-free SQL, preserve the cited source IDs, and paginate with LIMIT /
    OFFSET. Large attachment fields can be chunked with substr(). The first initial
    query for an app restores its exact compressed baseline into the grader cache.
    """
    if not 1 <= max_rows <= 2000:
        raise ValueError('max_rows must be 1..2000')
    p = dbpath(app, version)
    with sqlite3.connect(f'file:{p}?mode=ro', uri=True, timeout=60) as c:
        c.execute('PRAGMA query_only=ON')
        deny = {sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA,
                sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE,
                sqlite3.SQLITE_CREATE_TABLE, sqlite3.SQLITE_DROP_TABLE,
                sqlite3.SQLITE_CREATE_INDEX, sqlite3.SQLITE_DROP_INDEX}
        c.set_authorizer(lambda action, *args: sqlite3.SQLITE_DENY if action in deny else sqlite3.SQLITE_OK)
        cur = c.execute(sql)
        columns = [d[0] for d in cur.description]
        rows = cur.fetchmany(max_rows + 1)
        def value(x):
            if isinstance(x, bytes):
                return {'base64': base64.b64encode(x).decode()}
            return x
        result = {'app': app, 'version': version, 'columns': columns,
            'rows': [[value(x) for x in r] for r in rows[:max_rows]], 'more_rows': len(rows) > max_rows}
        if len(json.dumps(result)) > 2_000_000:
            raise ValueError('Query result exceeds 2 MB; select fewer columns or chunk large fields')
        return result

@mcp.tool()
def list_deliverables() -> list[dict]:
    """List all hand-in files under the shared workspace's output folder."""
    root = FS / 'output'
    return [{'path': str(p.relative_to(FS)), 'bytes': p.stat().st_size}
            for p in sorted(root.rglob('*')) if p.is_file()]

@mcp.tool()
def inspect_deliverable(filename: str) -> dict:
    """Inspect a hand-in using the original benchmark DOCX/XLSX parser, including formulas.

    Returned DOCX text/paragraphs and XLSX sheet_order/sheets match the source grading
    representation. This is evidence extraction, not a semantic pass/fail verdict.
    """
    p = (FS / filename).resolve()
    if not p.is_relative_to((FS / 'output').resolve()):
        raise ValueError('Deliverable must be under output/')
    if p.suffix.lower() == '.docx':
        return parse_docx(p)
    if p.suffix.lower() == '.xlsx':
        return parse_xlsx(p)
    if p.suffix.lower() == '.pdf':
        from pypdf import PdfReader
        return {'type': 'pdf', 'text': '\n'.join(page.extract_text() or '' for page in PdfReader(p).pages)}
    return {'type': p.suffix, 'text': p.read_text()}

if __name__ == '__main__':
    transport = os.environ['MCP_TRANSPORT']
    mcp.run(transport='streamable-http' if transport == 'http' else transport)
