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
    """main() must call _configure_read_only_mode_from_cli before _configure_allowed_roots_from_cli."""
    monkeypatch.setattr(main, "READ_ONLY_MODE", False)
    call_order = []
    called_with = {}

    def fake_read_only_parse(argv):
        call_order.append("read_only")
        called_with["argv"] = argv
        monkeypatch.setattr(main, "READ_ONLY_MODE", True)

    def fake_allowed_roots_parse(argv):
        call_order.append("allowed_roots")

    monkeypatch.setattr(main, "_configure_read_only_mode_from_cli", fake_read_only_parse)
    monkeypatch.setattr(main, "_configure_allowed_roots_from_cli", fake_allowed_roots_parse)
    monkeypatch.setattr(
        main, "nest_asyncio", type("N", (), {"apply": staticmethod(lambda: None)})
    )

    async def noop():
        return None

    monkeypatch.setattr(main, "_main", noop)
    monkeypatch.setattr(main.asyncio, "run", lambda coro: coro.close())
    monkeypatch.setattr(main.sys, "argv", ["telegram-mcp", "--read-only", "/tmp"])

    main.main()

    assert call_order == ["read_only", "allowed_roots"]
    assert called_with["argv"] == ["--read-only", "/tmp"]
    assert main.READ_ONLY_MODE is True


@pytest.mark.asyncio
async def test_real_write_tool_blocked_in_read_only_mode(monkeypatch):
    """Integration test: a real registered write tool (send_message) returns the
    disabled-mode string when READ_ONLY_MODE is True, proving the monkey-patch on
    the FastMCP instance is effective end-to-end."""
    monkeypatch.setattr(main, "READ_ONLY_MODE", True)
    result = await main.send_message(chat_id=12345, message="should not send")
    assert "read-only" in result.lower()
    assert "send_message" in result


@pytest.mark.asyncio
async def test_real_read_only_tool_not_wrapped(monkeypatch):
    """Integration test: a real registered readOnlyHint=True tool (download_media)
    is NOT wrapped by the guard, so calling it in read-only mode proceeds past the
    guard. It may still fail for other reasons (no real Telegram connection), but
    it must not return the 'read-only mode' string."""
    monkeypatch.setattr(main, "READ_ONLY_MODE", True)
    result = await main.download_media(chat_id=12345, message_id=1)
    # The call will fail because there's no real Telegram client, but the failure
    # must not be the read-only guard message.
    assert "read-only" not in result.lower()
