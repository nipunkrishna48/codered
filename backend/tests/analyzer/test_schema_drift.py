import os
import subprocess
import sys

from app.analysis.export_schema import CONTRACT_DIR, export


def test_current_exports():
    assert export(CONTRACT_DIR, check=True)


def test_deterministic_generation_and_nonwriting_check(tmp_path):
    output = tmp_path / "contracts"
    assert not export(output, check=True)
    assert not output.exists()
    assert export(output, check=False)
    original = {p.name: p.read_bytes() for p in output.iterdir()}
    assert export(output, check=False)
    assert original == {p.name: p.read_bytes() for p in output.iterdir()}
    victim = output / "graph-schema.json"
    victim.write_text("{}")
    stamp = victim.stat().st_mtime_ns
    assert not export(output, check=True)
    assert victim.read_text() == "{}" and victim.stat().st_mtime_ns == stamp


def test_import_is_independent_of_application_and_filesystem_writes(tmp_path):
    # Fresh interpreter; block imports even when a dependency happens to be installed.
    script = """
import sys
def guard(event, args):
    if event == 'import' and args[0].split('.')[0] in {'fastapi','networkx','sqlite3'}:
        raise AssertionError(args[0])
    if event == 'import' and args[0] in {'app.config','app.database','app.main'}:
        raise AssertionError(args[0])
    if event in {'os.mkdir','sqlite3.connect','socket.connect'}:
        raise AssertionError(event)
    if event == 'open' and args[2] & 3:
        raise AssertionError('write on import')
sys.addaudithook(guard)
from app.analysis import contracts, export_schema, identity, source, validation
"""
    env = dict(os.environ, PYTHONPATH=str(CONTRACT_DIR.parent / "backend"))
    subprocess.run([sys.executable, "-B", "-c", script], env=env, cwd=tmp_path, check=True)
    assert list(tmp_path.iterdir()) == []
