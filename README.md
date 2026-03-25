# HR Assistant Backend

An enterprise-grade HR chatbot backend built with **FastAPI** and a clean layered architecture. Uses **Google Gemini 2.0 Flash Lite** (free, no credit card required) as the LLM for agentic tool-calling.

---

## Architecture Overview

```
┌──────────────────────────────────────────────────────┐
│                    API Layer                         │
│         FastAPI  ·  /api/v1/chat  ·  /health         │
└────────────────────┬─────────────────────────────────┘
                     │ Depends(get_orchestrator)
┌────────────────────▼─────────────────────────────────┐
│               Orchestration Layer                    │
│   ChatOrchestrator: memory retrieval → agent → save  │
└────────────────────┬─────────────────────────────────┘
                     │
┌────────────────────▼─────────────────────────────────┐
│                 Agent Layer                          │
│   HRAgent: Gemini agentic loop (tool-use)            │
└────────────────────┬─────────────────────────────────┘
                     │ calls tools via registry
┌────────────────────▼─────────────────────────────────┐
│           MCP-Compatible Tool Layer                  │
│   ToolRegistry · LeaveBalanceTool · (extensible)     │
└────────────────────┬─────────────────────────────────┘
                     │
┌────────────────────▼─────────────────────────────────┐
│                Service Layer                         │
│   LeaveService: business logic, validation           │
└────────────────────┬─────────────────────────────────┘
                     │
┌────────────────────▼─────────────────────────────────┐
│              Integration Layer                       │
│   ZohoClient (mocked) · MS Calendar (future)         │
└──────────────────────────────────────────────────────┘
                     │
┌────────────────────▼─────────────────────────────────┐
│             Memory / Data Layer                      │
│   InProcessMemoryRepository (swap → Redis/Postgres)  │
└──────────────────────────────────────────────────────┘
```

### Layer responsibilities

| Layer | Module | Responsibility |
|---|---|---|
| **API** | `app/api/v1/routes/chat.py` | Stateless HTTP endpoints, request/response models, dependency injection |
| **Orchestration** | `app/orchestration/chat_orchestrator.py` | Loads history → runs agent → persists response |
| **Agent** | `app/agents/hr_agent.py` | Gemini agentic loop; dispatches tool calls returned by the model |
| **MCP Tool** | `app/tools/`, `app/mcp/registry.py` | MCP-compatible tool interface; registry exposes JSON-Schema tool specs |
| **Service** | `app/services/leave_service.py` | Pure business logic; depends on abstractions, not concrete clients |
| **Integration** | `app/integrations/zoho_client.py` | HTTP calls to external APIs (Zoho, Calendar); mocked in tests |
| **Memory** | `app/repositories/memory_repository.py` | Conversation turn storage; swap implementation without touching other layers |

---

## How layers interact (leave query flow)

```
POST /api/v1/chat
  → ChatOrchestrator.handle(user_id, conversation_id, message)
      → memory.get(conversation_id)           # load history
      → HRAgent.run(user_id, message, history)
          → Gemini API (with tool schemas)
          → model returns: function_call { get_leave_balance, user_id }
          → ToolRegistry.get("get_leave_balance").execute(params)
              → LeaveService.get_balance(user_id)
                  → ZohoClient.fetch_leave(user_id)   # mocked
          → result fed back to Gemini
          → model returns: "You have 7 days of leave remaining."
      → memory.save(conversation_id, message, response)
  → { "response": "You have 7 days of leave remaining." }
```

---

## How MCP fits in

Each tool implements `BaseTool` and exposes a **JSON-Schema `input_schema`** — identical to MCP's tool specification format. The `ToolRegistry` converts these schemas into `FunctionDeclaration` objects for Gemini's native tool-use API.

This means tools are **framework-agnostic**: the same tool class can be registered with Gemini today, switched to an MCP server tomorrow, or exposed over HTTP — without changing business logic.

```python
# Any tool just implements this interface:
class BaseTool:
    name: str
    description: str
    input_schema: dict  # JSON Schema — MCP compatible

    async def execute(self, params: dict) -> dict: ...
```

---

## Stateless API design

- No global state in route handlers — orchestrator lives on `app.state` (set once in lifespan)
- Every request gets its history from the memory repository via `conversation_id`
- Workers can be scaled horizontally; swap `InProcessMemoryRepository` → `RedisMemoryRepository` for multi-process deployments

---

## Folder structure

