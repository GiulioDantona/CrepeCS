"""The .env loader: BOM-safe, comments ignored, real environment variables win."""
import os

from navigator.envfile import load_env_file


def test_env_file(tmp_path, monkeypatch):
    sub = tmp_path / "a" / "b"
    sub.mkdir(parents=True)
    (tmp_path / ".env").write_text('﻿# comment\nNAV_TEST_KEY="abc"\nNAV_TEST_SET=file\nNAV_EMPTY=\n', encoding="utf-8")
    monkeypatch.delenv("NAV_TEST_KEY", raising=False)
    monkeypatch.setenv("NAV_TEST_SET", "env")
    assert load_env_file(sub) == tmp_path / ".env"          # found in a parent folder
    assert os.environ["NAV_TEST_KEY"] == "abc"
    assert os.environ["NAV_TEST_SET"] == "env"
    assert "NAV_EMPTY" not in os.environ
    monkeypatch.delenv("NAV_TEST_KEY")
