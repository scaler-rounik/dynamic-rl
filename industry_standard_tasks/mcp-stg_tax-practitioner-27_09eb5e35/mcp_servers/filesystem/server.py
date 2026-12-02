"""File authoring tools corresponding to the source benchmark's terminal workspace."""
from pathlib import Path
import os
import subprocess
import sys
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.utilities.types import Image

ROOT = Path(os.environ['APP_FS_ROOT']).resolve()
STATE = Path(os.environ['STATE_LOCATION']).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
STATE.mkdir(parents=True, exist_ok=True)
(ROOT / 'output').mkdir(exist_ok=True)
mcp = FastMCP('filesystem', host='0.0.0.0', port=int(os.environ['MCP_PORT']))

def path(name):
    p = (ROOT / name).resolve()
    if not p.is_relative_to(ROOT):
        raise ValueError('Path must remain inside APP_FS_ROOT')
    return p

@mcp.tool()
def list_files(directory: str = '.') -> list[dict]:
    """List files in the workspace. The task's requested output folder is output/."""
    return [{'name': p.name, 'directory': p.is_dir(), 'bytes': p.stat().st_size}
            for p in sorted(path(directory).iterdir())]

@mcp.tool()
def read_file(filename: str, offset: int = 0, max_characters: int = 30000) -> str:
    """Read UTF-8 text from a workspace file. Use run_python to inspect DOCX/XLSX/PDF."""
    if offset < 0 or not 1 <= max_characters <= 100000:
        raise ValueError('Invalid text range')
    return path(filename).read_text()[offset:offset + max_characters]

@mcp.tool()
def write_file(filename: str, content: str) -> dict:
    """Write a UTF-8 workspace file. Final deliverables belong under output/."""
    p = path(filename)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
    return {'path': str(p.relative_to(ROOT)), 'bytes': p.stat().st_size}

@mcp.tool()
def run_python(code: str, timeout_seconds: int = 120) -> dict:
    """Run Python in the shared workspace to create and inspect deliverables.

    python-docx, openpyxl, pypdf and Pillow are installed. Save finished files in
    output/. Application work uses the eight application MCP namespaces. The
    subprocess receives no provider or cloud credentials. The STG container is
    responsible for network isolation, as for its other tools.
    """
    if not 1 <= timeout_seconds <= 300:
        raise ValueError('timeout_seconds must be 1..300')
    env = {k: v for k, v in os.environ.items() if not any(s in k.upper()
           for s in ['SECRET', 'TOKEN', 'PASSWORD', 'ACCESS_KEY', 'API_KEY', 'AUTH_'])}
    env.update(HOME=str(ROOT), PYTHONDONTWRITEBYTECODE='1')
    def unprivileged():
        if os.geteuid() == 0:
            os.setgroups([])
            os.setgid(65534)
            os.setuid(65534)
    if os.geteuid() == 0:
        ROOT.chmod(0o777)
        (ROOT / 'output').chmod(0o777)
    try:
        r = subprocess.run([sys.executable, '-c', code], cwd=ROOT, env=env,
            capture_output=True, text=True, timeout=timeout_seconds,
            preexec_fn=unprivileged)
        return {'exit_code': r.returncode, 'stdout': r.stdout[-60000:], 'stderr': r.stderr[-30000:]}
    except subprocess.TimeoutExpired as e:
        return {'error': 'Python execution timed out', 'timeout_seconds': timeout_seconds}

@mcp.tool()
def view_image(filename: str) -> Image:
    """Inspect a workspace image, including a document page rendered with Python."""
    return Image(path=str(path(filename)))

if __name__ == '__main__':
    transport = os.environ['MCP_TRANSPORT']
    mcp.run(transport='streamable-http' if transport == 'http' else transport)
