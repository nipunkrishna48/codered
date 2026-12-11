"""Tests for the read-only project intelligence module.

Run from the backend directory:
    python -m unittest tests.test_project_intelligence -v

Or run the complete suite:
    python -m unittest discover -s tests -p "test*.py" -v
"""

import json
import tempfile
import unittest
from pathlib import Path

from project_intelligence.frameworks.base import FrameworkMatch, FrameworkRegistry
from project_intelligence.frameworks.detectors import (
    NodeFrontendAdapter,
    PythonWebAdapter,
)
from project_intelligence.manifests.scanner import scan_manifests
from project_intelligence.services.pipeline import run_read_only_intelligence
from project_intelligence.services.workspace_guard import (
    read_safe_text,
    resolve_safe_path,
)


class WorkspaceGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "safe.txt").write_text("hello", encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_resolves_file_inside_workspace(self):
        result = resolve_safe_path(self.root, "safe.txt")
        self.assertEqual(result, (self.root / "safe.txt").resolve())

    def test_rejects_path_traversal(self):
        with self.assertRaises(PermissionError):
            resolve_safe_path(self.root, "../outside.txt")

    def test_blocks_sensitive_filename(self):
        with self.assertRaises(PermissionError):
            resolve_safe_path(self.root, ".env")

    def test_blocks_sensitive_extension(self):
        with self.assertRaises(PermissionError):
            resolve_safe_path(self.root, "private.pem")

    def test_reads_safe_text(self):
        self.assertEqual(read_safe_text(self.root, "safe.txt"), "hello")

    def test_rejects_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            read_safe_text(self.root, "missing.txt")

    def test_rejects_file_over_size_limit(self):
        (self.root / "large.txt").write_text("123456", encoding="utf-8")
        with self.assertRaises(ValueError):
            read_safe_text(self.root, "large.txt", max_bytes=5)


class ManifestScannerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_scans_package_json_and_extracts_name(self):
        package = self.root / "package.json"
        package.write_text(
            json.dumps({"name": "sample-frontend", "dependencies": {"react": "^18"}}),
            encoding="utf-8",
        )

        findings = scan_manifests(self.root)

        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["file"], "package.json")
        self.assertEqual(findings[0]["kind"], "package.json")
        self.assertEqual(findings[0]["name"], "sample-frontend")

    def test_scans_pyproject_toml_and_extracts_name(self):
        (self.root / "pyproject.toml").write_text(
            '[project]\nname = "sample-backend"\ndependencies = ["fastapi"]\n',
            encoding="utf-8",
        )

        findings = scan_manifests(self.root)

        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["name"], "sample-backend")

    def test_scans_pom_xml_and_extracts_artifact_id(self):
        (self.root / "pom.xml").write_text(
            '<project xmlns="http://maven.apache.org/POM/4.0.0">'
            "<modelVersion>4.0.0</modelVersion>"
            "<artifactId>sample-service</artifactId>"
            "</project>",
            encoding="utf-8",
        )

        findings = scan_manifests(self.root)

        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["name"], "sample-service")

    def test_ignores_node_modules(self):
        ignored = self.root / "node_modules" / "example"
        ignored.mkdir(parents=True)
        (ignored / "package.json").write_text(
            '{"name": "should-not-be-found"}', encoding="utf-8"
        )

        findings = scan_manifests(self.root)

        self.assertEqual(findings, [])


class FrameworkDetectorTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_detects_react_and_vite_from_package_json(self):
        package = self.root / "package.json"
        package.write_text(
            json.dumps(
                {
                    "name": "frontend",
                    "dependencies": {"react": "^18.0.0"},
                    "devDependencies": {"vite": "^5.0.0"},
                }
            ),
            encoding="utf-8",
        )
        manifests = scan_manifests(self.root)

        match = NodeFrontendAdapter().detect(self.root, manifests)

        self.assertIsNotNone(match)
        self.assertEqual(match.name, "node-frontend")
        self.assertEqual(match.category, "frontend")
        self.assertEqual(
            match.evidence,
            ["package.json: react", "package.json: vite"],
        )

    def test_returns_none_when_no_node_framework_is_found(self):
        package = self.root / "package.json"
        package.write_text(
            json.dumps({"name": "plain-package", "dependencies": {"lodash": "^4"}}),
            encoding="utf-8",
        )
        manifests = scan_manifests(self.root)

        self.assertIsNone(NodeFrontendAdapter().detect(self.root, manifests))

    def test_detects_fastapi_from_pyproject(self):
        (self.root / "pyproject.toml").write_text(
            '[project]\nname = "api"\ndependencies = ["fastapi>=0.1"]\n',
            encoding="utf-8",
        )
        manifests = scan_manifests(self.root)

        match = PythonWebAdapter().detect(self.root, manifests)

        self.assertIsNotNone(match)
        self.assertEqual(match.name, "python-web")
        self.assertIn("pyproject.toml: fastapi", match.evidence)

    def test_registry_collects_registered_adapter_matches(self):
        registry = FrameworkRegistry()
        registry.register(NodeFrontendAdapter())

        package = self.root / "package.json"
        package.write_text(
            json.dumps({"dependencies": {"react": "^18"}}),
            encoding="utf-8",
        )
        matches = registry.detect_all(self.root, scan_manifests(self.root))

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].name, "node-frontend")


class PipelineTests(unittest.TestCase):
    def test_pipeline_detects_frontend_and_preserves_workspace_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            frontend = root / "frontend"
            frontend.mkdir()
            package = frontend / "package.json"
            original = json.dumps(
                {
                    "name": "demo",
                    "dependencies": {"react": "^18"},
                    "devDependencies": {"vite": "^5"},
                }
            )
            package.write_text(original, encoding="utf-8")

            result = run_read_only_intelligence(root)

            self.assertEqual(result["target"], str(root.resolve()))
            self.assertEqual(len(result["manifests"]), 1)
            self.assertEqual(result["manifests"][0]["file"], "frontend/package.json")
            self.assertEqual(len(result["frameworks"]), 1)
            self.assertEqual(result["frameworks"][0]["name"], "node-frontend")
            self.assertEqual(package.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()
