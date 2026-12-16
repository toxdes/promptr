"""Check release tag, version and main ancestry guards."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import release_validate


class ReleaseGuardTests(unittest.TestCase):
    def test_rejects_non_release_tag(self):
        for tag in ("nightly", "v1.2", "v1.2.3-rc1", "1.2.3"):
            with self.subTest(tag=tag), self.assertRaises(release_validate.ReleaseError):
                release_validate.parse_tag(tag)

    def test_latest_stable_tag_ignores_unstable(self):
        self.assertEqual(
            release_validate.latest_stable_tag(["nightly", "v0.5.2", "v0.5.4-rc1", "v0.5.3"]),
            "v0.5.3",
        )

    def test_validate_tag_checks_version_and_ancestry(self):
        calls = []

        def git(*args):
            calls.append(args)
            if args[0] == "rev-parse":
                return "commit"
            if args[0] == "merge-base":
                return ""
            if args[0] == "show":
                return "0.5.4"
            if args[0] == "tag":
                return "v0.5.3\nv0.5.4"
            raise AssertionError(args)

        with patch.object(release_validate, "run_git", side_effect=git):
            self.assertEqual(release_validate.validate_tag("v0.5.4", "commit"), "0.5.4")
        self.assertIn(("merge-base", "--is-ancestor", "commit", "origin/main"), calls)

    def test_validate_tag_rejects_mismatched_version(self):
        def git(*args):
            if args[0] == "rev-parse":
                return "commit"
            if args[0] == "merge-base":
                return ""
            if args[0] == "show":
                return "0.5.3"
            raise AssertionError(args)

        with patch.object(release_validate, "run_git", side_effect=git):
            with self.assertRaisesRegex(release_validate.ReleaseError, "expects VERSION 0.5.4"):
                release_validate.validate_tag("v0.5.4", "commit")

    def test_validate_tag_rejects_off_main_commit(self):
        def git(*args):
            if args[0] == "rev-parse":
                return "commit"
            if args[0] == "merge-base":
                raise release_validate.ReleaseError("not ancestor")
            raise AssertionError(args)

        with patch.object(release_validate, "run_git", side_effect=git):
            with self.assertRaisesRegex(release_validate.ReleaseError, "does not point to a commit on main"):
                release_validate.validate_tag("v0.5.4", "commit")

    def test_validate_tag_rejects_older_tag(self):
        def git(*args):
            if args[0] == "rev-parse":
                return "commit"
            if args[0] == "merge-base":
                return ""
            if args[0] == "show":
                return "0.5.2"
            if args[0] == "tag":
                return "v0.5.4\nv0.5.2"
            raise AssertionError(args)

        with patch.object(release_validate, "run_git", side_effect=git):
            with self.assertRaisesRegex(release_validate.ReleaseError, "older than stable tag v0.5.4"):
                release_validate.validate_tag("v0.5.2", "commit")

    def test_push_event_requires_tag_ref(self):
        with self.assertRaises(release_validate.ReleaseError):
            release_validate.release_ref({
                "GITHUB_EVENT_NAME": "push",
                "GITHUB_REF": "refs/heads/main",
                "GITHUB_SHA": "commit",
            })
        self.assertEqual(
            release_validate.release_ref({
                "GITHUB_EVENT_NAME": "push",
                "GITHUB_REF": "refs/tags/v0.5.4",
                "GITHUB_SHA": "commit",
            }),
            ("v0.5.4", "commit"),
        )

    def test_manual_validation_supports_main_and_tags_only(self):
        self.assertEqual(
            release_validate.release_ref({
                "GITHUB_EVENT_NAME": "workflow_dispatch",
                "GITHUB_REF": "refs/heads/main",
            }),
            (None, ""),
        )
        self.assertEqual(
            release_validate.release_ref({
                "GITHUB_EVENT_NAME": "workflow_dispatch",
                "GITHUB_REF": "refs/tags/v0.5.4",
                "GITHUB_SHA": "commit",
            }),
            ("v0.5.4", "commit"),
        )
        with self.assertRaises(release_validate.ReleaseError):
            release_validate.release_ref({
                "GITHUB_EVENT_NAME": "workflow_dispatch",
                "GITHUB_REF": "refs/heads/feature",
            })

    def test_manual_candidate_uses_version_file(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.chdir(directory):
            Path("VERSION").write_text("0.5.4\n")
            self.assertEqual(release_validate.validate_candidate(), "0.5.4")
            Path("VERSION").write_text("v0.5.4\n")
            with self.assertRaises(release_validate.ReleaseError):
                release_validate.validate_candidate()

    def test_main_reports_errors(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with patch.object(release_validate, "validate", side_effect=release_validate.ReleaseError("bad")):
                self.assertEqual(release_validate.main([]), 1)


if __name__ == "__main__":
    unittest.main()
