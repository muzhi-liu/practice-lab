"""VS Code command construction and unavailable-editor behavior (mocked)."""
from __future__ import annotations

from pathlib import Path

from practice_lab import editor


def test_build_command_structure(tmp_path):
    work = tmp_path / "attempt.qmd"
    work.write_text("line1\n# TODO: start here\n", encoding="utf-8")
    cmd = editor.build_command("code", work, tmp_path)
    assert cmd[0] == "code"
    assert "--reuse-window" in cmd
    assert str(tmp_path) in cmd
    assert cmd[-2] == "--goto"
    assert cmd[-1] == f"{work}:2:1"  # first TODO is line 2


def test_goto_defaults_to_line_one_without_todo(tmp_path):
    work = tmp_path / "attempt.qmd"
    work.write_text("no marker here\n", encoding="utf-8")
    assert editor.build_command("code", work, tmp_path)[-1].endswith(":1:1")


def test_launch_mocks_subprocess_and_never_uses_shell(tmp_path, monkeypatch):
    calls = {}

    def fake_popen(argv, **kwargs):
        calls["argv"] = argv
        calls["kwargs"] = kwargs
        class P: pass
        return P()

    monkeypatch.setattr(editor.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(editor.shutil, "which", lambda c: r"C:\fake\code.exe")
    work = tmp_path / "attempt.qmd"
    work.write_text("# TODO\n", encoding="utf-8")
    result = editor.launch("code", work, tmp_path)
    assert result["launched"] is True
    assert isinstance(calls["argv"], list)          # argument LIST, no shell string
    assert calls["kwargs"].get("shell") is not True # shell never enabled
    assert calls["argv"][0] == r"C:\fake\code.exe"


def test_unavailable_editor_reports_fallback_not_crash(tmp_path, monkeypatch):
    monkeypatch.setattr(editor.shutil, "which", lambda c: None)
    work = tmp_path / "attempt.qmd"
    work.write_text("x\n", encoding="utf-8")
    result = editor.launch("code", work, tmp_path)
    assert result["launched"] is False
    assert "not found" in result["error"]
    assert result["command"][0] == "code"  # command still shown for copy-paste
