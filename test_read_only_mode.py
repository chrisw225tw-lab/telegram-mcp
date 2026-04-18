import asyncio
import os

os.environ.setdefault("TELEGRAM_API_ID", "12345")
os.environ.setdefault("TELEGRAM_API_HASH", "dummy_hash")

import pytest
from mcp.types import ToolAnnotations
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


def test_read_only_tool_runs_in_read_only_mode():
    main.READ_ONLY_MODE = True

    registered = {}

    class FakeMcp:
        def tool(self, *args, **kwargs):
            def deco(func):
                registered[func.__name__] = (func, kwargs)
                return func

            return deco

    fake = FakeMcp()
    wrapped_tool = main._build_readonly_aware_tool(fake.tool)

    @wrapped_tool(annotations=ToolAnnotations(title="X", readOnlyHint=True))
    async def read_tool():
        return "ok"

    func, _kwargs = registered["read_tool"]
    assert asyncio.run(func()) == "ok"


def test_write_tool_blocked_in_read_only_mode():
    main.READ_ONLY_MODE = True

    registered = {}

    class FakeMcp:
        def tool(self, *args, **kwargs):
            def deco(func):
                registered[func.__name__] = (func, kwargs)
                return func

            return deco

    fake = FakeMcp()
    wrapped_tool = main._build_readonly_aware_tool(fake.tool)

    @wrapped_tool(annotations=ToolAnnotations(title="Y", destructiveHint=True))
    async def write_tool():
        raise AssertionError("should not execute in read-only mode")

    func, _kwargs = registered["write_tool"]
    result = asyncio.run(func())
    assert "read-only" in result.lower()
    assert "write_tool" in result


def test_write_tool_runs_when_not_read_only():
    main.READ_ONLY_MODE = False

    registered = {}

    class FakeMcp:
        def tool(self, *args, **kwargs):
            def deco(func):
                registered[func.__name__] = (func, kwargs)
                return func

            return deco

    fake = FakeMcp()
    wrapped_tool = main._build_readonly_aware_tool(fake.tool)

    @wrapped_tool(annotations=ToolAnnotations(title="Z", destructiveHint=True))
    async def write_tool():
        return "sent"

    func, _kwargs = registered["write_tool"]
    assert asyncio.run(func()) == "sent"


def test_tool_without_annotations_is_treated_as_write():
    main.READ_ONLY_MODE = True

    registered = {}

    class FakeMcp:
        def tool(self, *args, **kwargs):
            def deco(func):
                registered[func.__name__] = (func, kwargs)
                return func

            return deco

    fake = FakeMcp()
    wrapped_tool = main._build_readonly_aware_tool(fake.tool)

    @wrapped_tool()
    async def unannotated_tool():
        raise AssertionError("should not execute")

    func, _kwargs = registered["unannotated_tool"]
    result = asyncio.run(func())
    assert "read-only" in result.lower()


def test_main_entrypoint_parses_read_only(monkeypatch):
    """main() must call _configure_read_only_mode_from_cli before running the server."""
    main.READ_ONLY_MODE = False
    called_with = {}

    def fake_parse(argv):
        called_with["argv"] = argv
        main.READ_ONLY_MODE = True

    monkeypatch.setattr(main, "_configure_read_only_mode_from_cli", fake_parse)
    monkeypatch.setattr(main, "_configure_allowed_roots_from_cli", lambda argv: None)
    monkeypatch.setattr(main, "nest_asyncio", type("N", (), {"apply": staticmethod(lambda: None)}))

    async def noop():
        return None

    monkeypatch.setattr(main, "_main", noop)
    monkeypatch.setattr(main.asyncio, "run", lambda coro: coro.close() or None)
    monkeypatch.setattr(main.sys, "argv", ["telegram-mcp", "--read-only", "/tmp"])

    main.main()

    assert called_with["argv"] == ["--read-only", "/tmp"]
    assert main.READ_ONLY_MODE is True
