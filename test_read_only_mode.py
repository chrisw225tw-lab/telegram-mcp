import os

os.environ.setdefault("TELEGRAM_API_ID", "12345")
os.environ.setdefault("TELEGRAM_API_HASH", "dummy_hash")

import pytest
import main


def test_default_read_only_is_false():
    main.READ_ONLY_MODE = False
    main._configure_read_only_mode_from_cli([])
    assert main.READ_ONLY_MODE is False


def test_cli_flag_enables_read_only():
    main.READ_ONLY_MODE = False
    main._configure_read_only_mode_from_cli(["--read-only"])
    assert main.READ_ONLY_MODE is True


def test_env_var_enables_read_only(monkeypatch):
    main.READ_ONLY_MODE = False
    monkeypatch.setenv("TELEGRAM_MCP_READ_ONLY", "true")
    main._configure_read_only_mode_from_cli([])
    assert main.READ_ONLY_MODE is True


def test_env_var_false_values(monkeypatch):
    for value in ["", "0", "false", "False", "no"]:
        main.READ_ONLY_MODE = False
        monkeypatch.setenv("TELEGRAM_MCP_READ_ONLY", value)
        main._configure_read_only_mode_from_cli([])
        assert main.READ_ONLY_MODE is False, f"value={value!r} should disable"


def test_cli_flag_overrides_env_false(monkeypatch):
    main.READ_ONLY_MODE = False
    monkeypatch.setenv("TELEGRAM_MCP_READ_ONLY", "false")
    main._configure_read_only_mode_from_cli(["--read-only"])
    assert main.READ_ONLY_MODE is True


def test_cli_flag_overrides_env_true(monkeypatch):
    """CLI --read-only is a no-op when env already enables, but still correctly parses."""
    main.READ_ONLY_MODE = False
    monkeypatch.setenv("TELEGRAM_MCP_READ_ONLY", "true")
    main._configure_read_only_mode_from_cli(["--read-only"])
    assert main.READ_ONLY_MODE is True
