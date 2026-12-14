#!/usr/bin/env python3
"""Static contract tests for the catalog refresh / Pages publication workflow."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "update-catalog.yml"


class WorkflowSeparationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = WORKFLOW.read_text(encoding="utf-8")
        match = re.search(r"(?m)^  refresh-catalog:\s*$(.*?)(?=^  publish:)", cls.source, re.S)
        if not match:
            raise AssertionError("refresh-catalog job not found")
        cls.refresh = match.group(1)
        match = re.search(r"(?m)^  publish:\s*$(.*)\Z", cls.source, re.S)
        if not match:
            raise AssertionError("publish job not found")
        cls.publish = match.group(1)

    def test_global_permissions_are_read_only(self) -> None:
        self.assertRegex(
            self.source,
            r"(?ms)^permissions:\s*\n  contents:\s*read\s*\n\nconcurrency:",
        )
        global_block = re.search(
            r"(?ms)^permissions:\s*\n(.*?)(?=^\S|\Z)", self.source
        )
        self.assertIsNotNone(global_block)
        self.assertNotIn("pages:", global_block.group(1))
        self.assertNotIn("id-token:", global_block.group(1))

    def test_refresh_job_has_only_contents_write_permission(self) -> None:
        permissions = re.search(
            r"(?ms)^    permissions:\s*\n(.*?)(?=^    \S|\Z)", self.refresh
        )
        self.assertIsNotNone(permissions)
        self.assertRegex(permissions.group(1), r"(?m)^      contents:\s*write\s*$")
        self.assertNotIn("pages:", permissions.group(1))
        self.assertNotIn("id-token:", permissions.group(1))

    def test_refresh_job_validates_before_committing(self) -> None:
        self.assertIn("python scripts/update_catalog.py", self.refresh)
        self.assertIn("python scripts/validate_catalog.py", self.refresh)
        self.assertIn("git push origin main", self.refresh)
        self.assertLess(
            self.refresh.index("Validate refreshed catalog"),
            self.refresh.index("Commit catalog changes"),
        )
        self.assertLess(
            self.refresh.index("Test the refreshed catalog in a real browser"),
            self.refresh.index("Commit catalog changes"),
        )

    def test_publish_runs_even_when_refresh_fails(self) -> None:
        self.assertIn("needs: refresh-catalog", self.publish)
        condition = re.search(r"(?m)^    if:\s*(.+)$", self.publish)
        self.assertIsNotNone(condition)
        self.assertIn("always()", condition.group(1))
        self.assertIn("!cancelled()", condition.group(1))
        self.assertIn("github.ref == 'refs/heads/main'", condition.group(1))

    def test_publish_has_only_pages_and_read_permissions(self) -> None:
        permissions = re.search(
            r"(?ms)^    permissions:\s*\n(.*?)(?=^    environment:)", self.publish
        )
        self.assertIsNotNone(permissions)
        block = permissions.group(1)
        self.assertRegex(block, r"(?m)^      contents:\s*read\s*$")
        self.assertRegex(block, r"(?m)^      pages:\s*write\s*$")
        self.assertRegex(block, r"(?m)^      id-token:\s*write\s*$")

    def test_publish_uses_latest_main_and_revalidates_before_deploy(self) -> None:
        self.assertIn("ref: main", self.publish)
        self.assertIn("python scripts/validate_catalog.py", self.publish)
        self.assertIn("python scripts/smoke_test_site.py", self.publish)
        self.assertIn("actions/upload-pages-artifact@", self.publish)
        self.assertIn("actions/deploy-pages@", self.publish)
        self.assertNotIn("python scripts/update_catalog.py", self.publish)

    def test_pages_artifact_name_is_unique_for_each_run_attempt(self) -> None:
        artifact_name = "github-pages-${{ github.run_attempt }}"
        self.assertIn(f"name: {artifact_name}", self.publish)
        self.assertIn(f"artifact_name: {artifact_name}", self.publish)


if __name__ == "__main__":
    unittest.main(verbosity=2)
