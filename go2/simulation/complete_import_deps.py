"""Install only the locked dependency closure needed by simulation imports."""
from pathlib import Path
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
packages = tomllib.loads((ROOT / 'upstream/uv.lock').read_text())['package']
by_name = {}
for package in packages:
    if 'registry' in package['source']:
        by_name.setdefault(package['name'], []).append(package)
selected = {}

def visit(name):
    if name in selected:
        return
    options = by_name[name]
    if len(options) != 1:
        raise ValueError(f'Ambiguous locked dependency: {name}')
    package = options[0]
    selected[name] = package['version']
    for dep in package.get('dependencies', []):
        # These import roots have no platform-dependent dependency edges.
        if 'marker' not in dep:
            visit(dep['name'])

for name in ['aiortc', 'pycryptodome', 'curl-cffi', 'wasmtime', 'sounddevice', 'lz4']:
    visit(name)
requirements = [f'{name}=={version}' for name, version in sorted(selected.items())]
print('\n'.join(requirements), flush=True)
subprocess.run(['uv', 'pip', 'install', '--python', sys.executable, '--no-deps', *requirements], check=True)
