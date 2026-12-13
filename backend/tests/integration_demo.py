"""Runtime-only end-to-end demonstration. All state belongs to a temporary directory."""

import asyncio
import io
import json
import os
import resource
import sys
import tempfile
import time
import zipfile
from collections import Counter
from pathlib import Path


def corpus():
    fixture = Path(__file__).parent / "fixtures/analyzer/resolution"
    files = {p.relative_to(fixture).as_posix(): p.read_bytes() for p in fixture.rglob("*") if p.is_file()}
    files.update({
        "entry.py": b"from pkg.main import via_api\n\ndef main():\n    via_api()\n",
        "pyproject.toml": b'[project]\nname="demo"\ndependencies=["fastapi"]\n',
        "ui/package.json": b'{"name":"web","dependencies":{"react":"18","vite":"5"}}',
        "ignored/package.json": b'{"name":"ignored","dependencies":{"vue":"3"}}',
        ".gitignore": b"ignored/\n",
        "broken.py": b"def broken(:\n    pass\n",
        "native.rs": b"fn leaf() {}\n",
    })
    return files


async def demonstrate(data: Path) -> dict:
    import httpx
    from app.analysis.contracts import AnalysisBundle
    from app.analysis.validation import validate_artifact
    from app.main import app, on_startup
    from app.models.schemas import AnalysisSummary, ExecutionFlowResponse, GraphData, ImpactReport

    on_startup()
    inputs = corpus()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        for name, content in inputs.items():
            z.writestr("demo/" + name, content)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        started = time.perf_counter()
        response = await client.post("/api/projects/upload", files={"file": ("demo.zip", archive.getvalue())})
        response.raise_for_status()
        elapsed = time.perf_counter() - started
        project = response.json()
        assert project["status"] == "completed"
        root = data / "repos" / project["id"]
        prefix = "/api/projects/" + project["id"]

        async def get(view, **params):
            response = await client.get(f"{prefix}/{view}", params=params)
            response.raise_for_status()
            return response.json()

        summary = await get("analysis")
        AnalysisSummary.model_validate(summary)
        assert summary["engine"] == "unified-i1" and summary["analysis_status"] == "partial"
        bundle = AnalysisBundle.model_validate(await get("analysis-bundle"))
        validate_artifact(bundle, {f.path: inputs[f.path] for f in bundle.files})
        intelligence = await get("intelligence")
        assert bundle.snapshotId == intelligence["sourceSnapshotId"] == summary["source_snapshot_id"]
        assert {m["name"] for m in intelligence["frameworks"]} == {"python-web", "node-frontend"}
        assert {m["file"] for m in intelligence["manifests"]} == {"ui/package.json", "pyproject.toml"}
        graph = GraphData.model_validate(await get("graph"))
        for view in ["dependencies", "call-graph"]:
            subgraph = GraphData.model_validate(await get(view))
            ids = {n.id for n in subgraph.nodes}
            assert all(e.source in ids and e.target in ids for e in subgraph.edges)
        canonical = {e.id: e for e in bundle.edges}
        languages = {n.id: n.language for n in bundle.nodes}
        assert all(languages[e.sourceId] == languages[e.targetId] for e in bundle.edges if e.type == "CALLS")
        for edge in graph.edges:
            if edge.id in canonical:
                e = canonical[edge.id]
                assert (e.sourceId, e.targetId, e.status) == (edge.source, edge.target, "resolved")
            else:
                assert all(canonical[key].status == "resolved" for key in intelligence["dependencyOrigins"][edge.id])
        assert any(e.source == e.target and e.type == "CALLS" for e in graph.edges)
        assert len({n.id for n in graph.nodes if n.name == "emit" and n.language == "Java"}) >= 2
        assert any(e.status == "unresolved" and len(e.attrs.candidateIds) > 1 for e in bundle.edges)
        assert {f.parseStatus for f in bundle.files} >= {"partial", "unsupported", "parsed"}

        nodes = {n.qualifiedName: n.id for n in bundle.nodes if n.type == "FUNCTION"
                 and n.qualifiedName in {"entry.main", "main.via_api", "lib.finish"}}
        start, bridge, leaf = (nodes[n] for n in ("entry.main", "main.via_api", "lib.finish"))
        trace = await get("traversal", node_id=start)
        assert [n["id"] for n in trace] == [bridge, leaf]
        reachable = await get("workflow", node_id=start)
        assert set(reachable["reachable_function_ids"]) == {bridge, leaf}
        assert reachable["maximum_discovered_depth"] == 2
        flows = ExecutionFlowResponse.model_validate(await get("execution-flow"))
        workflow = next(f for f in flows.entry_points if f.entry_id == start)
        assert workflow.steps[0].children[0].children[0].node_id == leaf
        impact = ImpactReport.model_validate(await get("impact", node_id=leaf))
        assert any(i.node_id == bridge and i.distance == 1 for i in impact.direct_impacts)
        assert any(i.path == [leaf, bridge, start] and i.distance == 2 for i in impact.indirect_impacts)
        assert (await get("search", q="via_api"))[0]["node"]["id"] == bridge
        edge = next(e for e in bundle.edges if e.sourceId == bridge and e.targetId == leaf and e.type == "CALLS")
        assert edge.attrs.extensions["supportingSiteIds"]
        evidence = {}
        for ref in edge.evidence:
            content = (await get("files/content", file_path=ref.file))["content"].encode()
            assert content == inputs[ref.file]
            evidence[ref.file] = content[ref.startByte:ref.endByte].decode()
        assert evidence["pkg/main.py"] == "exported()"
        assert (await client.get(f"{prefix}/files/content", params={"file_path": "ignored/package.json"})).status_code == 404
        assert {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()} == inputs
        (root / "pkg/main.py").write_bytes(b"# changed after analysis\n")
        assert (await client.get(f"{prefix}/files/content", params={"file_path": "pkg/main.py"})).status_code == 409
        assert (await get("analysis-bundle"))["snapshotId"] == bundle.snapshotId
        return {"languages": bundle.languages, "sourceFiles": len(bundle.files), "displayFiles": summary["total_files"],
                "definitions": dict(Counter(n.type for n in bundle.nodes)), "facts": dict(Counter(f.kind for f in bundle.facts)),
                "relationships": dict(Counter(f"{e.type}/{e.status}" for e in bundle.edges)),
                "frameworks": intelligence["frameworks"], "projectedGraph": [len(graph.nodes), len(graph.edges)],
                "workflow": ["entry.main", "main.via_api", "lib.finish"], "impactDistanceToEntry": 2,
                "evidence": evidence, "uploadSeconds": round(elapsed, 3),
                "peakProcessMiB": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss /
                                        (1024**2 if sys.platform == "darwin" else 1024), 1)}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        data = Path(directory).resolve()
        os.environ["CODERED_DATA_DIR"] = str(data)
        print(json.dumps(asyncio.run(demonstrate(data)), indent=2))
