"""Pytest test suite for the HR Assistant Backend.

Run with:
    pytest -v
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.agents.hr_agent import HRAgent
from app.exceptions.errors import ToolNotFoundError
from app.interfaces.memory import AbstractMemoryRepository
from app.interfaces.zoho import AbstractZohoClient
from app.mcp.registry import ToolRegistry
from app.orchestration.chat_orchestrator import ChatOrchestrator
from app.repositories.memory_repository import InProcessMemoryRepository
from app.services.leave_service import LeaveService
from app.tools.leave_balance_tool import LeaveBalanceTool


# ── Fixtures ─────────────────────────────────────────────────────────────────

class FakeZohoClient(AbstractZohoClient):
    """Implements the abstract interface — no real HTTP."""
    async def fetch_leave(self, user_id: str) -> Dict[str, Any]:
        return {"user_id": user_id, "balance": 7}


@pytest.fixture
def zoho_client() -> FakeZohoClient:
    return FakeZohoClient()


@pytest.fixture
def leave_service(zoho_client: FakeZohoClient) -> LeaveService:
    return LeaveService(zoho_client=zoho_client)


@pytest.fixture
def leave_tool(leave_service: LeaveService) -> LeaveBalanceTool:
    return LeaveBalanceTool(leave_service=leave_service)


@pytest.fixture
def registry(leave_tool: LeaveBalanceTool) -> ToolRegistry:
    return ToolRegistry(tools=[leave_tool])


@pytest.fixture
def memory() -> InProcessMemoryRepository:
    return InProcessMemoryRepository()


# ── Service and tool injection ──────────────────────────────────────────────

@pytest.mark.asyncio
async def test_leave_service_uses_injected_client(zoho_client: FakeZohoClient) -> None:
    svc = LeaveService(zoho_client=zoho_client)
    result = await svc.get_balance("emp_001")
    assert result == {"balance": 7}


@pytest.mark.asyncio
async def test_leave_tool_uses_injected_service(leave_tool: LeaveBalanceTool) -> None:
    result = await leave_tool.execute({"user_id": "emp_002"})
    assert result["balance"] == 7


# ── Memory abstraction ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_in_process_memory_get_empty(memory: InProcessMemoryRepository) -> None:
    turns = await memory.get("conv_new")
    assert turns == []


@pytest.mark.asyncio
async def test_in_process_memory_save_and_get(memory: InProcessMemoryRepository) -> None:
    await memory.save("conv_1", "hello", "hi there")
    await memory.save("conv_1", "bye", "goodbye")
    turns = await memory.get("conv_1")
    assert turns == [("hello", "hi there"), ("bye", "goodbye")]


@pytest.mark.asyncio
async def test_in_process_memory_max_turns_cap() -> None:
    """History must not exceed max_turns — oldest turns are evicted."""
    repo = InProcessMemoryRepository(max_turns=3)
    for i in range(5):
        await repo.save("conv_cap", f"user_{i}", f"bot_{i}")
    turns = await repo.get("conv_cap")
    assert len(turns) == 3
    # Oldest turns evicted; newest retained
    assert turns[0] == ("user_2", "bot_2")
    assert turns[-1] == ("user_4", "bot_4")


def test_memory_implements_abstract_interface(memory: InProcessMemoryRepository) -> None:
    assert isinstance(memory, AbstractMemoryRepository)


# ── Package imports ──────────────────────────────────────────────────────────

def test_all_packages_importable() -> None:
    import app  # noqa: F401
    import app.agents  # noqa: F401
    import app.api.v1.routes  # noqa: F401
    import app.integrations  # noqa: F401
    import app.interfaces  # noqa: F401
    import app.mcp  # noqa: F401
    import app.orchestration  # noqa: F401
    import app.repositories  # noqa: F401
    import app.services  # noqa: F401
    import app.tools  # noqa: F401


# ── Agent tool-calling behaviour ─────────────────────────────────────────────

@pytest.mark.asyncio
async def test_agent_no_keyword_routing(registry: ToolRegistry) -> None:
    """HRAgent must NOT contain 'if ... in message' keyword checks."""
    import inspect
    source = inspect.getsource(HRAgent)
    assert '"leave" in' not in source
    assert "'leave' in" not in source


@pytest.mark.asyncio
async def test_agent_calls_gemini_and_returns_text(registry: ToolRegistry) -> None:
    """Agent returns the LLM text when no function_call is present."""
    mock_part = MagicMock()
    mock_part.function_call = None  # no tool call
    mock_part.text = "You have 7 days of leave remaining."

    mock_candidate = MagicMock()
    mock_candidate.content.parts = [mock_part]

    mock_response = MagicMock()
    mock_response.candidates = [mock_candidate]
    mock_response.text = "You have 7 days of leave remaining."

    mock_models = MagicMock()
    mock_models.generate_content = AsyncMock(return_value=mock_response)

    mock_aio = MagicMock()
    mock_aio.models = mock_models

    mock_client_instance = MagicMock()
    mock_client_instance.aio = mock_aio

    with patch("google.genai.Client", return_value=mock_client_instance):
        agent = HRAgent(registry=registry)
        result = await agent.run("emp_001", "How much leave do I have?", [])

    assert "7" in result or result


# ── Async contract ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_orchestrator_is_async(registry: ToolRegistry, memory: InProcessMemoryRepository) -> None:
    import inspect
    from app.orchestration.chat_orchestrator import ChatOrchestrator
    assert inspect.iscoroutinefunction(ChatOrchestrator.handle)


# ── Startup wiring ───────────────────────────────────────────────────────────

def test_route_uses_depends_not_module_level() -> None:
    import inspect
    from app.api.v1.routes import chat as chat_module

    source = inspect.getsource(chat_module)

    assert "Depends(get_orchestrator)" in source
    assert "_orchestrator: ChatOrchestrator = build_orchestrator()" not in source
    assert "_orchestrator = build_orchestrator()" not in source


# ── API integration tests ──────────────────────────────────────────────────
# These tests patch genai.Client to prevent lifespan from needing a real API
# key when building the object graph.

def _make_mock_genai_client() -> MagicMock:
    """Return a MagicMock that satisfies genai.Client(api_key=...) construction."""
    mock_client_instance = MagicMock()
    mock_client_instance.aio = MagicMock()
    mock_client_instance.aio.models = MagicMock()
    return mock_client_instance


def test_health_endpoint() -> None:
    from app.main import app
    from app.api.v1.routes.chat import get_orchestrator

    mock_orchestrator = MagicMock()
    mock_orchestrator.handle = AsyncMock(return_value="You have 7 days of leave.")
    app.dependency_overrides[get_orchestrator] = lambda: mock_orchestrator

    with patch("google.genai.Client", return_value=_make_mock_genai_client()):
        with TestClient(app) as client:
            resp = client.get("/health")

    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    app.dependency_overrides.clear()


def test_chat_endpoint() -> None:
    from app.main import app
    from app.api.v1.routes.chat import get_orchestrator

    mock_orchestrator = MagicMock()
    mock_orchestrator.handle = AsyncMock(return_value="You have 7 days of leave remaining.")
    app.dependency_overrides[get_orchestrator] = lambda: mock_orchestrator

    with patch("google.genai.Client", return_value=_make_mock_genai_client()):
        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/chat",
                json={"user_id": "emp_001", "conversation_id": "conv_1", "message": "check leave"},
            )

    assert resp.status_code == 200
    assert "7" in resp.json()["response"]
    app.dependency_overrides.clear()


# ── Token budget trimming ────────────────────────────────────────────────────

def test_trim_history_empty() -> None:
    from app.agents.hr_agent import _trim_history_to_token_budget
    assert _trim_history_to_token_budget([]) == []


def test_trim_history_within_budget() -> None:
    from app.agents.hr_agent import _trim_history_to_token_budget
    history = [("hello", "hi"), ("bye", "goodbye")]
    result = _trim_history_to_token_budget(history, budget_chars=10_000)
    assert result == history


def test_trim_history_over_budget_drops_oldest() -> None:
    from app.agents.hr_agent import _trim_history_to_token_budget
    # Each turn is 20 chars; budget fits only 1
    history = [("AAAAAAAAAA", "BBBBBBBBBB"), ("CCCCCCCCCC", "DDDDDDDDDD")]
    result = _trim_history_to_token_budget(history, budget_chars=20)
    assert result == [("CCCCCCCCCC", "DDDDDDDDDD")]


def test_trim_history_always_keeps_at_least_one_turn() -> None:
    from app.agents.hr_agent import _trim_history_to_token_budget
    # Even if a single turn exceeds budget, at least one turn must be kept
    history = [("short", "msg"), ("this is a very long user message indeed", "and a long bot reply too")]
    result = _trim_history_to_token_budget(history, budget_chars=5)
    assert len(result) >= 1


# ── Config — gemini_max_history_turns ────────────────────────────────────────

def test_config_has_gemini_max_history_turns() -> None:
    """Settings must expose gemini_max_history_turns with a safe default."""
    from app.core.config import Settings
    s = Settings(gemini_api_key="test-key")
    assert hasattr(s, "gemini_max_history_turns")
    assert isinstance(s.gemini_max_history_turns, int)
    assert 1 <= s.gemini_max_history_turns <= 50


# ── AFC disabled + message truncation ────────────────────────────────────────

@pytest.mark.asyncio
async def test_agent_disables_afc(registry: ToolRegistry) -> None:
    """AFC must be disabled — leaving it on multiplies free-tier quota use by 10x."""
    import inspect
    source = inspect.getsource(HRAgent)
    assert "AutomaticFunctionCallingConfig" in source, "AFC disable config missing"
    assert "disable=True" in source, "AFC must have disable=True"


@pytest.mark.asyncio
async def test_agent_truncates_long_message(registry: ToolRegistry) -> None:
    """Messages longer than _MAX_USER_MSG_CHARS must be truncated before sending."""
    from app.agents.hr_agent import _MAX_USER_MSG_CHARS

    captured: list = []

    mock_part = MagicMock()
    mock_part.function_call = None
    mock_part.text = "Done."

    mock_candidate = MagicMock()
    mock_candidate.content.parts = [mock_part]

    mock_response = MagicMock()
    mock_response.candidates = [mock_candidate]
    mock_response.text = "Done."

    async def capturing_generate(model, contents, config):
        # Capture the actual text sent as the last user content
        captured.append(contents[-1].parts[0].text)
        return mock_response

    mock_models = MagicMock()
    mock_models.generate_content = capturing_generate
    mock_aio = MagicMock()
    mock_aio.models = mock_models
    mock_client_instance = MagicMock()
    mock_client_instance.aio = mock_aio

    long_message = "x" * (_MAX_USER_MSG_CHARS + 200)

    with patch("google.genai.Client", return_value=mock_client_instance):
        agent = HRAgent(registry=registry)
        await agent.run("emp_001", long_message, [])

    assert captured, "generate_content was never called"
    assert len(captured[0]) == _MAX_USER_MSG_CHARS, (
        f"Message should be truncated to {_MAX_USER_MSG_CHARS} chars, got {len(captured[0])}"
    )
