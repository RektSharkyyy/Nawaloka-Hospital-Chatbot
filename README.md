# MCP Integration Pipelines (Nawaloka Hospital AI)

> **LangGraph multi-agent system with MCP-backed tools, 4-tier memory, CRM integration, RAG knowledge base, and real-time web search**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MCP](https://img.shields.io/badge/MCP-Protocol-purple.svg)](https://modelcontextprotocol.io/)
[![LangGraph](https://img.shields.io/badge/LangGraph-StateGraph-green.svg)](https://langchain-ai.github.io/langgraph/)
[![FastAPI](https://img.shields.io/badge/FastAPI-async-teal.svg)](https://fastapi.tiangolo.com/)
[![LangFuse](https://img.shields.io/badge/LangFuse-Observability-orange.svg)](https://langfuse.com/)

---

## Architecture

```
User Message
    |
    v
graph.invoke(AgentState)
    |
    +-- recall_node          Load ST turns + LT facts into state
    |
    +-- supervisor_node      LLM classifies intent (1 or more routes)
    |
    +-- conditional edges    Fan-out to 1-3 agents in parallel
    |   +-- admin_agent      CRM via MCP: appointments, doctor search
    |   +-- clinical_agent   RAG: hospital KB + patient history
    |   +-- direct_agent     Greetings, web search, memory recall
    |
    +-- merge_responses      Fan-in: combine outputs (or pass-through)
    |
    +-- save_memory          Store turns + distill long-term facts
    |
    v
AgentResponse
```

### MCP Integration Layer

```
orchestrator.py (build_agent_mcp)
        |
  MCP Client Layer (langchain-mcp-adapters)
        |
   +----+----+-----------+
   |         |            |
nawaloka  nawaloka     postgres
  -crm    -memory       MCP
(custom)  (custom)  (off-the-shelf)
   |         |            |
CRMTool  MemoryOps    Supabase
   |         |         raw SQL
Supabase  pgvector
```

Three MCP servers, three origins (custom / custom / off-the-shelf), one agent. The LangGraph topology is unchanged -- only the tool integration boundary moved to MCP.

---

## Project Structure

```
MCP Integration Pipelines/
|
+-- src/
|   +-- agents/                          # LangGraph orchestration
|   |   +-- orchestrator.py              # StateGraph + build_agent() + build_agent_mcp()
|   |   +-- state.py                     # AgentState TypedDict (shared conveyor belt)
|   |   +-- router.py                    # LLM intent classifier (multi-route support)
|   |   +-- prompts/
|   |       +-- agent_prompts.py         # All prompts: base, router, 3 agents, merge
|   |   +-- tools/
|   |       +-- crm_tool.py             # Supabase CRM (patients, doctors, bookings)
|   |       +-- rag_tool.py             # Qdrant KB with CAG cache + CRAG
|   |       +-- web_search_tool.py      # Tavily real-time search
|   |
|   +-- mcp_servers/                     # MCP server wrappers (Week 12)
|   |   +-- crm_server.py               # CRM MCP: 5 tools over CRMTool
|   |   +-- memory_server.py            # Memory MCP: 6 tools over 4-tier memory
|   |   +-- mcp_config.py               # Launch config for all 3 servers
|   |
|   +-- api/                             # FastAPI async API
|   |   +-- main.py                      # 6 endpoints (chat, stream, health, graph, memory)
|   |   +-- schemas.py                   # Pydantic request/response models
|   |   +-- run.py                       # Uvicorn launcher
|   |
|   +-- memory/                          # 4-tier memory system
|   |   +-- st_store.py                  # Short-term: Supabase ring buffer
|   |   +-- lt_store.py                  # Long-term: pgvector semantic facts
|   |   +-- episodic_store.py            # Episodic: full conversation snapshots
|   |   +-- procedural_store.py          # Procedural: step-by-step workflows
|   |   +-- memory_ops.py               # Distiller + Recaller (token-budgeted)
|   |   +-- schemas.py                   # ConversationTurn, MemoryFact, Episode
|   |   +-- prompts.py                   # Distillation + recall prompts
|   |
|   +-- services/                        # Domain services
|   |   +-- chat_service/                # CAG cache, CRAG pipeline, RAG chain
|   |   +-- crm_service/                 # Supabase CRM queries
|   |   +-- ingest_service/              # Document chunking + Qdrant indexing
|   |
|   +-- infrastructure/                  # Cross-cutting concerns
|       +-- config.py                    # Environment + model config
|       +-- observability.py             # LangFuse tracing + prompt management
|       +-- llm/                         # LLM + embedding factories
|       +-- db/                          # Supabase, Qdrant, SQLAlchemy clients
|       +-- log.py                       # Loguru setup
|
+-- notebooks/
|   +-- 01_routing_memory_and_tools.ipynb   # Deep dive: routing, 4 memory tiers, tools
|   +-- 02_multi_agent_langgraph.ipynb      # LangGraph + MCP: graph viz, state, fan-out
|
+-- scripts/
|   +-- seed_crm_unified.py              # Seed Supabase with patients, doctors, bookings
|   +-- ingest_to_qdrant.py              # Ingest hospital docs to Qdrant
|   +-- seed_procedures.py               # Seed procedural memory workflows
|   +-- test_langgraph.py                # 7-turn multi-agent conversation test
|   +-- test_mcp_agent.py               # MCP-backed agent end-to-end demo
|
+-- docs/
|   +-- Week 12 | MCP Pipelines.pptx     # MCP teaching slide deck
|   +-- Week 12 - Teaching Script.md      # Word-for-word teaching guide
|   +-- Week 12 - Teaching Script.pdf     # PDF version of teaching guide
|   +-- Week 12 - MCP Slides Content.md  # Slide content reference
|   +-- LangGraph Comparison.docx        # Architecture comparison + changelog
|
+-- requirements.txt
+-- .env                                 # Secrets (not committed)
+-- .env.example                         # Template
```

---

## Key Components

### MCP Servers (Week 12)

| Server | Type | Tools Exposed | Wraps |
|--------|------|---------------|-------|
| `nawaloka-crm` | Custom Python | `lookup_patient`, `search_doctors`, `create_booking`, `cancel_booking`, `reschedule_booking` | `agents/tools/crm_tool.py` |
| `nawaloka-memory` | Custom Python | `recall_context`, `get_recent_turns`, `add_turn`, `search_facts`, `store_fact`, `list_facts` | `memory/memory_ops.py` + ST/LT stores |
| `postgres` | Off-the-shelf | Raw SQL access to all Supabase tables | `@modelcontextprotocol/server-postgres` |

Two entry points in `orchestrator.py`:

| Factory | CRM Source | Use case |
|---------|-----------|----------|
| `build_agent()` | Direct Python import | Standalone, no MCP dependency |
| `build_agent_mcp()` | MCP client over stdio | MCP-backed, portable tools |

Both build the same `AgentOrchestrator` with the same graph topology.

### LangGraph StateGraph

| Node | What It Does | Key Files |
|------|-------------|-----------|
| `recall` | Loads ST turns + LT facts into AgentState | `memory_ops.py` |
| `supervisor` | LLM classifies intent into 1-3 routes | `router.py` |
| `admin_agent` | CRM operations (via MCP or direct) | `crm_tool.py` |
| `clinical_agent` | RAG KB + patient medical history | `rag_tool.py` |
| `direct_agent` | Greetings, web search, memory recall | `web_search_tool.py` |
| `merge_responses` | Combines parallel agent outputs | `orchestrator.py` |
| `save_memory` | Stores turns + distills LT facts | `memory_ops.py` |

### Memory System (4 Tiers)

| Tier | Storage | Purpose |
|------|---------|---------|
| **Short-Term** | Supabase (`st_turns`) | Recent conversation turns (ring buffer) |
| **Long-Term Semantic** | Supabase + pgvector | Distilled facts (medications, allergies) |
| **Episodic** | Supabase + pgvector | Full conversation snapshots with summaries |
| **Procedural** | JSON + embeddings | Step-by-step workflows (booking, triage) |

### Tools

| Tool | Backend | Capabilities |
|------|---------|-------------|
| **CRM** | Supabase (PostgreSQL) | Patient lookup, doctor search, booking CRUD |
| **RAG** | Qdrant Cloud | CAG cache (semantic dedup) + CRAG (corrective retrieval) |
| **Web Search** | Tavily API | Real-time hospital info (hours, directions) |

---

## Run the demo (Docker)

The fastest path — two containers, no local Python venv required.

```bash
make demo            # builds api + web, brings them up
# → Web UI:  http://localhost:8080
# → API:    http://localhost:8000  (Swagger at /docs)

make demo-logs       # tail api logs
make demo-down       # stop
```

First boot takes ~60 s for lifespan warmup (loads the embedder + pre-seeds
the CAG cache with 96 FAQ entries). Subsequent boots reuse the `hf_cache`
Docker volume.

**Try these to see each route light up:**

| Question | What it exercises | Latency |
|---|---|---|
| `What are the opening hours?` | CAG cache → FAQ hit | ~290 ms |
| `Do I have a booking next week?` | CRM → Supabase patient lookup | ~3–5 s |
| `How do I claim insurance?` | CAG cache → FAQ hit | ~290 ms |

The chain-of-thought timeline in the UI shows which route was taken
(CAG / RAG / CRM / web) and where the time went per stage.

`make demo` will create `.env` from the template the first time and tell
you what to fill in. **Use Supabase port 6543 (transaction pooler) — port
5432 caps at 15 clients and exhausts in minutes under chat load.**

## Quick Start (local Python)

### 1. Environment

```bash
cp .env.example .env
# Fill in: OPENAI_API_KEY, SUPABASE_URL, SUPABASE_KEY,
#          QDRANT_URL, QDRANT_API_KEY, TAVILY_API_KEY,
#          LANGFUSE_SECRET_KEY, LANGFUSE_PUBLIC_KEY
```

### 2. Install

```bash
pip install -r requirements.txt
```

### 3. Seed Data

```bash
cd src
python ../scripts/init_supabase.py        # Create tables
python ../scripts/seed_crm_unified.py     # Seed patients, doctors, bookings
python ../scripts/ingest_to_qdrant.py     # Ingest hospital docs to Qdrant
python ../scripts/seed_procedures.py      # Seed procedural memory
```

### 4. Run Notebooks

```bash
jupyter notebook notebooks/
# Start with 01_routing_memory_and_tools.ipynb
# Then 02_multi_agent_langgraph.ipynb
```

### 5. Test MCP Servers Standalone

```bash
# Inspect CRM MCP server (opens browser UI)
cd src && npx @modelcontextprotocol/inspector python -m mcp_servers.crm_server

# Inspect Memory MCP server
cd src && npx @modelcontextprotocol/inspector python -m mcp_servers.memory_server

# Run the full MCP-backed agent test
cd src && python ../scripts/test_mcp_agent.py
```

### 6. Run API Server

```bash
python -m src.api.run
# Or: uvicorn src.api.main:app --reload --port 8000
```

---

## MCP Integration Details

### How MCP tools are consumed

```python
# orchestrator.py -- build_agent_mcp()

from langchain_mcp_adapters.client import MultiServerMCPClient
from mcp_servers.mcp_config import build_mcp_server_config

mcp_client = MultiServerMCPClient(build_mcp_server_config())
tools = await mcp_client.get_tools()   # discovers 11 tools from 3 servers
crm_tool = _MCPCRMToolAdapter(tools)   # same dispatch() interface
```

### What changed vs what stayed the same

| Changed | Stayed the same |
|---------|----------------|
| `build_agent()` has a sibling `build_agent_mcp()` | Graph topology (7 nodes, all edges) |
| CRM source: direct import or MCP client | Router, state, prompts |
| New: `src/mcp_servers/` directory (3 files) | Memory system, RAG, web search |
| `requirements.txt` (+3 packages) | FastAPI endpoints |

~150 new lines. 0 deleted lines. 0 graph changes.

### MCP server architecture (stdio transport)

```
Host Process (LangGraph agent)
  |
  +-- spawns subprocess --> CRM MCP Server (crm_server.py)
  |                            |
  +--- stdin  (JSON-RPC) ---->|
  |<-- stdout (JSON-RPC) -----|
  |                            |
  +--- stderr (logs only) ----|
```

> **Important:** Never `print()` inside an MCP server. stdout is reserved for the JSON-RPC protocol. Use `loguru` (defaults to stderr).

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/chat` | Send message, get AI response (async `graph.ainvoke`) |
| `POST` | `/chat/stream` | SSE stream: node-by-node state updates via `graph.astream` |
| `GET` | `/health` | Liveness check + tool availability |
| `GET` | `/graph` | LangGraph topology (Mermaid + structured nodes/edges) |
| `GET` | `/memory/{user_id}` | Inspect long-term semantic facts |
| `POST` | `/memory/clear` | Clear a session's short-term memory |

### Example

```bash
# Chat
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"user_message": "Who are the cardiologists?", "user_id": "94781030736", "session_id": "demo"}'

# Stream (SSE)
curl -N http://localhost:8000/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"user_message": "What cardiac services does the hospital offer?", "user_id": "94781030736", "session_id": "demo"}'

# Health
curl http://localhost:8000/health

# Graph topology
curl http://localhost:8000/graph
```

---

## External Services

| Service | Purpose | Free Tier |
|---------|---------|-----------|
| [Supabase](https://supabase.com) | PostgreSQL + pgvector (CRM + memory) | Yes |
| [Qdrant Cloud](https://qdrant.tech) | Vector DB (RAG knowledge base + CAG cache) | Yes (1GB) |
| [OpenAI](https://openai.com) | GPT-4o-mini (routing), Gemini (synthesis), embeddings | Pay-per-use |
| [Tavily](https://tavily.com) | Real-time web search | 1000 free searches/mo |
| [LangFuse](https://langfuse.com) | Tracing, cost tracking, prompt versioning | Free (hobby) |

---

## Course Context

This codebase is the **Week 12** material for the AI Engineer Essentials bootcamp:

| Week | Topic | Approach |
|------|-------|----------|
| 6 | Agentic design patterns | From scratch |
| 7 | Memory + routing + multi-agent | From scratch |
| 9 | LangGraph fundamentals | LangGraph |
| 10 | Multi-agent system (rebuilt) | LangGraph |
| **12** | **MCP integration (portable tools)** | **LangGraph + MCP** |

The MCP upgrade wraps existing tools (CRM, Memory) as MCP servers and integrates them into the LangGraph agent via `langchain-mcp-adapters`, making them consumable by any MCP-compatible host.

---

## Observability

Every `.chat()` call creates a LangFuse trace with nested spans:

```
trace: agent_chat
  +-- node_recall        (ST + LT retrieval)
  +-- node_supervisor    (router LLM generation)
  +-- node_[agent]       (tool call + synthesis via MCP)
  +-- node_save_memory   (ST store + LT distillation)
```

Dashboard: [LangFuse Cloud](https://cloud.langfuse.com) > Traces > filter by tag `agent`

---

## Dependencies (MCP-specific)

```
mcp>=1.27.0                       # Official Python MCP SDK
fastmcp>=3.0.0                    # FastMCP high-level server API
langchain-mcp-adapters>=0.2.2     # Bridge MCP tools into LangChain/LangGraph
```
