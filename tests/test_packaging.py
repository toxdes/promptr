#!/usr/bin/env python3
"""Validate package payloads, modes, stages and relocated provider discovery."""

from pathlib import Path
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib

INSTALL = re.compile(r"install -Dm([0-7]{3}) (\S+)\s+(/package/\S+)")
REQUIRED_ASSETS = {
    "providers/promptr-opencode/promptr-opencode": (
        "/usr/lib/promptr/plugins/opencode/promptr-opencode",
        0o755,
    ),
    "providers/promptr-opencode/plugin.json": (
        "/usr/lib/promptr/plugins/opencode/plugin.json",
        0o644,
    ),
    "providers/promptr-openrouter/promptr-openrouter": (
        "/usr/lib/promptr/plugins/openrouter/promptr-openrouter",
        0o755,
    ),
    "providers/promptr-openrouter/plugin.json": (
        "/usr/lib/promptr/plugins/openrouter/plugin.json",
        0o644,
    ),
    "data/promptr.svg": (
        "/usr/share/icons/hicolor/scalable/apps/promptr.svg",
        0o644,
    ),
    "com.toxdes.promptr.desktop": (
        "/usr/share/applications/com.toxdes.promptr.desktop",
        0o644,
    ),
}


def dockerfile_installs(text):
    text = re.sub(r"\\\n\s*", " ", text)
    return {
        source: ("/" + destination.removeprefix("/package/"), int(mode, 8))
        for mode, source, destination in INSTALL.findall(text)
    }


def main():
    root = Path(__file__).resolve().parent.parent
    configuration = tomllib.loads((root / "release.toml").read_text())
    assert configuration["yesb"] == "0.3.2"
    assert configuration["project"]["license_file"] == "LICENSE"
    assert (root / "LICENSE").is_file()
    package = configuration["packages"]["promptr"]
    assert package["stage"] == "promptr"
    for section in ("deb", "rpm", "archive", "appimage", "aur"):
        assert section in package, section
    assert package["appimage"]["stage"] == "appimage"
    assert package["appimage"]["binary"] == "/usr/bin/promptr"
    assert package["appimage"]["icon"] == "/usr/share/icons/hicolor/scalable/apps/promptr.svg"
    assert package["appimage"]["desktop"] == "/usr/share/applications/com.toxdes.promptr.desktop"
    assert configuration["repositories"]["apt"]["history"] == "bucket"
    assert configuration["repositories"]["rpm"]["history"] == "bucket"
    assert set(configuration["github"]["artifacts"]) == {"deb", "rpm", "archive", "appimage"}

    dockerfile = (root / "Dockerfile").read_text()
    installs = dockerfile_installs(dockerfile)
    assert installs["promptr"] == ("/usr/bin/promptr", 0o755)
    for source, expected in REQUIRED_ASSETS.items():
        assert installs.get(source) == expected, source
        assert (root / source).is_file(), source
    assert "FROM scratch AS promptr" in dockerfile
    assert "COPY --from=promptr / /build/" in dockerfile
    assert "COPY --from=yesb / /yesb/" in dockerfile
    assert "python3 /yesb/appimage.py" in dockerfile
    assert "FROM scratch AS appimage" in dockerfile

    flags = subprocess.check_output(
        ["pkg-config", "--cflags", "--libs", "gio-2.0", "json-glib-1.0"], text=True,
    )
    with tempfile.TemporaryDirectory(prefix="promptr-package-") as temporary:
        stage = Path(temporary) / "relocated/usr"
        (stage / "bin").mkdir(parents=True)
        for source, (destination, mode) in REQUIRED_ASSETS.items():
            path = stage.parent / destination.lstrip("/")
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / source, path)
            path.chmod(mode)
        # Compile a display-independent discovery probe into the relocated bin directory.
        invalid = stage / "lib/promptr/plugins/bad-secret-schema"
        invalid.mkdir()
        (invalid / "plugin.json").write_text(json.dumps({
            "name": "bad-secret-schema", "command": "/bin/false", "manifest_version": 1,
            "protocol_versions": ["2.0"], "config_schema": {
                "api_key": {"type": "string", "secret": "yes"},
            },
        }))
        probe = stage / "bin/probe"
        subprocess.run([
            "gcc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic", "-Og", "-I.",
            "tests/test_discovery.c", "src/plugin-manager.c", "lib/promptr-protocol/jsonrpc.c",
            *shlex.split(flags), "-o", str(probe),
        ], cwd=root, check=True)
        environment = {**os.environ, "XDG_CONFIG_HOME": str(Path(temporary) / "config")}
        environment.pop("PROMPTR_PLUGIN_DIR", None)
        subprocess.run([str(probe), str(stage)], cwd="/tmp", env=environment, check=True)
        for name in ("opencode", "openrouter"):
            manifest = json.loads((stage / f"lib/promptr/plugins/{name}/plugin.json").read_text())
            assert manifest["manifest_version"] == 1
            assert manifest["protocol_versions"] == ["2.0"]
        print("Package assets, modes, stages and relocated provider discovery passed.")


if __name__ == "__main__":
    main()
