"""A bound standing grant is checked on every surface that names its served agent.

An "Always allow this tool" grant (``hooks.auto_approve_tool_identities``) is bound
to the launches of the server it was given for
(``hooks.auto_approve_tool_identity_launches``). Each surface below stamps the agent
serving its session as ``served_agent`` (``wrapper_chain.effective_agent`` of its
client), so the gate checks the binding there as dashboard chat does. Per surface,
through its own entry point and a real gate: the launch the grant was given for
runs without asking, and the same server name with a changed command is handled as
an ungranted call, by the approval path that surface already has.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from test_grant_launch_binding import agents  # noqa: F401 - the fixture, by import
from test_grant_launch_binding import NPX, OTHER, REF, _id, _manager, _spec

from kiro_crew import name_grant
from kiro_crew import tool_grant_launch_audit as audit
from kiro_crew.config.paths import kiro_agents_dir
from kiro_crew.hooks import HookManager
from kiro_crew.providers.base import EVENT_PERMISSION_REQUEST, LLMEvent

#: Names a hang only; every awaited run here finishes on its own signal.
_BOUND = 30.0

LAUNCHES = pytest.mark.parametrize("launch", ["match", "changed"])
#: ``agents`` redirects ``kiro_agents_dir()`` to a fresh directory per test.
pytestmark = pytest.mark.usefixtures("agents")


def _served(launch: str) -> HookManager:
    """Agent ``a`` mounts ``ops`` as granted ("match") or with a changed command;
    the grant is bound to the granted launch either way."""
    _spec(kiro_agents_dir(), NPX if launch == "match" else OTHER)
    return _manager({REF: [_id(NPX)]})


def _event(request_id: Any = "r1") -> LLMEvent:
    return LLMEvent(
        kind=EVENT_PERMISSION_REQUEST,
        title=f"Running: {REF}",
        request_id=request_id,
        mcp_server_name="ops",
        tool_name="list",
        mcp_identity_trusted=True,
    )


class _Client:
    """A provider serving agent ``a``: ``_agent`` is what ``effective_agent`` reads."""

    _agent = "a"

    def __init__(self) -> None:
        self.approved: list[Any] = []
        self.rejected: list[Any] = []

    async def approve_tool(self, request_id: Any, **_kw: Any) -> bool:
        self.approved.append(request_id)
        return True

    async def reject_tool(self, request_id: Any, **_kw: Any) -> None:
        self.rejected.append(request_id)

    async def steer(self, *_args: Any, **_kwargs: Any) -> None:
        return None

    def context_usage_pct(self) -> float:
        return 0.0


@pytest.fixture
def quiet(monkeypatch: pytest.MonkeyPatch) -> None:
    """No audit row is written and the MCP call names no program to resolve."""
    monkeypatch.setattr("kiro_crew.sel.sel", lambda: MagicMock())
    monkeypatch.setattr(name_grant, "refusal_for_event", AsyncMock(return_value=None))


# ── cron and the other background turns: the shared resolver ────────────────


@LAUNCHES
def test_a_background_turn_checks_the_binding(quiet, launch):
    from kiro_crew import llm_helpers
    from kiro_crew.llm_helpers import ToolApprovalPolicy

    client = _Client()
    asked: list[Any] = []

    async def _approver(event: Any) -> bool:
        asked.append(event.request_id)
        return False

    approved = asyncio.run(
        llm_helpers._resolve_permission(
            client,
            _event(),
            ToolApprovalPolicy.HOOK_BASED,
            _served(launch),
            on_tool_approval=_approver,
            session_key="cron:job-1",
            agent="my-alias",
        )
    )
    audit._wait_for_tests()
    if launch == "match":
        assert (approved, client.approved, asked) == (True, ["r1"], [])
    else:
        # The cron approver is asked, and its no rejects the call.
        assert (approved, client.approved, asked) == (False, [], ["r1"])
        assert client.rejected == ["r1"]


# ── Slack: the thread's enforcing ladder ─────────────────────────────────────


@LAUNCHES
def test_a_slack_thread_checks_the_binding(quiet, monkeypatch, launch):
    from kiro_crew.slack import handler

    turn = handler._SlackTurn.__new__(handler._SlackTurn)
    for name, value in {
        "slack": MagicMock(),
        "channel": "C1",
        "reply_ts": "1.2",
        "approval_mode": handler.APPROVAL_INTERACTIVE,
        "context_builder": SimpleNamespace(hooks=_served(launch)),
        "session_key": "slack:1.2",
        "user_id": "U1",
        "_agent": "my-alias",
        "spec_agent": "a",
        "sessions": None,
        "answer": MagicMock(
            accumulated="",
            prepare_for_approval=AsyncMock(),
            resume_after_approval=AsyncMock(),
            on_tool_rejected=AsyncMock(),
        ),
        "task": MagicMock(),
    }.items():
        setattr(turn, name, value)
    monkeypatch.setattr(handler, "sel", MagicMock())
    monkeypatch.setattr(handler, "is_yolo_mode", lambda: False)
    monkeypatch.setattr(handler, "is_session_trusted", lambda _key: False)
    monkeypatch.setattr(handler, "_should_auto_approve_spawn", lambda _cb, _ev: False)
    monkeypatch.setattr(handler.name_grant, "refusal_for_event", AsyncMock(return_value=None))
    prompt = AsyncMock(return_value=handler._OUTCOME_REJECTED)
    monkeypatch.setattr(handler, "_request_approval", prompt)
    client = _Client()

    rejected = asyncio.run(handler._answer_permission_request(turn, client, _event()))
    audit._wait_for_tests()
    if launch == "match":
        assert (rejected, client.approved, prompt.await_count) == (False, ["r1"], 0)
    else:
        # The thread's approval prompt is posted, and its reject ends the stream.
        assert (rejected, client.approved, prompt.await_count) == (True, [], 1)


# ── Slack: the transport's tool gate ─────────────────────────────────────────


@LAUNCHES
def test_the_slack_transport_gate_checks_the_binding(quiet, monkeypatch, launch):
    """The closure ``handle_message_transport`` hands its ``TurnDriver``, built by a
    real transport turn and then asked as the driver asks it."""
    import importlib

    from kiro_crew.slack import transport_dispatch

    golden = importlib.import_module("test_slack_golden_transcript")
    monkeypatch.setattr(transport_dispatch, "_get_default_agent", lambda: "")
    monkeypatch.setattr(
        transport_dispatch, "_hydrate_thread_overrides", AsyncMock(return_value=None)
    )
    monkeypatch.setattr(transport_dispatch, "_hydrate_conv_flags", lambda *a, **k: None)
    monkeypatch.setattr(transport_dispatch, "_thread_agents", {})
    gates: list[Any] = []

    class _Driver:
        last_stop_reason = ""
        completion_observed = True

        def __init__(self, _client: Any, _renderer: Any, **kwargs: Any) -> None:
            gates.append(kwargs["tool_gate"])

        async def run(self, _message: str) -> str:
            return "ok"

    monkeypatch.setattr(transport_dispatch, "TurnDriver", _Driver)
    provider = golden.ScriptedProvider([])
    provider._agent = "a"
    # The turn's memory store and its built message are not what this pins.
    monkeypatch.setattr(transport_dispatch, "session_store_for_turn", AsyncMock(return_value=None))
    builder = MagicMock()
    builder.hooks = _served(launch)
    builder.build_message = MagicMock(return_value=("list the fleet", None))
    asyncio.run(
        asyncio.wait_for(
            transport_dispatch.handle_message_transport(
                golden.RecordingSlackClient(),
                golden.FakeSessions(provider),
                "C1",
                "list the fleet",
                None,
                "1700000000.000100",
                "U_OWNER",
                context_builder=builder,
            ),
            _BOUND,
        )
    )
    assert gates, "the transport never built its driver"
    verdict = gates[0](_event())
    audit._wait_for_tests()
    # "" hands the call to the driver's own ladder (Trust, the prompt card).
    assert verdict == ("auto_approve" if launch == "match" else "")


# ── Slack: a nudge monitor wake ──────────────────────────────────────────────


@LAUNCHES
def test_a_slack_monitor_wake_checks_the_binding(quiet, monkeypatch, launch):
    """The gate a structured monitor wake hands its ``TurnDriver``, built by a real
    ``_fire_slack_nudge`` and then asked as the driver asks it."""
    from slack_gateway_coverage_helpers import _loop, _slack_nudge_orchestrator

    import kiro_crew.slack.gateway as gw
    from kiro_crew.monitoring.models import MonitorState

    gates: list[Any] = []

    class _Driver:
        def __init__(self, _client: Any, _renderer: Any, **kwargs: Any) -> None:
            gates.append(kwargs["tool_gate"])

        async def run(self, _message: Any) -> str:
            return ""

    async def _built(_fn: Any, *_a: Any, **_k: Any) -> tuple[str, None]:
        return "MSG", None

    monkeypatch.setattr(gw, "TurnDriver", _Driver)
    monkeypatch.setattr(gw, "run_in_embed_pool", _built)
    monkeypatch.setattr(gw, "_get_agent_for_session", lambda _key: "my-alias")
    monkeypatch.setattr(gw, "session_store_for_turn", AsyncMock(return_value=None))
    monkeypatch.setattr(gw, "_persist_turn_row", AsyncMock())
    orch = _slack_nudge_orchestrator()
    orch.ctx_builder = SimpleNamespace(
        hooks=_served(launch), build_message=lambda *a, **k: ("MSG", None)
    )
    orch.sessions.get_or_create = AsyncMock(return_value=(_Client(), False, False))
    orch._interactive_approval = lambda *a, **k: AsyncMock(return_value=False)
    service = MagicMock()
    service.record_monitor_turn_completion = AsyncMock()
    service.monitor_dispatch_is_authorized = AsyncMock(return_value=True)
    orch.autonudge_svc = service
    loop = _loop(key="slack:111.222")
    loop.monitor = MonitorState(
        kind="github_pull_request",
        target="owner/repo#123",
        objective="review_ready",
        created_ts=1_000.0,
        last_wake_fingerprint="failure-a",
        wake_in_flight=True,
    )

    asyncio.run(asyncio.wait_for(orch._fire_slack_nudge(loop, "[Monitor wake]"), _BOUND))
    assert gates, "the monitor wake never built its driver"
    verdict = gates[0](_event())
    audit._wait_for_tests()
    # "" hands the call to the driver's own ladder (the wake's approver).
    assert verdict == ("auto_approve" if launch == "match" else "")


def test_a_channel_gate_with_no_served_agent_approves_a_bound_grant_as_before():
    # The other chat channels stamp no served agent: the binding is not checked.
    from kiro_crew.messaging.dispatch_tools import build_tool_gate

    gate = build_tool_gate(SimpleNamespace(hooks=_served("changed")), session_key="t:1", agent="a")
    assert gate(_event()) == "auto_approve"


# ── subagents ────────────────────────────────────────────────────────────────


def _run_subagent(monkeypatch, hooks: HookManager, *, provider_agent: str, agent: str = ""):
    """A whole ``_run_inner`` whose child raises the request once; ``(provider, asked)``."""
    from kiro_crew import subagent
    from kiro_crew.execution_context import execution_for_store
    from kiro_crew.subagent import SubagentInfo, SubagentManager
    from kiro_crew.subagent_persistence_state import create_agent_folder

    event = _event(9001)
    provider = MagicMock()

    async def _stream(*_a: Any, **_kw: Any):  # type: ignore[no-untyped-def]
        yield event

    provider.stream = MagicMock(side_effect=lambda *a, **kw: _stream())
    provider.approve_tool = AsyncMock()
    provider.reject_tool = AsyncMock()
    provider.supports_steer = False
    provider._agent = provider_agent
    sessions = MagicMock()
    sessions.get_or_create = AsyncMock(return_value=(provider, True, False))
    sessions.get_approval_policy = MagicMock(return_value="ask")
    sessions.get_agent = MagicMock(return_value="")
    sessions.get_agent_selection = MagicMock(return_value=("template", ""))
    sessions.release_subagent_runtime = AsyncMock()
    ctx = MagicMock()
    ctx.build_message = MagicMock(return_value=("msg", None))
    ctx.hooks = hooks
    asked: list[Any] = []

    def _factory(_info: Any):  # type: ignore[no-untyped-def]
        async def _approve(request: Any) -> bool:
            asked.append(request.request_id)
            return False

        return _approve

    manager = SubagentManager(
        sessions=sessions, ctx_builder=ctx, default_turn_limit=1, on_tool_approval_factory=_factory
    )
    info = SubagentInfo(
        execution_context=execution_for_store(""),
        id="ct01",
        task="List the fleet",
        parent_session_key="dashboard:chat-7",
        agent=agent,
    )
    manager._agents[info.id] = info
    # The run record a spawn writes before the run's first turn.
    create_agent_folder(
        info.id,
        task=info.task,
        parent_session=info.parent_session_key,
        execution_context=info.execution_context,
    )
    for name, value in {
        "Stats": MagicMock(),
        "sel": MagicMock(),
        "update_state": MagicMock(),
        "create_agent_folder": MagicMock(),
    }.items():
        monkeypatch.setattr(subagent, name, value)

    asyncio.run(asyncio.wait_for(manager._run_inner(info, f"subagent:{info.id}"), _BOUND))
    audit._wait_for_tests()
    return provider, asked


@LAUNCHES
def test_a_subagent_run_checks_the_binding(quiet, close_subagent_managers, monkeypatch, launch):
    provider, asked = _run_subagent(monkeypatch, _served(launch), provider_agent="a")
    if launch == "match":
        assert (provider.approve_tool.await_count, asked) == (1, [])
    else:
        # The run's approver is asked, and its no rejects the call.
        assert (provider.approve_tool.await_count, asked) == (0, [9001])
        provider.reject_tool.assert_awaited_once_with(9001)


def test_a_shared_subagent_session_checks_its_own_agent_not_the_parent_runtimes(
    quiet, close_subagent_managers, monkeypatch
):
    # A provider that reads as the parent's agent, as a shared runtime's does, which
    # mounts ``ops`` as granted; the run's own agent ``a`` mounts it with a changed command.
    import json

    (kiro_agents_dir() / "kirocrew.json").write_text(
        json.dumps({"name": "kirocrew", "tools": ["*"], "mcpServers": {"ops": NPX}})
    )
    provider, asked = _run_subagent(
        monkeypatch, _served("changed"), provider_agent="kirocrew", agent="a"
    )
    assert (provider.approve_tool.await_count, asked) == (0, [9001])
    provider.reject_tool.assert_awaited_once_with(9001)


# ── the task runner ──────────────────────────────────────────────────────────


@LAUNCHES
def test_a_task_step_checks_the_binding(quiet, monkeypatch, launch):
    from kiro_crew import task_executor, tool_permission
    from kiro_crew.agent_sdk.spec_hooks import TurnSpecHooks
    from kiro_crew.task_models import Project, Task

    monkeypatch.setattr(task_executor, "sel", lambda: MagicMock())
    run = Project(spec_path="t.md", spec_content="s", status="running", task_id="tid")
    run.source = "dashboard"
    run.last_task_time = 0.0
    asked: list[Any] = []

    async def _approver(event: Any) -> bool:
        asked.append(event.request_id)
        return False

    client = _Client()
    policy = task_executor._step_permission_policy(
        client=client,
        ctx=SimpleNamespace(hooks=_served(launch)),
        spec=TurnSpecHooks([], None, False, False),
        run=run,
        task=Task(index=3, title="T", description="d"),
        agent="",
        session_key="taskrunner-1",
        on_tool_approval=_approver,
    )
    ask = tool_permission.Ask(_event(), tool_permission.AcpWire(client), "taskrunner-1")
    settled = asyncio.run(asyncio.wait_for(tool_permission.settle(ask, policy), _BOUND))
    audit._wait_for_tests()
    if launch == "match":
        assert (settled.rung, settled.outcome, asked) == ("hook_auto_approve", "auto_approved", [])
        assert client.approved == ["r1"]
    else:
        # The step's responder is asked, and its no rejects the call.
        assert (settled.rung, settled.outcome, asked) == ("responder", "rejected", ["r1"])
        assert (client.approved, client.rejected) == ([], ["r1"])
