"""HR Agent — agentic tool-use loop powered by Google Gemini (free tier).

Google Gemini 2.0 Flash Lite is free via AI Studio:
  https://aistudio.google.com/app/apikey

No credit card required. The model decides which tools to call;
there is no keyword-based routing.

Free-tier token budget notes
-----------------------------
* AFC (Automatic Function Calling) is DISABLED.  When left on, the
  google-genai SDK fires up to 10 generate_content calls per user request
  internally, multiplying quota consumption by 10x.  We handle the
  tool-call loop ourselves so AFC is redundant.
* System prompt and tool descriptions are kept minimal to reduce input
  tokens per request.
* Incoming user messages are truncated to MAX_USER_MSG_CHARS characters.
* History is trimmed by both turn count (config) and character budget.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Tuple

from google import genai
from google.genai import types as genai_types

from app.core.config import get_settings
from app.exceptions.errors import ToolNotFoundError
from app.mcp.registry import ToolRegistry

logger = logging.getLogger(__name__)

_MAX_TOOL_ITERATIONS = 10   # guard against infinite agentic loops
_MAX_USER_MSG_CHARS  = 500  # truncate very long user messages to save tokens


def _trim_history_to_token_budget(
    history: List[Tuple[str, str]],
    budget_chars: int = 12_000,
) -> List[Tuple[str, str]]:
    """Return the most-recent turns that fit within *budget_chars*.

    Uses character count as a proxy for tokens (≈4 chars/token) so we avoid
    an extra Gemini API call just to count tokens.  Keeps the newest turns;
    oldest are dropped first.  If a single turn exceeds the budget it is
    included truncated so the model always gets some context.
    """
    if not history:
        return history

    kept: List[Tuple[str, str]] = []
    remaining = budget_chars
    for user_turn, bot_turn in reversed(history):
        turn_chars = len(user_turn) + len(bot_turn)
        if turn_chars > remaining and kept:
            break  # drop older turns once budget is exhausted (keep at least one)
        kept.append((user_turn, bot_turn))
        remaining -= turn_chars
        if remaining <= 0:
            break

    return list(reversed(kept))


def _mcp_schema_to_gemini(schema: Dict[str, Any]) -> Dict[str, Any]:
    """Convert a JSON-Schema dict (MCP style) to Gemini-compatible parameter spec.

    Handles both plain string types (``"string"``) and union-array types
    (``["string", "null"]``) by taking the first non-null member.
    """
    properties = schema.get("properties", {})
    required = schema.get("required", [])
    gemini_props = {}
    for prop_name, prop_info in properties.items():
        raw_type = prop_info.get("type", "string")
        # JSON Schema allows type to be a list, e.g. ["string", "null"]
        if isinstance(raw_type, list):
            # Pick the first non-null type; fall back to "string"
            raw_type = next((t for t in raw_type if t != "null"), "string")
        gemini_props[prop_name] = genai_types.Schema(
            type=raw_type.upper(),
            description=prop_info.get("description", ""),
        )
    return genai_types.Schema(
        type="OBJECT",
        properties=gemini_props,
        required=required,
    )


class HRAgent:
    def __init__(self, registry: ToolRegistry) -> None:
        self._registry = registry  # injected
        settings = get_settings()
        self._client = genai.Client(api_key=settings.gemini_api_key)
        self._model_name = settings.gemini_model
        self._tools = self._build_tools()

    def _build_tools(self) -> List[genai_types.Tool]:
        declarations = []
        for tool_def in self._registry.list_tools():
            declarations.append(
                genai_types.FunctionDeclaration(
                    name=tool_def["name"],
                    description=tool_def.get("description", ""),
                    parameters=_mcp_schema_to_gemini(tool_def.get("input_schema", {})),
                )
            )
        if not declarations:
            return []
        return [genai_types.Tool(function_declarations=declarations)]

    async def run(
        self,
        user_id: str,
        message: str,
        history: List[Tuple[str, str]],
    ) -> str:
        # Truncate the incoming message to save input tokens on the free tier.
        if len(message) > _MAX_USER_MSG_CHARS:
            logger.debug("User message truncated from %d to %d chars", len(message), _MAX_USER_MSG_CHARS)
            message = message[:_MAX_USER_MSG_CHARS]

        # Trim history to stay within the free-tier token budget.
        # Each char ≈ 0.25 tokens; we target ≤ 3 000 tokens for history
        # to leave headroom for system prompt, tool schemas, and the reply.
        trimmed = _trim_history_to_token_budget(history, budget_chars=12_000)

        # Build message history
        contents: List[genai_types.Content] = []
        for user_turn, bot_turn in trimmed:
            contents.append(genai_types.Content(role="user", parts=[genai_types.Part(text=user_turn)]))
            contents.append(genai_types.Content(role="model", parts=[genai_types.Part(text=bot_turn)]))
        contents.append(genai_types.Content(role="user", parts=[genai_types.Part(text=message)]))

        config = genai_types.GenerateContentConfig(
            system_instruction=self._system_prompt(user_id),
            tools=self._tools or None,
            # Disable Automatic Function Calling (AFC).
            # AFC is ON by default in google-genai >= 1.0 and fires up to
            # max_remote_calls=10 internal generate_content calls per user
            # request, multiplying free-tier quota consumption by up to 10x.
            # We run our own agentic loop below, so AFC is redundant.
            automatic_function_calling=genai_types.AutomaticFunctionCallingConfig(
                disable=True,
            ),
        )

        # Agentic loop — capped to prevent infinite tool-call cycles
        for iteration in range(_MAX_TOOL_ITERATIONS):
            response = await self._client.aio.models.generate_content(
                model=self._model_name,
                contents=contents,
                config=config,
            )

            # Guard: safety filter or empty response
            candidates = response.candidates or []
            if not candidates or not candidates[0].content.parts:
                logger.warning("Gemini returned empty candidates/parts (iteration %d)", iteration)
                return response.text or "I'm sorry, I was unable to generate a response."

            part = candidates[0].content.parts[0]

            # Check if the model wants to call a tool
            if hasattr(part, "function_call") and part.function_call is not None and part.function_call.name:
                fc = part.function_call
                tool_name = fc.name
                params: Dict[str, Any] = dict(fc.args or {})

                # Auto-inject user_id if the tool schema declares it
                if (
                    self._registry.has_tool(tool_name)
                    and "user_id" in self._registry.get_input_schema(tool_name).get("properties", {})
                    and "user_id" not in params
                ):
                    params["user_id"] = user_id

                logger.debug("Calling tool %s with params %s", tool_name, params)
                try:
                    tool = self._registry.get(tool_name)
                    result = await tool.execute(params)
                except ToolNotFoundError as exc:
                    result = {"error": str(exc)}
                except Exception as exc:  # noqa: BLE001
                    logger.exception("Tool %s raised an error", tool_name)
                    result = {"error": str(exc)}

                # Append model's function_call turn and the tool result
                contents.append(candidates[0].content)
                contents.append(
                    genai_types.Content(
                        role="tool",
                        parts=[
                            genai_types.Part(
                                function_response=genai_types.FunctionResponse(
                                    name=tool_name,
                                    response={"result": result},
                                )
                            )
                        ],
                    )
                )
            else:
                return response.text

        # Exceeded max iterations — return whatever text the model last produced
        logger.warning("Exceeded max tool iterations (%d) for user=%s", _MAX_TOOL_ITERATIONS, user_id)
        return response.text or "I'm sorry, I was unable to complete the request."

    @staticmethod
    def _system_prompt(user_id: str) -> str:
        # Kept intentionally short — every token here is charged on every request.
        return f"HR assistant. employee_id='{user_id}'. Call tools for real data. Be brief."
