"""STG lifecycle for the original app backend and its original HTTP MCP client."""
from __future__ import annotations
import argparse
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
import urllib.request
import yaml
import io
import tarfile

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / 'stg_app.json').read_text())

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
        for f in self.parts:
            f.close()
        super().close()

def paths():
    state = Path(os.environ['STATE_LOCATION']).resolve()
    fs = Path(os.environ['APP_FS_ROOT']).resolve()
    state.mkdir(parents=True, exist_ok=True)
    fs.mkdir(parents=True, exist_ok=True)
    (fs / 'output').mkdir(exist_ok=True)
    return state, fs

def digest(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()

def populate():
    state, fs = paths()
    manifest = json.loads((state / 'seed_manifest.json').read_text())
    archive = state / manifest.get('seed_file', 'seed.sqlite.gz')
    parts = [state / n for n in manifest.get('seed_parts', [archive.name])]
    if not all(p.is_file() for p in parts):
        raise FileNotFoundError(f'Missing delivered seed for {SPEC["slug"]}')
    db = state / 'data.db'
    # Repeating populate must preserve an existing episode, never reset it.
    if not db.exists():
        tmp = state / 'data.db.initializing'
        try:
            if manifest.get('seed_compression') == 'zstd' or archive.suffix == '.zst':
                import zstandard
                reader = zstandard.ZstdDecompressor(max_window_size=1024**3).stream_reader(io.BufferedReader(JoinedParts(parts)))
            else:
                reader = gzip.open(archive, 'rb')
            with reader as src, tmp.open('wb') as dst:
                shutil.copyfileobj(src, dst, 8 * 1024 * 1024)
            if digest(tmp) != manifest['database_sha256']:
                raise RuntimeError('Seed database checksum mismatch')
            tmp.replace(db)
        finally:
            tmp.unlink(missing_ok=True)
    (state / 'uploads').mkdir(exist_ok=True)
    assets = state / 'assets.tar.zst'
    marker = state / '.assets_populated'
    if assets.is_file() and not marker.exists():
        import zstandard
        with assets.open('rb') as raw, zstandard.ZstdDecompressor(max_window_size=1024**3).stream_reader(raw) as source:
            with tarfile.open(fileobj=source, mode='r|') as archive:
                for member in archive:
                    if not member.isfile() or member.issym() or member.islnk() or member.name.startswith('/') or '..' in Path(member.name).parts:
                        raise ValueError('Unsafe asset fixture member')
                    archive.extract(member, path=state, filter='data')
        assets_manifest = json.loads((state / 'assets_manifest.json').read_text())
        for item in assets_manifest['files']:
            if digest(state / item['path']) != item['sha256']:
                raise RuntimeError('Restored asset checksum mismatch')
        marker.write_text(assets_manifest['sha256'] + '\n')
    # The original app's secondary storage helpers resolve backend/data and
    # backend/uploads. Both are redirected to the configured episode state.
    for name, target in [('data', state), ('uploads', state / 'uploads')]:
        link = ROOT / 'backend' / name
        if link.is_symlink():
            if link.resolve() != target:
                link.unlink()
            else:
                continue
        if link.exists():
            raise RuntimeError(f'Unexpected source-tree runtime state: {link}')
        link.symlink_to(target, target_is_directory=True)
    print(json.dumps({'app': SPEC['slug'], 'populated': True, 'database': str(db)}))

def snapshot():
    state, fs = paths()
    db = state / 'data.db'
    if not db.is_file():
        raise FileNotFoundError(db)
    with sqlite3.connect(db, timeout=60) as c:
        busy, _, _ = c.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
        if busy:
            raise RuntimeError('SQLite snapshot is busy; retry after writes stop')
        tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        counts = {n: c.execute('SELECT count(*) FROM "' + n.replace('"','""') + '"').fetchone()[0] for n in tables}
    uploads = []
    for p in sorted((state / 'uploads').rglob('*')):
        if p.is_file():
            uploads.append({'path': str(p.relative_to(state)), 'bytes': p.stat().st_size, 'sha256': digest(p)})
    result = {'app': SPEC['slug'], 'database': 'data.db', 'database_sha256': digest(db),
        'database_bytes': db.stat().st_size, 'table_counts': counts, 'uploads': uploads,
        'baseline': json.loads((state / 'seed_manifest.json').read_text()).get('seed_file', 'seed.sqlite.gz'), 'status': 'ok'}
    (state / 'snapshot.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'app': SPEC['slug'], 'snapshot': 'ok', 'tables': len(counts)}))

def serve():
    state, fs = paths()
    if not (state / 'data.db').is_file():
        raise FileNotFoundError('populate_command must run before launch')
    env = os.environ.copy()
    backend_port = int(os.environ['BACKEND_PORT'])
    env.update(RL_ENV_DATABASE_PATH=str(state / 'data.db'), RL_ENV_UPLOAD_DIR=str(state / 'uploads'),
        RL_ENV_CURRENT_DATE=os.environ.get('RL_ENV_CURRENT_DATE', '2026-09-30T23:59:59Z'),
        RL_ENV_CONFIG_PATH=str(state / 'runtime-config.yaml'), RUNTIME_CONFIG_PATH=str(state / 'runtime-config.yaml'),
        RL_ENV_BASIC_AUTH_ENABLED='true', ALEMBIC_RUNNING='1', PYTHONDONTWRITEBYTECODE='1')
    env.update({k: str(v) for k, v in SPEC.get('backend_env', {}).items()
                if k not in ['RL_ENV_CONFIG_PATH', 'RUNTIME_CONFIG_PATH']})
    # Ephemeral harness authentication; no account credentials are delivered.
    auth = base64.b64encode(b'stg:' + os.urandom(32).hex().encode()).decode()
    config = yaml.safe_load((ROOT / 'config.template.yaml').read_text()) or {}
    config.setdefault('basic_auth', {})['keys'] = [auth]
    config['basic_auth']['enabled'] = True
    (state / 'runtime-config.yaml').write_text(yaml.safe_dump(config, sort_keys=False))
    env.pop('AUTH_KEY', None)
    env.pop('RL_ENV_AUTH_KEY', None)
    env['RL_ENV_AUTH_KEYS'] = json.dumps([auth])
    env['PYTHONPATH'] = str(ROOT / 'backend')
    backend = subprocess.Popen([str(ROOT / 'backend/.venv/bin/python'), '-m', 'uvicorn',
        'app.main:app', '--host', '127.0.0.1', '--port', str(backend_port)], cwd=ROOT / 'backend', env=env,
        stdout=sys.stderr)
    processes = [backend]
    def stop(*args):
        for p in reversed(processes):
            if p.poll() is None:
                p.terminate()
        for p in reversed(processes):
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.kill()
    signal.signal(signal.SIGTERM, lambda *a: (stop(), sys.exit(0)))
    signal.signal(signal.SIGINT, lambda *a: (stop(), sys.exit(0)))
    try:
        for _ in range(180):
            if backend.poll() is not None:
                raise RuntimeError(f'Backend exited with code {backend.returncode}')
            ready = False
            for endpoint in ['/health', '/api/health']:
                try:
                    with urllib.request.urlopen(f'http://127.0.0.1:{backend_port}' + endpoint, timeout=2) as r:
                        if r.status == 200:
                            ready = True
                            break
                except OSError:
                    pass
            if ready:
                break
            time.sleep(0.5)
        else:
            raise TimeoutError('Backend readiness timed out')
        env = {k: v for k,v in env.items() if not k.startswith(('AWS_', 'RL_ENV_AUTH_', 'AUTH_'))}
        env['RL_BACKEND_URL'] = f'http://127.0.0.1:{backend_port}'
        env['APP_CONFIG_PATH'] = str(state / 'unused-app.config')
        env['MCP_TOOL_PROFILE'] = 'tasks'
        env['PYTHONPATH'] = str(ROOT) if SPEC['slug'] == 'word' else str(ROOT / 'src')
        env['MCP_HOST'] = '0.0.0.0'
        env['MCP_PORT'] = os.environ['MCP_PORT']
        transport = os.environ['MCP_TRANSPORT']
        transport = 'streamable-http' if transport == 'http' else transport
        env['MCP_TRANSPORT'] = transport
        argv = [x.replace('{port}', env['MCP_PORT']) for x in SPEC['argv']]
        if '--transport' in argv:
            argv[argv.index('--transport') + 1] = transport
        if '--host' in argv:
            argv[argv.index('--host') + 1] = '0.0.0.0'
        mcp = subprocess.Popen([sys.executable, *argv], cwd=ROOT, env=env)
        processes.append(mcp)
        while all(p.poll() is None for p in processes):
            time.sleep(0.25)
        failed = next(p for p in processes if p.poll() is not None)
        raise RuntimeError(f'App/MCP process exited with code {failed.returncode}')
    finally:
        stop()

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['populate', 'snapshot', 'serve'])
    globals()[parser.parse_args().command]()
