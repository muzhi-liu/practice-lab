"""Shared fixtures: a temporary content root and a config that uses it."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from practice_lab.config import Config, ContentRoot, _init_content_root  # noqa: E402


@pytest.fixture()
def tmp_root(tmp_path: Path) -> ContentRoot:
    """A fresh, empty private-style content root."""
    _init_content_root(tmp_path)
    return ContentRoot(key="private", path=tmp_path, label="Test root")


@pytest.fixture()
def config(tmp_root: ContentRoot) -> Config:
    """Config whose private root is the temp dir and demo root is the repo."""
    demo = ContentRoot(key="demo", path=REPO, label="Public demo")
    return Config(demo_root=demo, private_root=tmp_root)
