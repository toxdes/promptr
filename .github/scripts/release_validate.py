#!/usr/bin/env python3
"""Validate a release tag against VERSION and main."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

TAG = re.compile(r"^v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


class ReleaseError(RuntimeError):
    """Raised when a release ref cannot be validated."""


def run_git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    if result.returncode:
        raise ReleaseError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout.strip()


def parse_tag(tag: str) -> tuple[int, int, int]:
    match = TAG.fullmatch(tag)
    if not match:
        raise ReleaseError(f"{tag!r} is not a stable vX.Y.Z release tag")
    return tuple(int(part) for part in match.groups())


def latest_stable_tag(candidates) -> str | None:
    stable = []
    for candidate in candidates:
        try:
            stable.append((parse_tag(candidate), candidate))
        except ReleaseError:
            continue
    return max(stable, default=(None, None))[1]


def validate_tag(tag: str, commit: str, main_ref: str = "origin/main") -> str:
    parse_tag(tag)
    tag_commit = run_git("rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}")
    if tag_commit != commit:
        raise ReleaseError(f"tag {tag} points to {tag_commit}, not {commit}")
    try:
        run_git("merge-base", "--is-ancestor", commit, main_ref)
    except ReleaseError as error:
        raise ReleaseError(f"tag {tag} does not point to a commit on main") from error
    version = run_git("show", f"{commit}:VERSION").strip()
    expected = tag.removeprefix("v")
    if version != expected:
        raise ReleaseError(f"tag {tag} expects VERSION {expected}, found {version}")
    latest = latest_stable_tag(run_git("tag", "--merged", main_ref, "--list", "v*").splitlines())
    if latest and parse_tag(tag) < parse_tag(latest):
        raise ReleaseError(f"tag {tag} is older than stable tag {latest}")
    return version


def validate_candidate() -> str:
    version = Path("VERSION").read_text().strip()
    parse_tag(f"v{version}")
    return version


def release_ref(environment: dict[str, str]) -> tuple[str | None, str]:
    event = environment.get("GITHUB_EVENT_NAME", "")
    ref = environment.get("GITHUB_REF", "")
    sha = environment.get("GITHUB_SHA", "")
    if event == "push":
        if not ref.startswith("refs/tags/"):
            raise ReleaseError("release push events must be tags")
        if not sha:
            raise ReleaseError("GITHUB_SHA is required")
        return ref.removeprefix("refs/tags/"), sha
    if event == "workflow_dispatch":
        if ref == "refs/heads/main":
            return None, ""
        if ref.startswith("refs/tags/"):
            if not sha:
                raise ReleaseError("GITHUB_SHA is required")
            return ref.removeprefix("refs/tags/"), sha
        raise ReleaseError("manual validation must run on main or a release tag")
    raise ReleaseError(f"unsupported event: {event or '(none)'}")


def validate(environment: dict[str, str] | None = None, main_ref: str = "origin/main") -> str:
    env = os.environ if environment is None else environment
    tag, commit = release_ref(env)
    if tag is None:
        version = validate_candidate()
        print(f"validated release candidate v{version}")
        return version
    version = validate_tag(tag, commit, main_ref=main_ref)
    print(f"validated {tag} at {commit}")
    return version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", default="validate", choices=("validate",))
    parser.parse_args(argv)
    try:
        validate()
    except (OSError, ReleaseError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
