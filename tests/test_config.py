"""Configuration loading and validation."""
from __future__ import annotations

from pathlib import Path

import pytest

from practice_lab.config import CONFIG_FILENAME, ConfigError, load_config


def _write(tmp_path: Path, body: str) -> Path:
    (tmp_path / "practices").mkdir(exist_ok=True)
    (tmp_path / CONFIG_FILENAME).write_text(body, encoding="utf-8")
    return tmp_path


def test_no_config_file_gives_demo_only(tmp_path):
    (tmp_path / "practices").mkdir()
    cfg = load_config(tmp_path)
    assert cfg.private_root is None
    assert [r.key for r in cfg.roots] == ["demo"]


def test_valid_private_root_is_created_and_used(tmp_path):
    private = tmp_path / "my-content"
    root = _write(tmp_path, f'[content]\nprivate_root = "{private.as_posix()}"\n')
    cfg = load_config(root)
    assert cfg.private_root is not None
    assert cfg.private_root.practices_dir.is_dir()
    assert cfg.private_root.progress_file.exists()
    assert [r.key for r in cfg.roots] == ["private", "demo"]


def test_relative_private_root_is_rejected(tmp_path):
    root = _write(tmp_path, '[content]\nprivate_root = "relative/path"\n')
    with pytest.raises(ConfigError, match="ABSOLUTE"):
        load_config(root)


def test_invalid_toml_gives_clear_error(tmp_path):
    root = _write(tmp_path, "[content\nprivate_root = ???")
    with pytest.raises(ConfigError, match="not valid TOML"):
        load_config(root)


def test_bad_port_rejected(tmp_path):
    root = _write(tmp_path, "[server]\nport = 99999\n")
    with pytest.raises(ConfigError, match="port"):
        load_config(root)


def test_empty_editor_rejected(tmp_path):
    root = _write(tmp_path, '[editor]\ncommand = ""\n')
    with pytest.raises(ConfigError, match="editor"):
        load_config(root)


def test_config_with_utf8_bom_is_accepted(tmp_path):
    """PowerShell 5.1's Set-Content -Encoding utf8 writes a BOM - must work."""
    (tmp_path / "practices").mkdir()
    private = tmp_path / "content"
    body = f'[content]\nprivate_root = "{private.as_posix()}"\n'
    (tmp_path / CONFIG_FILENAME).write_bytes(b"\xef\xbb\xbf" + body.encode("utf-8"))
    cfg = load_config(tmp_path)
    assert cfg.private_root is not None
