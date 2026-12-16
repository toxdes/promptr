#!/usr/bin/env python3
"""Sign built RPMs with the configured RPM key and refresh release checksums."""

from pathlib import Path

from yesb.build import write_checksums
from yesb.config import load_config
from yesb.helpers.container import sign_rpms
from yesb.process import release_time
from yesb.signing import signer_from_env


def main():
    config = load_config(Path("release.toml"))
    rpm_ids = [artifact.id for artifact in config.built() if artifact.format == "rpm"]
    rpms = config.output_paths(rpm_ids)
    if not rpms:
        raise SystemExit("sign_release.py: no RPM artifacts are configured")
    signer = signer_from_env(release_time(config.root))
    if signer is None:
        raise SystemExit("sign_release.py: GPG_KEY_ID is required to sign RPMs")
    sign_rpms(config.helper_images.rpm, rpms, signer)
    output = config.build.output_dir
    files = sorted(
        path.name
        for path in output.iterdir()
        if path.is_file() and path.name != "SHA256SUMS" and not path.name.endswith(".sha256")
    )
    write_checksums(output, files)
    print(f"Signed {len(rpms)} RPM(s) and refreshed {len(files)} checksums.")


if __name__ == "__main__":
    main()