```
hr_gemini/
├── app/
│   ├── api/v1/routes/chat.py       # API layer
│   ├── orchestration/              # Orchestration layer
│   ├── agents/hr_agent.py          # Agent layer (Gemini)
│   ├── mcp/registry.py             # MCP tool registry
│   ├── tools/                      # Tool implementations
│   ├── services/                   # Business logic
│   ├── integrations/               # External API clients
│   ├── repositories/               # Memory / data layer
│   ├── interfaces/                 # Abstract base classes
│   ├── domain/models.py            # Domain models
│   ├── core/
│   │   ├── config.py               # Settings (pydantic-settings)
│   │   ├── container.py            # DI wiring
│   │   └── logging.py
│   ├── exceptions/errors.py
│   └── main.py
├── tests/test_all.py
├── requirements.txt
├── .env.example
└── pytest.ini
```

---

## Running locally

> **Python version:** Requires **Python 3.10 or later**. Tested on 3.10 and 3.13.

### 1. Get a free Gemini API key

Go to **https://aistudio.google.com/app/apikey** and create a key. No credit card required.

### 2. Extract and set up — always use a fresh venv

```bash
# Extract the zip, then:
cd hr_gemini

# Delete any existing venv first to avoid stale package conflicts
# Windows: rmdir /s /q venv
rm -rf venv

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\Activate

pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configure environment

```bash
cp .env.example .env
# Edit .env and set GEMINI_API_KEY=AIza...
```

### 4. Run tests (no API key needed — all mocked)

```bash
pytest -v
# Expected: 12 passed
```

### 5. Start the server

```bash
# Windows PowerShell — set key before starting:
$env:GEMINI_API_KEY="your-key-here"
uvicorn app.main:app --reload

# Or set it in .env and just run:
uvicorn app.main:app --reload
```

Open **http://127.0.0.1:8000/docs** for the Swagger UI.

### 6. Test the chat endpoint

```bash
curl -X POST http://127.0.0.1:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"user_id":"emp_001","conversation_id":"c1","message":"what is my leave balance"}'
```

---

## Model selection

| Model | Free quota | Works with `google-genai>=1.5`? | Recommendation |
|---|---|---|---|
| `gemini-2.0-flash-lite` | 1500 req/day | ✅ Yes | **Use this** (default) |
| `gemini-2.0-flash` | Very low | ✅ Yes | Hits 429 quickly |
| `gemini-1.5-flash` | 1500 req/day | ❌ No (404 on v1beta) | Don't use with this SDK |

Override via env var: `$env:GEMINI_MODEL="gemini-2.0-flash-lite"`

---

## Error reference

| HTTP status | Meaning | Fix |
|---|---|---|
| `429` | Free-tier quota exhausted | Wait for reset or switch model |
| `502` (API_KEY_INVALID) | Bad Gemini key | Set valid `GEMINI_API_KEY` in `.env` |
| `502` (NOT_FOUND) | Wrong model name | Set `GEMINI_MODEL=gemini-2.0-flash-lite` |

---

## Scalability notes

| Concern | Current | Production swap |
|---|---|---|
| Memory | `InProcessMemoryRepository` | `RedisMemoryRepository` |
| Zoho client | Mocked HTTP | Real OAuth token in `.env` |
| LLM | Gemini 2.0 Flash Lite (free) | Gemini 2.0 Flash / Pro |
| Deployment | `uvicorn` single process | Gunicorn + multiple workers |
---

## References

This project design is inspired by modern research and industry practices in agentic systems, tool-use LLMs, and modular backend architectures.
---

### Model Context Protocol (MCP)
- Anthropic, *Model Context Protocol (MCP) Specification*  
  https://github.com/anthropics/mcp

- MCP Design Concept: Standardized tool interfaces using JSON Schema for interoperable agent systems

---

### System Architecture & Backend Design
- Fowler, *Patterns of Enterprise Application Architecture*  
- Clean Architecture principles (Uncle Bob)

- FastAPI Documentation  
  https://fastapi.tiangolo.com/

---

### Rate Limiting & API Behavior
- Google AI, *Gemini API Rate Limits*  
  https://ai.google.dev/gemini-api/docs/rate-limits

---

## Notes on Implementation

- The system follows a **layered architecture** with strict separation of concerns:
  API → Orchestration → Agent → Tools → Services → Integrations → Memory

- Tool interfaces are designed to be **MCP-compatible**, enabling future migration to MCP servers without changing business logic.

- External dependencies (Zoho, LLM) are **mocked in tests**, ensuring reproducibility and independence from third-party APIs.

- Gemini is used as the LLM provider for **ease of local testing and reduced setup friction**.

---
