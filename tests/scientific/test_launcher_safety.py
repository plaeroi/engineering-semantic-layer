"""Windows/cross-platform launcher process safety regression tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from esl.studio import launcher


def test_stop_running_studio_never_terminates_unrelated_pid(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state_file = tmp_path / "state.json"
    state_file.write_text(json.dumps({"pid": 999999, "url": "http://127.0.0.1:8765"}), encoding="utf-8")

    monkeypatch.setattr(launcher, "_state_file", lambda: state_file)
    monkeypatch.setattr(launcher, "_log_file", lambda: tmp_path / "studio.log")
    monkeypatch.setattr(launcher, "_is_pid_esl_owned", lambda pid: False)

    terminated: list[int] = []
    if hasattr(launcher, "subprocess"):
        orig_run = launcher.subprocess.run

        def _guard_run(*args: object, **kwargs: object) -> object:
            terminated.append(1)
            return orig_run(*args, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(launcher.subprocess, "run", _guard_run)

    rc = launcher.stop_running_studio()
    assert rc == 0
    assert terminated == []
    assert not state_file.exists()


def test_launcher_aborts_cleanly_when_port_occupied(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state_file = tmp_path / "state.json"
    monkeypatch.setattr(launcher, "_state_file", lambda: state_file)
    monkeypatch.setattr(launcher, "_log_file", lambda: tmp_path / "studio.log")
    monkeypatch.setattr(launcher, "_is_port_in_use", lambda host, port: True)

    rc = launcher.main(["--backend-port", "8765", "--no-browser"])
    assert rc == 1
    assert not state_file.exists()


def test_launcher_duplicate_instance_opens_existing_url(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state_file = tmp_path / "state.json"
    state_file.write_text(json.dumps({"pid": 12345, "url": "http://127.0.0.1:8765"}), encoding="utf-8")

    monkeypatch.setattr(launcher, "_state_file", lambda: state_file)
    monkeypatch.setattr(launcher, "_log_file", lambda: tmp_path / "studio.log")
    monkeypatch.setattr(launcher, "_is_pid_esl_owned", lambda pid: True)
    monkeypatch.setattr(launcher, "_http_ok", lambda url: True)

    opened: list[str] = []
    monkeypatch.setattr(launcher.webbrowser, "open", lambda url: opened.append(url) or True)

    rc = launcher.main(["--backend-port", "8765"])
    assert rc == 0
    assert opened == ["http://127.0.0.1:8765"]
