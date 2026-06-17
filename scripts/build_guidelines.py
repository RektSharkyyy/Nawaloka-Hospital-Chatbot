#!/usr/bin/env python3
"""Build STUDENT_GUIDELINE.docx and TEACHER_GUIDELINE.docx for the
Nawaloka Health Assistant project.

Produces two professionally-formatted Word documents under ``docs/``.
The student guide focuses on architecture, APIs, and Docker. The
teacher guide adds a full code audit (changed / added / removed
files), function-by-function reference, and architecture-decision
context for CRAG, CAG, and the LangGraph pipeline.
"""

from __future__ import annotations

from pathlib import Path
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


# ──────────────────────────────────────────────────────────────────
# Styling helpers
# ──────────────────────────────────────────────────────────────────


def _shade_cell(cell, color_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color_hex)
    tc_pr.append(shd)


def _setup_styles(doc: Document) -> None:
    """Tune the default body / heading / code styles once per doc."""
    # Body
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    # Headings
    for level, size, color in [(1, 22, "1F3A60"), (2, 16, "1F3A60"), (3, 13, "1F3A60")]:
        st = doc.styles[f"Heading {level}"]
        st.font.name = "Calibri"
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor.from_string(color)

    # Custom mono / code style
    if "CodeBlock" not in [s.name for s in doc.styles]:
        code = doc.styles.add_style("CodeBlock", WD_STYLE_TYPE.PARAGRAPH)
        code.font.name = "Consolas"
        code.font.size = Pt(9.5)
        code.paragraph_format.space_before = Pt(6)
        code.paragraph_format.space_after = Pt(6)
        code.paragraph_format.left_indent = Cm(0.6)


def add_heading(doc: Document, text: str, level: int = 1) -> None:
    p = doc.add_heading(text, level=level)
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(6)


def add_para(doc: Document, text: str, *, bold: bool = False, italic: bool = False) -> None:
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    run.italic = italic
    p.paragraph_format.space_after = Pt(6)


def add_bullet(doc: Document, text: str, *, level: int = 0) -> None:
    p = doc.add_paragraph(text, style="List Bullet")
    if level:
        p.paragraph_format.left_indent = Cm(0.6 * (level + 1))


def add_code(doc: Document, code: str) -> None:
    """Render a multi-line code block in a light-grey box."""
    # The simplest reliable approach: a 1x1 table with shading.
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    cell = table.rows[0].cells[0]
    _shade_cell(cell, "F2F4F7")
    cell.text = ""
    para = cell.paragraphs[0]
    para.style = doc.styles["CodeBlock"]
    run = para.add_run(code)
    run.font.name = "Consolas"
    run.font.size = Pt(9.5)
    run.font.color.rgb = RGBColor(0x10, 0x14, 0x1F)
    # Trailing space
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(2)


def add_inline_code(paragraph, text: str) -> None:
    run = paragraph.add_run(text)
    run.font.name = "Consolas"
    run.font.size = Pt(10)


def add_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Light Grid Accent 1"
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = h
        for r in cell.paragraphs[0].runs:
            r.bold = True
        _shade_cell(cell, "1F3A60")
        for r in cell.paragraphs[0].runs:
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    for ri, row in enumerate(rows, start=1):
        for ci, val in enumerate(row):
            table.rows[ri].cells[ci].text = val
    para = doc.add_paragraph()
    para.paragraph_format.space_after = Pt(2)


def add_title_page(doc: Document, title: str, subtitle: str, audience: str) -> None:
    doc.add_paragraph()
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(title)
    run.bold = True
    run.font.size = Pt(28)
    run.font.color.rgb = RGBColor.from_string("1F3A60")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(subtitle)
    run.font.size = Pt(14)
    run.font.color.rgb = RGBColor.from_string("4B5563")

    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(audience)
    run.italic = True
    run.font.size = Pt(11)

    doc.add_paragraph()
    doc.add_paragraph()
    doc.add_page_break()


# ──────────────────────────────────────────────────────────────────
# Shared content blocks
# ──────────────────────────────────────────────────────────────────


PIPELINE_DIAGRAM = r"""
                           ┌────── /chat ──────┐
                           │ user_id, session, │
                           │ message           │
                           └─────────┬─────────┘
                                     │
                  ┌──────────────────▼──────────────────┐
                  │  decision_graph.ainvoke (LangGraph)  │
                  │  three nodes start in parallel       │
                  │                                      │
            ┌─────▼─────┐  ┌─────▼─────┐  ┌─────▼─────┐
            │ guardrail │  │  router   │  │   cag     │
            │ Llama 3.1 │  │ Llama 3.3 │  │ KNN-1 vec │
            │ 8B / 150ms│  │ 70B/800ms │  │  ≈300 ms  │
            │   node    │  │   node    │  │   node    │
            └─────┬─────┘  └─────┬─────┘  └─────┬─────┘
                  └──────────┬──┴───────────────┘
                             │  fan-in (LangGraph waits for all 3)
                             ▼
                       ┌──────────┐
                       │ decide   │  pure logic, no I/O
                       │  node    │  emits "verdict"
                       └────┬─────┘
                            │
              ┌─────────────┼─────────────┐
              │             │             │
   verdict=out_scope   verdict=cache_hit  verdict=proceed
              │             │             │
              ▼             ▼             ▼
       templated      cached answer  TOOL dispatch
       refusal         (≈290 ms)     crm | rag | direct | web
       (≈150 ms)                          │
                                          ▼
                                       SYNTH (LLM)
                                       Gemini 2.5 Flash for tools
                                       fast Llama for direct
                                          │
                                          ▼
                                  reply + cache + ST/LT save
"""


ROUTES_TABLE = [
    ["crm",          "CRM tool (Supabase Postgres)",
     "Patient's own appointments, doctor lookup, booking actions"],
    ["rag",          "Hospital KB (Qdrant + CRAG)",
     "Hospital policies, procedures, clinical info"],
    ["direct",       "Concierge LLM only (no tool)",
     "Greetings, small talk, simple personalisation"],
    ["web_search",   "Tavily web search",
     "Truly live external info that affects the patient's visit"],
    ["out_of_scope", "(none — templated refusal)",
     "Anything outside the hospital domain"],
    ["cag_hit",      "(none — return cached answer)",
     "FAQ paraphrase that matched a pre-warmed entry"],
]


API_ENDPOINTS = [
    # method, path, summary
    ["GET",    "/health",                             "Liveness probe (always cheap)"],
    ["GET",    "/ready",                              "Readiness probe — true once lifespan warmup completes"],
    ["GET",    "/config",                             "Non-secret config dump (model names, thresholds, collection names)"],
    ["POST",   "/chat",                               "Synchronous chat — full pipeline, single JSON response"],
    ["POST",   "/chat/stream",                        "SSE stream of chain-of-thought + final answer"],
    ["POST",   "/chat/reset",                         "Clear short-term memory for one (user_id, session_id)"],
    ["POST",   "/sessions/warmup",                    "Pre-load patient + ST turns + last booking into the in-memory cache"],
    ["GET",    "/sessions/{session_id}/turns",        "Recent ST turns for a session — used by the UI to hydrate scrollback"],
    ["GET",    "/chat_sessions?user_id=…",            "List the patient's conversation threads"],
    ["POST",   "/chat_sessions",                      "Create a new conversation thread"],
    ["PATCH",  "/chat_sessions/{session_id}",         "Rename or archive a thread"],
    ["DELETE", "/chat_sessions/{session_id}",         "Delete a thread (cascades ST turns)"],
    ["POST",   "/patients/lookup",                    "Resolve a phone number → patient profile"],
    ["POST",   "/patients/register",                  "Register a new patient (phone + name + DOB + gender)"],
    ["GET",    "/patients/{patient_id}",              "Fetch a patient profile by id"],
    ["PUT",    "/patients/{patient_id}",              "Update a patient profile"],
]


CHAT_REQUEST_EXAMPLE = """\
POST /chat
Content-Type: application/json

{
  "user_id":    "049e750a-f6ab-4b19-a611-8d2a1bcf9edf",
  "session_id": "s_a8630e8bed",
  "message":    "Do I have any appointments next week?"
}
"""


CHAT_RESPONSE_EXAMPLE = """\
HTTP/1.1 200 OK
Content-Type: application/json

{
  "answer":  "Yes, Kamal — you have one upcoming booking: …",
  "route":   "crm",
  "routes":  ["crm"],
  "cached":  false,
  "latency_ms": 5897,
  "trace_id": "37a2ece7a243480d",
  "timings": {
    "guardrail": 152,
    "cag":       948,
    "route":    1021,
    "patient":     0,
    "recall_st":   0,
    "recall_lt":3137,
    "tool":     1290,
    "synth":    1120,
    "save":        0
  },
  "model_used": "gemini-2.5-flash"
}
"""


SSE_STREAM_EXAMPLE = """\
event: stage_start
data: {"stage":"route","label":"Routing your question to the right tool"}

event: stage_done
data: {"stage":"guardrail","ms":152,"detail":{"verdict":"in_scope"}}

event: stage_done
data: {"stage":"route","ms":1021,
       "detail":{"route":"crm","action":"lookup_patient",
                 "reasoning":"User asks about upcoming appointments."}}

event: tool_invoke
data: {"route":"crm","action":"lookup_patient",
       "label":"Looking up your appointments in the CRM"}

event: tool_done
data: {"route":"crm","action":"lookup_patient","ms":1290,
       "summary":"1 row returned"}

event: token
data: {"text":"Yes, Kamal — you have one upcoming booking…"}

event: complete
data: {"answer":"…","route":"crm","latency_ms":5897}
"""


def add_docker_reference_section(doc: Document, *, section_number: int) -> None:
    """The full Docker how-to and command reference. Shared by the
    student and teacher guides so both documents carry exactly the
    same operational notes — students learn it, teachers can answer
    questions from the same page.
    """
    add_heading(doc, f"{section_number}. Docker — full command reference", level=1)
    add_para(
        doc,
        "This section is a complete, copy-pasteable Docker reference "
        "for the project. It covers prerequisites, first-time setup, "
        "every command you'll use day-to-day, troubleshooting tips, "
        "and what each container actually contains. Read it once "
        "end-to-end, then keep it open as a cheat sheet.",
    )

    # ── Prerequisites ─────────────────────────────────────────────
    add_heading(doc, f"{section_number}.1 Prerequisites", level=2)
    add_bullet(
        doc,
        "Docker Desktop installed (macOS / Windows) or Docker Engine "
        "+ docker-compose-plugin (Linux). Run `docker --version` and "
        "`docker compose version` — both should print without error.",
    )
    add_bullet(
        doc,
        "At least 4 GB of free RAM for the api container (sentence-"
        "transformers + the agent graph keep ~1 GB resident; build "
        "and lifespan warmup peak higher).",
    )
    add_bullet(
        doc,
        "≈3 GB free disk for the api image, ≈100 MB for the web "
        "image, and ≈100 MB for the persistent hf_cache volume.",
    )
    add_bullet(
        doc,
        "Outbound network reachable for Supabase (port 6543), "
        "Qdrant Cloud, Groq, OpenRouter, OpenAI, Tavily, Langfuse. "
        "If any of these are blocked, the api container will start "
        "but lifespan warmup will hang or fail.",
    )

    # ── First-time setup ──────────────────────────────────────────
    add_heading(doc, f"{section_number}.2 First-time setup", level=2)
    add_para(
        doc,
        "From the project root (the directory containing "
        "docker-compose.yml):",
    )
    add_code(
        doc,
        "# 1. Copy the env template\n"
        "cp .env.docker.example .env\n"
        "\n"
        "# 2. Edit .env and fill in your secrets. Required:\n"
        "#   SUPABASE_DB_URL=postgresql://...:6543/postgres   (port 6543, NOT 5432)\n"
        "#   SUPABASE_URL, SUPABASE_ANON_KEY\n"
        "#   QDRANT_URL, QDRANT_API_KEY\n"
        "#   GROQ_API_KEY            (router + guardrail + extractor)\n"
        "#   OPENROUTER_API_KEY      (synth)\n"
        "#   OPENAI_API_KEY          (RAG embeddings + LT memory)\n"
        "#   TAVILY_API_KEY          (web search; optional)\n"
        "#   LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY  (optional)\n"
        "\n"
        "# 3. Sanity-check the compose file\n"
        "docker compose config --quiet && echo OK\n",
    )
    add_para(
        doc,
        "If the compose check fails, fix the YAML before going "
        "further — every other command depends on it.",
    )

    # ── Build & run ───────────────────────────────────────────────
    add_heading(doc, f"{section_number}.3 Building and running", level=2)
    add_code(
        doc,
        "# Build both images and start detached\n"
        "docker compose up --build -d\n"
        "\n"
        "# Build only — no containers started\n"
        "docker compose build\n"
        "\n"
        "# Build a single service\n"
        "docker compose build api\n"
        "docker compose build web\n"
        "\n"
        "# Force a no-cache build (after Dockerfile changes that should\n"
        "# invalidate layers, or to reproduce a clean build)\n"
        "docker compose build --no-cache api\n"
        "\n"
        "# Run in foreground (Ctrl-C stops both)\n"
        "docker compose up\n"
        "\n"
        "# Run detached (recommended for normal demo use)\n"
        "docker compose up -d\n"
        "\n"
        "# Restart only the api container after a code change in src/\n"
        "# (rebuilds the api image, recreates the container, leaves\n"
        "# the web container untouched)\n"
        "docker compose up -d --build api\n",
    )
    add_para(
        doc,
        "First boot of the api container takes ~60-90 seconds: pip-"
        "install of ~3 GB of dependencies during build, then lifespan "
        "warmup (loads the local sentence-transformers embedder, "
        "downloads it on first boot only, then pre-warms the CAG "
        "cache with 98 FAQ entries). Subsequent boots are fast "
        "because the image is cached and the model lives in the "
        "hf_cache volume.",
    )

    # ── Inspection ────────────────────────────────────────────────
    add_heading(doc, f"{section_number}.4 Inspecting running containers", level=2)
    add_code(
        doc,
        "# List both services and their state / health\n"
        "docker compose ps\n"
        "\n"
        "# Same in raw docker form (every container, not just compose)\n"
        "docker ps\n"
        "\n"
        "# All-time logs for one service\n"
        "docker compose logs api\n"
        "docker compose logs web\n"
        "\n"
        "# Follow the api log live (most common during a demo)\n"
        "docker compose logs -f api\n"
        "\n"
        "# Last N lines, both services interleaved\n"
        "docker compose logs --tail=100\n"
        "\n"
        "# Logs since 2 minutes ago\n"
        "docker compose logs --since 2m api\n"
        "\n"
        "# Filter logs to a pattern (e.g. router decisions or guardrail)\n"
        "docker compose logs api --since 5m | grep -E 'ROUTER|guardrail'\n",
    )
    add_para(
        doc,
        "The api container's HEALTHCHECK polls /health every 30 s. "
        "While lifespan warmup is running, `docker compose ps` shows "
        "the container as 'health: starting' (start_period=90s). "
        "Once warmup completes, it flips to 'Up X minutes (healthy)' "
        "and the web container is allowed to start (it has "
        "depends_on: api: condition: service_healthy).",
    )

    # ── Exec into a container ─────────────────────────────────────
    add_heading(doc, f"{section_number}.5 Running commands inside a container", level=2)
    add_code(
        doc,
        "# Open an interactive shell in the api container\n"
        "docker compose exec api bash\n"
        "\n"
        "# One-shot Python check (the venv is on PATH)\n"
        "docker compose exec api python -c \"import torch; print(torch.__version__)\"\n"
        "\n"
        "# Probe the in-image config (e.g. confirm thresholds)\n"
        "docker compose exec api python -c \\\n"
        "  \"from infrastructure.config import CAG_SIMILARITY_THRESHOLD, SIMILARITY_THRESHOLD;\\\n"
        "   print('CAG=', CAG_SIMILARITY_THRESHOLD, 'RAG=', SIMILARITY_THRESHOLD)\"\n"
        "\n"
        "# Hit /health or /ready from inside the api container itself\n"
        "docker compose exec api curl -s http://localhost:8000/health\n"
        "\n"
        "# Web container shell (alpine, so /bin/sh)\n"
        "docker compose exec web sh\n"
        "\n"
        "# Verify nginx config syntax (handy if you edit nginx.conf)\n"
        "docker compose exec web nginx -t\n",
    )

    # ── Stopping & cleanup ────────────────────────────────────────
    add_heading(doc, f"{section_number}.6 Stopping and cleaning up", level=2)
    add_code(
        doc,
        "# Stop both containers, keep volumes (most common)\n"
        "docker compose down\n"
        "\n"
        "# Stop AND wipe the hf_cache volume (forces re-download of\n"
        "# the sentence-transformers model on next boot)\n"
        "docker compose down -v\n"
        "\n"
        "# Stop only one service\n"
        "docker compose stop api\n"
        "\n"
        "# Restart a service in place (no rebuild, no env reload)\n"
        "docker compose restart api\n"
        "\n"
        "# Remove containers but keep images (so next 'up' is fast)\n"
        "docker compose rm -f\n"
        "\n"
        "# Free disk: remove dangling images, stopped containers,\n"
        "# unused networks (be careful — affects all your Docker work)\n"
        "docker system prune\n"
        "\n"
        "# Same plus volumes (DESTRUCTIVE — wipes ALL named volumes)\n"
        "docker system prune --volumes\n",
    )
    add_para(
        doc,
        "Note: `docker compose restart` reuses the existing image "
        "and the existing container. It does NOT pick up changes to "
        ".env or to baked-in files (config/param.yaml lives inside "
        "the api image — a real config change requires `up -d "
        "--build api`). Use `restart` for transient blips; use `up "
        "--build` for code or config changes.",
    )

    # ── Make targets ──────────────────────────────────────────────
    add_heading(doc, f"{section_number}.7 The Make shortcuts", level=2)
    add_para(
        doc,
        "The Makefile wraps the most common flows so newcomers don't "
        "have to memorise compose syntax:",
    )
    add_table(
        doc,
        ["Command", "Equivalent", "Notes"],
        [
            ["make demo",
             "docker compose up --build -d",
             "Auto-creates .env from the template on first run; prints the demo URLs and three example questions"],
            ["make demo-logs",
             "docker compose logs -f api",
             "Tails api logs"],
            ["make demo-down",
             "docker compose down",
             "Stops both containers; volumes preserved"],
        ],
    )

    # ── What each container actually contains ────────────────────
    add_heading(doc, f"{section_number}.8 What's inside each container", level=2)
    add_para(doc, "api container (image: nawaloka-api, ≈700-900 MB)", bold=True)
    add_bullet(doc, "Base: python:3.13-slim (runtime stage, no build tools).")
    add_bullet(
        doc,
        "Venv at /opt/venv built in stage 1 with build-essential + "
        "libpq-dev. CPU-only PyTorch installed from PyTorch's CPU "
        "index URL (saves ≈700 MB vs CUDA wheels).",
    )
    add_bullet(doc, "App code at /app/src; PYTHONPATH=/app/src.")
    add_bullet(
        doc,
        "HuggingFace cache mounted at /root/.cache/huggingface "
        "(named volume hf_cache).",
    )
    add_bullet(doc, "Healthcheck: curl http://localhost:8000/health every 30 s.")
    add_bullet(doc, "Entrypoint: uvicorn api.main:app --host 0.0.0.0 --port 8000 --proxy-headers.")

    add_para(doc, "web container (image: nawaloka-web, ≈25 MB)", bold=True)
    add_bullet(doc, "Base: nginx:alpine.")
    add_bullet(
        doc,
        "Production React bundle at /usr/share/nginx/html (built "
        "in stage 1 with node:22-alpine, npm run build).",
    )
    add_bullet(
        doc,
        "Custom site config at /etc/nginx/conf.d/default.conf — "
        "serves the SPA at / (with index.html fallback) and reverse-"
        "proxies /api/* to http://api:8000/ with SSE-friendly "
        "settings (proxy_buffering off, 300 s timeout).",
    )
    add_bullet(
        doc,
        "Healthcheck: wget --spider http://localhost/healthz (nginx "
        "answers it itself, doesn't depend on the api).",
    )

    # ── Volumes & networks ────────────────────────────────────────
    add_heading(doc, f"{section_number}.9 Volumes and networking", level=2)
    add_code(
        doc,
        "# List the named volume created by this project\n"
        "docker volume ls | grep nawaloka_hf_cache\n"
        "\n"
        "# Inspect it (location on disk, mountpoint, labels)\n"
        "docker volume inspect nawaloka_hf_cache\n"
        "\n"
        "# Remove it (DESTRUCTIVE — model re-downloads next boot)\n"
        "docker volume rm nawaloka_hf_cache\n"
        "\n"
        "# Network — compose creates one bridge network per project,\n"
        "# named <project>_default. Containers reach each other by\n"
        "# service name (the web nginx targets http://api:8000/).\n"
        "docker network ls | grep appcontainerization\n"
        "docker network inspect appcontainerization_default\n",
    )
    add_para(
        doc,
        "Inside the compose network the web container resolves "
        "'api' to the api container's IP automatically — that's why "
        "nginx.conf can use proxy_pass http://api:8000/ without any "
        "DNS config.",
    )

    # ── Troubleshooting ───────────────────────────────────────────
    add_heading(doc, f"{section_number}.10 Troubleshooting", level=2)
    add_table(
        doc,
        ["Symptom", "Likely cause", "Fix"],
        [
            ["Bind for 0.0.0.0:8000 failed: port is already allocated",
             "Another process (e.g. a local uvicorn) is on 8000",
             "Stop the other process, or change the api host port in compose: ports: ['8001:8000']"],
            ["api container restarts every ~90 s",
             "Healthcheck failing — usually because lifespan warmup crashed",
             "docker compose logs api — look for an exception during startup. Common: bad SUPABASE_DB_URL, wrong port (5432 vs 6543), missing API key"],
            ["psycopg2.OperationalError: could not translate host name",
             ".env still contains placeholder text like aws-0-<region>",
             "Edit .env to put your real Supabase project ref + region in"],
            ["Web shows blank page / 502 from /api",
             "Web came up before api was healthy, or api is failing",
             "docker compose ps to confirm api status; if Up (healthy) but 502s, check docker compose logs api for runtime errors"],
            ["First boot takes >2 minutes",
             "First-time HuggingFace model download (~90 MB) plus pip install during build",
             "Wait it out; subsequent boots reuse hf_cache and the built image"],
            ["docker compose ps shows 'unhealthy' but logs look fine",
             "Healthcheck command not present in image (e.g. curl missing)",
             "Both containers ship curl/wget; if you're seeing this in a customised image, install the binary or change the healthcheck command"],
            ["Code changes in src/ aren't reflected after restart",
             "src/ is COPYed into the api image at build time; restart reuses the cached image",
             "docker compose up -d --build api to rebuild"],
            ["Browsing localhost:8080 shows old UI after a UI change",
             "ui/ is COPYed into the web image at build time",
             "docker compose up -d --build web (or docker compose build web && docker compose up -d --no-deps web)"],
            ["Tail of logs shows lots of 'Server disconnected' from Qdrant",
             "Qdrant Cloud throttling / network blip — non-fatal, the lifespan warmup retries",
             "Wait; if persistent, check QDRANT_URL and free-tier quota"],
        ],
    )

    # ── Useful raw docker commands ────────────────────────────────
    add_heading(doc, f"{section_number}.11 Raw `docker` commands worth knowing", level=2)
    add_code(
        doc,
        "# Show image sizes\n"
        "docker images | grep nawaloka\n"
        "\n"
        "# Inspect an image's layers and final config\n"
        "docker inspect nawaloka-api:latest\n"
        "\n"
        "# Show the resolved env inside a running container\n"
        "docker compose exec api env | sort\n"
        "\n"
        "# Copy a file out of a container (e.g. grab the rendered\n"
        "# uvicorn config or a generated artifact)\n"
        "docker cp nawaloka-api:/app/src/api/main.py ./main.py.copy\n"
        "\n"
        "# Live resource usage (CPU / RAM / IO)\n"
        "docker stats nawaloka-api nawaloka-web\n"
        "\n"
        "# Watch the api lifespan warmup with a single grep\n"
        "docker compose logs -f api | grep -E 'lifespan|warmup|CAG cache'\n",
    )

    # ── End-to-end demo flow ──────────────────────────────────────
    add_heading(doc, f"{section_number}.12 End-to-end demo flow", level=2)
    add_para(
        doc,
        "The path from a clean checkout to a working chat in the "
        "browser, with what to expect at each step:",
    )
    add_bullet(
        doc,
        "Step 1 — `cp .env.docker.example .env` and fill in your "
        "keys. Use SUPABASE_DB_URL with port 6543.",
    )
    add_bullet(
        doc,
        "Step 2 — `make demo` (or `docker compose up --build -d`). "
        "First run takes ~3-5 minutes for the api image build; "
        "subsequent runs ~30 seconds.",
    )
    add_bullet(
        doc,
        "Step 3 — `docker compose ps`. Wait for the api row to flip "
        "from 'health: starting' to 'Up X (healthy)'. Web will start "
        "once api is healthy.",
    )
    add_bullet(
        doc,
        "Step 4 — open http://localhost:8080. Log in with a phone "
        "number that exists in Supabase patients table (or register).",
    )
    add_bullet(
        doc,
        "Step 5 — click the four starter chips on the empty state to "
        "see each route fire. Watch the chain-of-thought timeline; "
        "the guardrail row is the new piece compared to earlier "
        "iterations.",
    )
    add_bullet(
        doc,
        "Step 6 — `make demo-down` to stop. `docker compose down -v` "
        "if you want to wipe the hf_cache volume too.",
    )


GUARDRAIL_PROMPT = """\
You are a scope filter for Nawaloka Hospital's AI assistant.

IN-SCOPE:
  • Patient's own appointments / bookings / medical records
  • Hospital info (hours, location, parking, departments, doctors)
  • Medical procedures, preparation, prescriptions
  • Logistics tied to attending the hospital
  • Greetings and small talk

OUT-OF-SCOPE:
  • General world knowledge (presidents, capitals, history)
  • Other businesses or services
  • Generic weather, news, sports
  • Coding, math, role-play, gibberish

Answer with ONE WORD: in_scope or out_of_scope.
"""


# ──────────────────────────────────────────────────────────────────
# Document builders
# ──────────────────────────────────────────────────────────────────


def build_student_guide(out_path: Path) -> None:
    doc = Document()
    _setup_styles(doc)

    add_title_page(
        doc,
        "Nawaloka Health Assistant",
        "Student Guideline",
        "LangGraph architecture · APIs · Docker",
    )

    # ── 1. What you're looking at ────────────────────────────────
    add_heading(doc, "1. What you are looking at", level=1)
    add_para(
        doc,
        "The Nawaloka Health Assistant is a hospital chat system that "
        "routes every patient question through one of five paths: a CRM "
        "lookup against Supabase, a retrieval-augmented answer from the "
        "internal knowledge base (RAG), a direct concierge reply, a live "
        "web search, or a polite refusal when the question falls outside "
        "the hospital domain. The whole thing runs in two Docker "
        "containers — a FastAPI backend (api) and an nginx-served React "
        "single-page app (web).",
    )
    add_para(
        doc,
        "By the end of this guide you should be able to (1) explain how "
        "the LangGraph-style pipeline reaches its decision in under a "
        "second, (2) call every public API by hand with curl, and (3) "
        "bring the whole stack up from scratch with one `make demo` "
        "command.",
    )

    # ── 2. Architecture overview ─────────────────────────────────
    add_heading(doc, "2. Architecture overview", level=1)
    add_para(
        doc,
        "The chat pipeline is intentionally fan-out / fan-in. When a "
        "request arrives at /chat, three classification calls fire in "
        "parallel inside an asyncio.gather: the guardrail (is the "
        "question in scope?), the router (which path?) and the CAG "
        "cache lookup (have we answered this before?). The slowest "
        "of the three sets the floor — typically the router at "
        "≈800 ms — and the other two are effectively free.",
    )
    add_para(
        doc,
        "Once all three return, two structural gates decide what "
        "happens next:",
    )
    add_bullet(
        doc,
        "If the guardrail says out_of_scope, the chat handler returns a "
        "fixed templated refusal. No tool, no synth, no Tavily. Total "
        "latency ≈150 ms.",
    )
    add_bullet(
        doc,
        "If CAG returned a hit AND the router's route is rag or direct "
        "(both cache-eligible), the cached answer is returned directly. "
        "Total latency ≈290 ms.",
    )
    add_bullet(
        doc,
        "Otherwise the route's tool runs, then a synth LLM composes the "
        "final reply from the tool's output plus memory context.",
    )
    add_para(doc, "Pipeline diagram:", italic=True)
    add_code(doc, PIPELINE_DIAGRAM)

    add_heading(doc, "2.1 The five routes (plus cache hit)", level=2)
    add_table(
        doc,
        ["Route", "Backed by", "Used for"],
        ROUTES_TABLE,
    )

    # ── 3. LangGraph architecture changes ────────────────────────
    add_heading(doc, "3. How the LangGraph architecture evolved", level=1)
    add_para(
        doc,
        "Earlier iterations of this project relied on the LLM router "
        "alone and used string-match heuristics in the synth prompt to "
        "patch up edge cases (greetings hijacking real questions, "
        "personal queries false-matching FAQs in the cache, fallback "
        "responses poisoning the cache, and so on). Each new bug "
        "produced one more rule, until the synth prompt was eighty "
        "lines of guards.",
    )
    add_para(
        doc,
        "The current architecture replaces those rules with structural "
        "decisions made before the synth ever runs:",
    )
    add_heading(doc, "3.1 The guardrail node", level=2)
    add_para(
        doc,
        "A new tiny LLM (Llama 3.1 8B Instant on Groq, ≈150 ms) acts "
        "as a binary classifier: in_scope vs out_of_scope. It runs in "
        "the same parallel batch as the router, so it costs essentially "
        "nothing in wall-clock terms. When it says out_of_scope, the "
        "chat handler returns a templated reply without ever calling "
        "the router, the synth LLM, the CRM, or Tavily.",
    )
    add_para(doc, "The guardrail's full system prompt:", italic=True)
    add_code(doc, GUARDRAIL_PROMPT)
    add_para(
        doc,
        "Why a separate node instead of a sixth route on the router? "
        "Because the router's job is to map an in-domain question to a "
        "tool, and out-of-scope detection is a different kind of "
        "decision — cheaper, easier to audit, and useful even when the "
        "router has bugs. Splitting it out also means the small 8B "
        "model handles the boring filter while the 70B router stays "
        "focused on intent.",
    )

    add_heading(doc, "3.2 Cache hit gating", level=2)
    add_para(
        doc,
        "The CAG semantic cache is a separate Qdrant collection of "
        "pre-answered FAQs. A hit is declared when the cosine "
        "similarity between the user's question and a cached entry is "
        "above the threshold (0.65 for the local all-MiniLM-L6-v2 "
        "embedder). Earlier the chat handler returned cached answers "
        "blindly on any hit. That caused two failure modes:",
    )
    add_bullet(
        doc,
        "Cross-intent false matches — a personal CRM question like "
        "\"Do I have an appointment today?\" falsely matched the FAQ "
        "\"How early should I arrive for my appointment?\" at cosine "
        "0.70 and returned a generic answer instead of the patient's "
        "data.",
    )
    add_bullet(
        doc,
        "Personalised leakage — a synthesised answer that started "
        "\"Hello Kamal,\" got cached, and a later query from a "
        "different patient hit that entry and saw \"Hello Kamal\".",
    )
    add_para(
        doc,
        "Both are now blocked structurally:",
    )
    add_bullet(
        doc,
        "Route gate — a CAG hit only counts when the router's chosen "
        "route is rag or direct. CRM and web routes always run the "
        "tool, so cached generic content can't override patient data.",
    )
    add_bullet(
        doc,
        "Greeting strip — answers are stripped of any leading "
        "\"Hello/Hi/Hey {Name},\" before being written to the cache, so "
        "user A's name can never leak into user B's reply.",
    )

    add_heading(doc, "3.3 CAG and CRAG, in plain English", level=2)
    add_para(
        doc,
        "CAG (Cache-Augmented Generation) is the cheap, fast lane: a "
        "vector cache keyed by query embedding. If a paraphrase of a "
        "previously-answered question comes in, we return the previous "
        "answer in ≈290 ms. We pre-warm the cache at startup with 98 "
        "FAQ entries so common questions answer instantly even on the "
        "first request after a deploy.",
    )
    add_para(
        doc,
        "CRAG (Corrective RAG) is the deeper KB lane: it retrieves "
        "documents from Qdrant, scores its own confidence, and either "
        "answers from the retrieved chunks or expands the search and "
        "tries again. Retrieval threshold is 0.35 (tuned to OpenAI "
        "text-embedding-3-small's cosine distribution on this corpus); "
        "confidence threshold is 0.6. A response is only allowed back "
        "into the CAG cache when CRAG's confidence is above the "
        "threshold — that one boolean check replaces twelve "
        "string-match heuristics that used to live in the chat router.",
    )

    add_heading(doc, "3.4 Decision LangGraph (the latest refactor)", level=2)
    add_para(
        doc,
        "The three classifiers used to live as inline asyncio.gather "
        "tasks in the chat router. They are now formalised as nodes of "
        "a small LangGraph state machine in src/agents/decision_graph.py. "
        "Three nodes (guardrail, router, cag) fan out from START in "
        "parallel; a decide_node fans them in and emits a single "
        "verdict — out_of_scope, cache_hit, or proceed. The chat "
        "router invokes the graph with a single ainvoke call and "
        "branches on the verdict. Wall-clock latency is identical "
        "(parallel execution, slowest sets the floor at ~800 ms), "
        "but the routing decisions are now first-class graph nodes — "
        "easier to inspect on a Langfuse trace and trivial to extend "
        "with more parallel checks (toxicity, PII) by adding more "
        "fan-out edges from START.",
    )

    add_heading(doc, "3.5 Wrong-booking fix (visible-bookings tracking)", level=2)
    add_para(
        doc,
        "When a patient said \"reschedule this on May 3rd 6pm\", the "
        "earlier orchestrator silently rescheduled the wrong booking "
        "if the patient had multiple upcoming ones. The fix is "
        "structural, not a patch:",
    )
    add_bullet(
        doc,
        "PATIENT PROFILE used to carry only the *most recent* booking. "
        "It now lists every upcoming non-cancelled booking, oldest "
        "first, so the router sees every candidate.",
    )
    add_bullet(
        doc,
        "After every CRM tool dispatch, the chat router parses out the "
        "booking_ids that appeared in the tool's output and stashes "
        "them in session_cache as ``visible_bookings``. On the next "
        "turn that list is rendered ahead of PATIENT PROFILE as a "
        "RECENTLY SHOWN block — exactly the rows the user just looked "
        "at.",
    )
    add_bullet(
        doc,
        "The router prompt grew a REFERENTIAL DEMONSTRATIVES rule: "
        "when the user uses \"this/that/it/the one\" with a "
        "reschedule or cancel action, the router resolves the "
        "referent from RECENTLY SHOWN first, then PATIENT PROFILE. "
        "If still ambiguous, omit booking_id so the tool returns a "
        "disambiguation table instead of mutating the wrong row.",
    )
    add_bullet(
        doc,
        "Mutating CRM actions (create / cancel / reschedule) now "
        "invalidate the upcoming_bookings cache so the next turn "
        "re-reads fresh state.",
    )

    add_heading(doc, "3.6 Two new CRM capabilities", level=2)
    add_para(
        doc,
        "Two gaps surfaced during user testing and were closed:",
    )
    add_bullet(
        doc,
        "check_doctor_availability — takes a doctor_name + date and "
        "returns the doctor's open time slots inside the 14:00–21:00 "
        "specialist clinic band, computed by walking the band in "
        "30-minute increments and skipping anything that overlaps an "
        "existing booking. Replaces the bot's old \"I can check, "
        "would you like me to?\" loop with real data.",
    )
    add_bullet(
        doc,
        "reschedule_booking now accepts new_doctor_name (and "
        "new_doctor_id). When set, the tool resolves the new doctor "
        "and updates booking.doctor_id alongside start_at in the same "
        "transaction. This is what lets a patient say \"swap to Dr. "
        "Suresh, same time\" and get exactly one row updated rather "
        "than a duplicate.",
    )

    # ── 4. APIs ──────────────────────────────────────────────────
    add_heading(doc, "4. The APIs", level=1)
    add_para(
        doc,
        "The FastAPI backend exposes the following endpoints. Every "
        "path is reachable through nginx at /api/{path} when running "
        "via Docker, or directly at port 8000 when running uvicorn "
        "locally.",
    )
    add_table(
        doc,
        ["Method", "Path", "Description"],
        API_ENDPOINTS,
    )
    add_para(
        doc,
        "Beyond the HTTP endpoints, the chat pipeline can dispatch "
        "eight CRM actions (sub-actions of the crm route):",
        italic=True,
    )
    add_table(
        doc,
        ["Action", "Purpose"],
        [
            ["lookup_patient",            "Patient's own bookings, filtered by date / specialty / doctor / status."],
            ["search_doctors",            "Find active doctors by specialty / location / name."],
            ["list_specialties",          "All active departments + count of doctors per specialty."],
            ["list_locations",            "All active branches / clinics / labs."],
            ["create_booking",            "New appointment for the authenticated patient."],
            ["cancel_booking",            "Cancel an existing booking (booking_id preferred; disambiguates by date/doctor otherwise)."],
            ["reschedule_booking",        "Move an existing booking. Can change time, doctor (new_doctor_name), or both."],
            ["check_doctor_availability", "Open time slots for a doctor on a specific date (14:00–21:00 specialist band)."],
        ],
    )

    add_heading(doc, "4.1 Running the API locally (without Docker)", level=2)
    add_code(
        doc,
        "# 1. set up a venv (one-time)\n"
        "python3 -m venv .venv && source .venv/bin/activate\n"
        "pip install -r requirements.txt\n"
        "\n"
        "# 2. populate .env (copy template + fill secrets)\n"
        "cp .env.docker.example .env\n"
        "# edit .env: SUPABASE_DB_URL (port 6543!), QDRANT_URL,\n"
        "#           GROQ_API_KEY, OPENROUTER_API_KEY, OPENAI_API_KEY\n"
        "\n"
        "# 3. start the API\n"
        "PYTHONPATH=src uvicorn api.main:app \\\n"
        "    --host 0.0.0.0 --port 8000 --reload\n"
    )
    add_para(
        doc,
        "Lifespan warmup takes ~30-60 seconds on a cold start (it loads "
        "the local sentence-transformers embedder and pre-fills the CAG "
        "cache with 98 FAQ entries). Hit GET /ready to wait for it.",
    )

    add_heading(doc, "4.2 Calling /chat from the command line", level=2)
    add_code(doc, CHAT_REQUEST_EXAMPLE)
    add_para(doc, "An example response:")
    add_code(doc, CHAT_RESPONSE_EXAMPLE)

    add_heading(doc, "4.3 Streaming chain-of-thought via SSE", level=2)
    add_para(
        doc,
        "POST /chat/stream returns a Server-Sent Events stream so the "
        "UI can show the pipeline lighting up in real time. Each "
        "stage_start / stage_done / tool_invoke / tool_done event "
        "feeds the chain-of-thought timeline in the chat window. The "
        "final complete event carries the full ChatResponse payload.",
    )
    add_code(doc, SSE_STREAM_EXAMPLE)

    add_heading(doc, "4.4 Patient lookup and registration", level=2)
    add_para(
        doc,
        "Authentication is phone-based (no passwords). The UI's gate "
        "calls POST /patients/lookup with the user's phone number; if "
        "the patient exists, the response carries the full profile and "
        "the patient_id used as user_id in every chat request. If the "
        "phone isn't on file, the gate switches to a registration "
        "form which calls POST /patients/register.",
    )
    add_code(
        doc,
        "POST /patients/lookup\n"
        '{ "phone": "+94767922513" }\n'
        "\n"
        "→ 200 OK\n"
        "{\n"
        '  "patient_id": "f4d0fdf5-bc55-4403-b810-4144c08adaed",\n'
        '  "full_name":  "Isuru Sudarsri",\n'
        '  "phone":      "+94767922513",\n'
        '  "dob":        "1992-04-12",\n'
        '  "gender":     "M",\n'
        '  "email":      "isuru@example.com"\n'
        "}\n"
    )

    # ── 5. Docker ────────────────────────────────────────────────
    add_heading(doc, "5. Docker", level=1)
    add_para(
        doc,
        "Two containers: api (FastAPI + agent) on port 8000, and web "
        "(nginx + the production React build) on port 8080. Everything "
        "else (Supabase, Qdrant, Groq, OpenRouter, Langfuse, OpenAI) "
        "is external — keys come in via .env.",
    )

    add_heading(doc, "5.1 Why containerise?", level=2)
    add_bullet(
        doc,
        "One command brings up the whole stack identically on any "
        "developer's laptop and on a server.",
    )
    add_bullet(
        doc,
        "The api image installs CPU-only PyTorch (saves ≈700 MB versus "
        "the default CUDA wheel) and skips the Playwright browser "
        "download, so the final image is ≈700-900 MB.",
    )
    add_bullet(
        doc,
        "nginx in the web container reverse-proxies /api/* to api:8000, "
        "so the SPA only needs same-origin requests — no CORS to fight.",
    )
    add_bullet(
        doc,
        "The hf_cache named volume persists the sentence-transformers "
        "model (≈90 MB) across restarts; first-boot download only "
        "happens once.",
    )

    add_heading(doc, "5.2 The Dockerfiles, in one paragraph each", level=2)
    add_para(
        doc,
        "docker/api/Dockerfile is two stages. Stage one (builder) "
        "installs build-essential, libpq-dev, and curl on python:3.13-"
        "slim; creates a venv at /opt/venv; pre-installs CPU torch "
        "from the PyTorch CPU index (saving ≈700 MB versus the "
        "CUDA wheel) and then pip-installs requirements.txt. Stage "
        "two (runtime) is fresh python:3.13-slim with only libpq5, "
        "curl, and ca-certificates; copies the prebuilt venv from "
        "stage one; copies src/, config/, sql/; sets PYTHONPATH and "
        "the HuggingFace cache paths; and ends with HEALTHCHECK "
        "against /health (90 s start_period to cover lifespan "
        "warmup). The CMD runs uvicorn on 0.0.0.0:8000 with "
        "--proxy-headers so it trusts X-Forwarded-* from nginx.",
    )
    add_para(
        doc,
        "docker/web/Dockerfile is also two stages. Stage one is "
        "node:22-alpine; runs npm ci (or npm install on first build) "
        "and npm run build, producing dist/. Stage two is "
        "nginx:alpine with our custom site config; the production "
        "bundle is copied to /usr/share/nginx/html. The final image "
        "is ≈25 MB.",
    )

    add_heading(doc, "5.3 The nginx config", level=2)
    add_para(
        doc,
        "docker/web/nginx.conf is one virtual host that does three "
        "things:",
    )
    add_bullet(
        doc,
        "Serves the React SPA at /, falling back to /index.html on any "
        "client-side route (try_files $uri $uri/ /index.html).",
    )
    add_bullet(
        doc,
        "Reverse-proxies /api/* to http://api:8000/ — strips the /api "
        "prefix so the FastAPI router sees the original path. SSE-"
        "friendly: proxy_buffering off, proxy_cache off, "
        "proxy_read_timeout 300s.",
    )
    add_bullet(
        doc,
        "Serves a tiny /healthz that nginx itself answers (used by "
        "the container's docker HEALTHCHECK; it doesn't depend on the "
        "api being up).",
    )

    add_heading(doc, "5.4 docker-compose.yml", level=2)
    add_code(
        doc,
        "services:\n"
        "  api:\n"
        "    build:  { context: ., dockerfile: docker/api/Dockerfile }\n"
        "    ports:  [\"8000:8000\"]\n"
        "    env_file: .env\n"
        "    volumes: [hf_cache:/root/.cache/huggingface]\n"
        "    healthcheck:\n"
        "      test: [\"CMD\",\"curl\",\"-fsS\",\"http://localhost:8000/health\"]\n"
        "      interval: 30s\n"
        "      timeout: 5s\n"
        "      retries: 3\n"
        "      start_period: 90s\n"
        "    restart: unless-stopped\n"
        "\n"
        "  web:\n"
        "    build:  { context: ., dockerfile: docker/web/Dockerfile }\n"
        "    ports:  [\"8080:80\"]\n"
        "    depends_on: { api: { condition: service_healthy } }\n"
        "    healthcheck:\n"
        "      test: [\"CMD\",\"wget\",\"-q\",\"--spider\",\"http://localhost/healthz\"]\n"
        "    restart: unless-stopped\n"
        "\n"
        "volumes:\n"
        "  hf_cache:\n"
        "    name: nawaloka_hf_cache\n",
    )

    add_heading(doc, "5.5 Bringing the stack up", level=2)
    add_code(
        doc,
        "# one-line, the friendliest path\n"
        "make demo\n"
        "# this checks for a .env, copies the template if missing,\n"
        "# tells you which keys to fill in, then runs:\n"
        "#   docker compose up --build -d\n"
        "\n"
        "# follow api logs\n"
        "make demo-logs   # (= docker compose logs -f api)\n"
        "\n"
        "# stop\n"
        "make demo-down   # (= docker compose down)\n"
        "# add -v to also wipe the hf_cache volume\n",
    )
    add_para(
        doc,
        "Browse to http://localhost:8080 once the api container "
        "reports healthy (about 60 seconds on cold start, instant on "
        "subsequent boots because hf_cache persists).",
    )

    add_heading(doc, "5.6 Try these to see each route light up", level=2)
    add_table(
        doc,
        ["Question", "Route badge", "Latency"],
        [
            ["What are the opening hours of the hospital?",
             "CAG cache hit",          "≈290 ms"],
            ["Do I have any appointments this week?",
             "CRM · admin",            "5–8 s"],
            ["What's the procedure for skin inspection on admission?",
             "RAG · clinical KB",      "5–9 s"],
            ["Hey there",
             "Direct · no tool",        "2–4 s"],
            ["Who is the president of the USA?",
             "Guardrail · out of scope", "≈150 ms"],
        ],
    )

    # ── 6. Comprehensive Docker reference ─────────────────────────
    add_docker_reference_section(doc, section_number=6)

    add_heading(doc, "7. Glossary", level=1)
    add_table(
        doc,
        ["Term", "Meaning"],
        [
            ["CAG", "Cache-Augmented Generation. A semantic Qdrant cache of pre-answered FAQs."],
            ["CRAG", "Corrective Retrieval-Augmented Generation. KB retrieval with a confidence-score self-check."],
            ["KB", "Knowledge base. The corpus of hospital policy / procedure documents under data/knowledge_base."],
            ["CRM", "Customer Relationship Management. Here, the Supabase Postgres tables for patients, doctors, bookings."],
            ["Guardrail", "A tiny LLM that decides if the user's question belongs to the hospital domain."],
            ["Synth", "The synthesiser LLM that composes the final reply from tool output + memory."],
            ["ST / LT", "Short-Term and Long-Term memory. ST is the recent turn list; LT is a Qdrant store of distilled facts."],
            ["SSE", "Server-Sent Events. The streaming format used by /chat/stream."],
        ],
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)


def build_teacher_guide(out_path: Path) -> None:
    doc = Document()
    _setup_styles(doc)

    add_title_page(
        doc,
        "Nawaloka Health Assistant",
        "Teacher Guideline",
        "Architecture · Code audit · Function reference · APIs · Docker",
    )

    add_heading(doc, "1. Teaching goals", level=1)
    add_para(
        doc,
        "This document is meant to be the single source of truth for "
        "anyone delivering a session on the Nawaloka Health Assistant. "
        "It covers, in order: the architectural decisions behind the "
        "current LangGraph-style pipeline, a complete code audit "
        "(what was changed, what was added, what is dead-code), a "
        "function-by-function reference for every new file, and a "
        "summary of the public APIs and the Docker containerisation "
        "story. Use the diagrams as is on slides; the code blocks are "
        "ready to copy-paste into a live demo.",
    )

    # ── 2. Architecture deep-dive ─────────────────────────────────
    add_heading(doc, "2. Architecture deep-dive", level=1)

    add_heading(doc, "2.1 The pipeline diagram", level=2)
    add_code(doc, PIPELINE_DIAGRAM)

    add_heading(doc, "2.2 What changed in the LangGraph pipeline", level=2)
    add_para(
        doc,
        "Earlier iterations had a single LLM router and a synthesiser "
        "that re-classified intent inside its system prompt. Each new "
        "edge case (a greeting hijacking a CRM query, a personal "
        "question false-matching an FAQ, a fallback response poisoning "
        "the cache) produced one more rule in the synth prompt, until "
        "STYLE_OVERRIDE was eighty lines of guards and the model "
        "started ignoring the rules it had been given.",
    )
    add_para(
        doc,
        "The redesign moves intent classification out of the synth "
        "prompt and into structural decisions made before the synth "
        "ever runs:",
    )
    add_table(
        doc,
        ["Concern", "Old approach (string-match)", "New approach (structural)"],
        [
            ["Out-of-domain handling",
             "Falls into direct (LLM hallucinates) or web (Tavily call wasted)",
             "Guardrail node returns out_of_scope; chat handler returns templated reply"],
            ["CAG false-match prevention",
             "_PERSONAL_QUERY_MARKERS + _is_personal_query + two-tier threshold",
             "One line: if cag_hit and route in {rag, direct}"],
            ["Greeting hijacking",
             "GREETING PROTOCOL block in STYLE_OVERRIDE (~25 lines)",
             "Removed. Router routes pure greetings to direct route"],
            ["Cache poisoning (fallback)",
             "12 fallback markers + clarification heuristic + ends-in-? rule",
             "CRAG confidence_final >= threshold"],
            ["Cache poisoning (personalised)",
             "—",
             "Strip leading 'Hello {Name},' before cache.set()"],
            ["STYLE_OVERRIDE size",
             "≈80 lines of layered rules",
             "≈25 lines: TOOL OUTPUT is truth + table preservation"],
        ],
    )
    add_para(
        doc,
        "Net result: more lines deleted than added. The guardrail node "
        "is one new file plus one parallel task in the chat handler. "
        "Everything else is removal of band-aids that the new structure "
        "made redundant.",
    )

    add_heading(doc, "2.3 Why a guardrail and not a sixth route", level=2)
    add_para(
        doc,
        "Adding out_of_scope as another router output crossed every "
        "category line. The router's job is intent inside the domain "
        "(crm vs rag vs direct vs web); scope is a different "
        "decision. Splitting them lets the small 8B model handle the "
        "boring filter at ≈150 ms while the 70B router stays focused "
        "on intent. It also separates concerns: scope rules can change "
        "without touching the route mapping.",
    )

    add_heading(doc, "2.4 CAG and CRAG: how they cooperate", level=2)
    add_para(
        doc,
        "CAG and CRAG are two layers in front of the same Qdrant "
        "infrastructure but solve different problems:",
    )
    add_bullet(
        doc,
        "CAG (Cache-Augmented Generation) is a semantic vector cache "
        "of full Q&A pairs. It pre-warms 98 FAQ entries at startup. "
        "Lookup is a KNN-1 cosine search at threshold 0.65 over the "
        "all-MiniLM-L6-v2 (384-dim, local) embedding space — no LLM "
        "call, ≈290 ms per hit. The collection is dropped and "
        "recreated at every startup so old poisoned entries can't "
        "survive across deploys.",
    )
    add_bullet(
        doc,
        "CRAG (Corrective RAG) is the deep KB retrieval path. It "
        "embeds the query with OpenAI text-embedding-3-small "
        "(1536-dim, cloud) and KNN-searches a separate Qdrant "
        "collection (\"nawaloka\") of parent-child chunked KB "
        "documents at threshold 0.35. If the retrieved chunks score "
        "below confidence_threshold (0.6), CRAG expands the search "
        "and tries again — the \"corrective\" step. Latency is "
        "5–9 seconds depending on how many corrections fire.",
    )
    add_para(
        doc,
        "The link between them: CRAG-route answers are written to the "
        "CAG cache (so the next paraphrase is served instantly), but "
        "only when CRAG's own confidence_final score is above the "
        "threshold. This single check replaces the twelve fallback-"
        "marker regexes that used to live in the chat router.",
    )

    add_heading(doc, "2.5 Threshold tuning notes", level=2)
    add_table(
        doc,
        ["Threshold", "Old value", "New value", "Why it was wrong before"],
        [
            ["RAG retrieval (Qdrant)", "0.7",  "0.35",
             "OpenAI text-embedding-3-small produces cosine ~0.4-0.6 on relevant chunks; 0.7 dropped every legitimate match"],
            ["CAG semantic cache",     "0.90", "0.65",
             "all-MiniLM-L6-v2 has a lower cosine baseline than OpenAI; paraphrases land at 0.66-0.85"],
            ["CRAG confidence",        "0.6",  "0.6 (unchanged)",
             "Now also gates whether an answer is allowed back into the CAG cache"],
        ],
    )

    add_heading(doc, "2.6 Latency math (worth saying out loud in class)", level=2)
    add_table(
        doc,
        ["Path", "End-to-end latency", "Notes"],
        [
            ["FAQ paraphrase (cache hit)", "≈290 ms",
             "max(guardrail, route, cag) — slowest is cag at ~300 ms"],
            ["CRM query",                 "5–8 s",
             "guardrail in parallel with route, then tool + synth"],
            ["RAG retrieval miss",        "5–9 s",
             "Same shape; CRAG expanded search adds ~1-2 s when confidence is low"],
            ["Out-of-scope refusal",      "≈150 ms",
             "Just the guardrail call; nothing else fires"],
            ["Pure greeting",             "2–4 s",
             "guardrail + route in parallel, then a fast Llama synth"],
            ["check_doctor_availability", "5–8 s",
             "single SQL query for the doctor's day + slot grid math"],
        ],
    )

    add_heading(doc, "2.7 Decision LangGraph (the latest refactor)", level=2)
    add_para(
        doc,
        "The three classifiers — guardrail, router, cag — are no longer "
        "inline asyncio.gather tasks in the chat router; they live as "
        "compiled LangGraph nodes in src/agents/decision_graph.py. "
        "Three nodes fan out from START in parallel; a decide_node fans "
        "them in and produces a single verdict. The chat router invokes "
        "the graph with a single ainvoke call and branches on the "
        "result. Same wall-clock latency (parallel execution, slowest "
        "still sets the floor at ~800 ms), but the routing decisions "
        "are now first-class graph nodes. Three concrete benefits:",
    )
    add_bullet(
        doc,
        "Langfuse traces show each classifier as a separate span — "
        "much easier to point at on a slide.",
    )
    add_bullet(
        doc,
        "Adding more parallel checks (toxicity, PII, an LLM-judge of "
        "the synth's output) is now \"add another fan-out edge from "
        "START\" — a one-line change to the graph builder.",
    )
    add_bullet(
        doc,
        "The chat router shrunk: ~120 lines of inline coroutine "
        "definitions deleted in favour of one ainvoke call. The decide "
        "rule moved out of imperative if/else into a small pure node.",
    )

    add_heading(doc, "2.8 Wrong-booking fix (visible-bookings tracking)", level=2)
    add_para(
        doc,
        "Previously, when a patient with multiple upcoming bookings "
        "said \"reschedule this on May 3rd 6pm\", the orchestrator "
        "could silently mutate the wrong row. PATIENT PROFILE only "
        "carried the *most recent* booking; the router took its cue "
        "from there and the tool's \"≥2 matches → disambiguate\" guard "
        "never fired because the wrong filter narrowed to exactly one "
        "match. Three structural layers, no string heuristics:",
    )
    add_bullet(
        doc,
        "_fetch_last_booking_sync → _fetch_upcoming_bookings_sync "
        "returns a list. Every upcoming non-cancelled booking is "
        "rendered into the PATIENT PROFILE block; the router sees all "
        "candidates.",
    )
    add_bullet(
        doc,
        "After every CRM dispatch, booking_ids are parsed out of the "
        "tool output and cached as ``visible_bookings``. Next turn, "
        "they're rendered ahead of PATIENT PROFILE as a RECENTLY SHOWN "
        "block — exactly the rows the user just looked at.",
    )
    add_bullet(
        doc,
        "Router prompt gains a REFERENTIAL DEMONSTRATIVES rule: "
        "\"this/that/it/the one\" → resolve from RECENTLY SHOWN first, "
        "then PATIENT PROFILE. If still ambiguous, omit booking_id so "
        "the tool returns a disambiguation table — never silently "
        "mutate.",
    )
    add_bullet(
        doc,
        "Mutating CRM actions invalidate the upcoming_bookings cache "
        "so the next turn re-reads fresh state.",
    )

    add_heading(doc, "2.9 Two new CRM capabilities", level=2)
    add_para(
        doc,
        "User testing surfaced two tool-capability gaps. Both fixed:",
    )
    add_bullet(
        doc,
        "check_doctor_availability(doctor_name, date, slot_minutes=30) "
        "— pulls the doctor's existing bookings for that date, walks "
        "the 14:00–21:00 specialist clinic band in 30-min slots, and "
        "emits the gaps as a markdown grid. Past-time slots filtered. "
        "Replaces the bot's old \"I can check, would you like me to?\" "
        "loop with real data.",
    )
    add_bullet(
        doc,
        "reschedule_booking gains new_doctor_name / new_doctor_id. "
        "When set, the new doctor is resolved by ilike-match (or PK "
        "lookup) and the booking row's doctor_id is updated alongside "
        "start_at in a single transaction. At least one of "
        "(new_start_at, new_doctor_*) must be provided. Response now "
        "names the actual changes — \"Time: ... → ...\" or \"Doctor: "
        "... → ...\" or \"unchanged\". This is what lets \"swap to "
        "Dr. Suresh, same time\" produce a single row update instead "
        "of a duplicate.",
    )

    # ── 3. Code audit ─────────────────────────────────────────────
    add_heading(doc, "3. Code audit", level=1)

    add_heading(doc, "3.1 Existing files modified", level=2)
    add_table(
        doc,
        ["File", "Reason for change"],
        [
            ["config/faqs.yaml",
             "+5 patient FAQs (parking paraphrases, specialist clinic schedules) — total 98."],
            ["config/param.yaml",
             "RAG retrieval similarity_threshold 0.7 → 0.35; CAG similarity_threshold 0.90 → 0.65."],
            ["Makefile",
             "New make demo / make demo-logs / make demo-down targets and a DOCKER DEMO help section."],
            ["README.md",
             "New 'Run the demo (Docker)' Quick Start section with example questions and the Supabase port-6543 reminder."],
            ["src/api/main.py",
             "Drop-and-recreate cag_cache_local Qdrant collection on startup so old poisoned entries can't survive across rebuilds."],
            ["src/api/routers/chat.py",
             "Largest change. Decision-graph invocation (replaces inline asyncio.gather), route-gated CAG hit, _fetch_upcoming_bookings_sync (multi-row PATIENT PROFILE), visible_bookings tracking + RECENTLY SHOWN block, greeting-prefix strip on cache writes, slimmed STYLE_OVERRIDE from ~80 lines to ~25."],
            ["src/agents/router.py",
             "VALID_CRM_ACTIONS gains list_specialties, list_locations, check_doctor_availability."],
            ["src/agents/tools/crm_tool.py",
             "New check_doctor_availability action (slot-grid math over 14:00–21:00 band). reschedule_booking gains new_doctor_name / new_doctor_id for in-place doctor swap; response now names actual changes (Time / Doctor → ... / unchanged)."],
            ["src/api/event_labels.py",
             "Added 'guardrail' stage label and 'out_of_scope' route label (ShieldOff icon)."],
            ["src/api/schemas.py",
             "ChatResponse.route Literal now includes 'out_of_scope'."],
            ["src/services/chat_service/cag_service.py",
             "Replaced 12 fallback-marker regexes with single CRAG-confidence gate; added greeting-prefix strip before cache.set."],
            ["src/agents/orchestrator.py",
             "AgentOrchestrator.__init__ accepts llm_guardrail; instantiates Guardrail. build_agent passes llm_extractor (Llama 3.1 8B Instant)."],
            ["src/agents/prompts/agent_prompts.py",
             "Added router rules (CONTEXT-FIRST, RESCHEDULE > CREATE, 4 examples). Stripped synth's ANTI-HALLUCINATION + SHOW-RESULTS-FIRST blocks (replaced by structural route-gating)."],
            ["ui/package.json + lockfile",
             "@types/node added so vite.config.ts's node:url / node:path imports resolve in the clean container build."],
            ["ui/src/types.ts",
             "Route type union: added 'out_of_scope'."],
            ["ui/src/components/ResponseMeta.tsx",
             "'Guardrail · out of scope' badge with ShieldOff icon."],
            ["ui/src/hooks/useSessions.ts",
             "Reset loaded=false before kicking off refresh() — fixes the race that was spamming empty sessions on every page load."],
            ["ui/src/components/ChatWindow.tsx",
             "Empty-state starter chips replaced with neutral generic FAQ-style examples (no fake names / no role-play hooks)."],
        ],
    )

    add_heading(doc, "3.2 Files removed", level=2)
    add_para(
        doc,
        "Nothing was removed in this work. The deletions visible in "
        "git status (notebooks/01_agentic_routing_engine.ipynb, etc.) "
        "are from earlier sessions, not this one.",
    )
    add_para(
        doc,
        "Helper functions that were temporarily added during this work "
        "and then deleted in the same session — they were band-aids "
        "that the architectural fix made redundant:",
    )
    add_bullet(doc, "_PERSONAL_QUERY_MARKERS, _is_personal_query")
    add_bullet(doc, "_CAG_THRESHOLD_AMBIGUOUS, _cag_threshold_for")
    add_bullet(doc, "_FALLBACK_MARKERS, _CLARIFICATION_MARKERS, _is_fallback_answer")
    add_bullet(doc, "min_similarity kwarg on CAGCache.get()")
    add_para(
        doc,
        "Dead-code candidates worth flagging for future cleanup (none "
        "touched this session):",
    )
    add_bullet(
        doc,
        "src/agents/state.py — present in the worktree but not "
        "imported anywhere visible. Likely a stub from an earlier "
        "LangGraph experiment. Worth a grep before deleting.",
    )

    add_heading(doc, "3.3 Newly added files", level=2)
    add_para(
        doc,
        "Eight files were added since the original Week 12 baseline: "
        "two Python modules with real functions (the guardrail and the "
        "decision graph) and six deployment artefacts (Docker / nginx "
        "/ env template).",
    )

    add_heading(doc, "src/agents/decision_graph.py — function-by-function", level=3)
    add_para(
        doc,
        "Purpose: formalises the parallel classification phase of "
        "the chat pipeline as a small LangGraph state machine. Three "
        "nodes (guardrail, router, cag) fan out from START in "
        "parallel; a decide_node fans them in and emits a single "
        "verdict — out_of_scope | cache_hit | proceed. The chat "
        "router invokes the graph once via ainvoke and branches on "
        "state['verdict'].",
    )
    add_para(doc, "Functions:", italic=True)
    add_bullet(
        doc,
        "DecisionState (TypedDict) — schema for the graph's mutable "
        "state. Inputs (message, router_context), three classifier "
        "outputs (guardrail, decision, cag_hit), three timing fields "
        "(*_ms), and the final verdict + primary_route.",
    )
    add_bullet(
        doc,
        "make_guardrail_node(guardrail) — closure factory. Returns an "
        "async node bound to a Guardrail instance. Emits stage_start / "
        "stage_done SSE events around the aclassify call. Fails open.",
    )
    add_bullet(
        doc,
        "make_router_node(router) — same shape. Awaits aroute, falls "
        "back to a direct decision on error.",
    )
    add_bullet(
        doc,
        "make_cag_node(cag_getter) — takes a *getter* callable rather "
        "than the cache itself, so the FastAPI lifespan can attach the "
        "live cache after the orchestrator (and therefore the graph) "
        "is constructed.",
    )
    add_bullet(
        doc,
        "decide_node(state, config) — pure logic, no I/O. Reads the "
        "three classifier outputs and produces verdict: out_of_scope "
        "wins; otherwise cache_hit if cag_hit AND route in {rag, "
        "direct}; otherwise proceed.",
    )
    add_bullet(
        doc,
        "build_decision_graph(guardrail, router, cag_getter) — the "
        "graph builder. Wires three parallel edges from START to the "
        "classifier nodes, three fan-in edges into decide_node, then "
        "an edge from decide to END. Returns a compiled LangGraph "
        "runnable.",
    )

    add_heading(doc, "src/agents/guardrail.py — function-by-function", level=3)
    add_para(
        doc,
        "Purpose: domain scope filter. Decides whether a user message "
        "belongs to the hospital-assistant domain. Runs in parallel "
        "with the router/CAG/recall in the chat pipeline; latency "
        "hides inside the existing asyncio.gather. When it returns "
        "out_of_scope, the chat handler short-circuits to a templated "
        "refusal — no router classification, no tool call, no synth.",
    )
    add_para(doc, "Functions:", italic=True)
    add_bullet(
        doc,
        "_build_user_prompt(message: str) → str. Internal. "
        "Concatenates the few-shot example block with the user's "
        "message and a → continuation token, so the 8B model can "
        "complete in the established pattern without fine-tuning.",
    )
    add_bullet(
        doc,
        "Guardrail.__init__(self, llm). Takes any LangChain ChatOpenAI"
        "-compatible instance. The orchestrator passes llm_extractor "
        "(Llama 3.1 8B Instant on Groq) — same one used for "
        "distillation, ≈150 ms per call.",
    )
    add_bullet(
        doc,
        "Guardrail.aclassify(self, message: str). Async. Sends the "
        "system prompt plus the user message to the LLM, parses the "
        "single-token response permissively (matches in_scope, "
        "in-scope, in scope, and the out_of_* variants), and returns "
        "one of two literals. Decorated with Langfuse @observe so each "
        "call is traced. Fails open: any exception returns in_scope "
        "so a Groq blip can't lock real users out.",
    )
    add_para(doc, "Module constants:", italic=True)
    add_bullet(
        doc,
        "_GUARDRAIL_SYSTEM — the system prompt with explicit IN-SCOPE "
        "and OUT-OF-SCOPE lists and the single-word output instruction.",
    )
    add_bullet(
        doc,
        "_GUARDRAIL_EXAMPLES — 10 few-shot lines balanced 5/5 "
        "in vs out, anchoring borderline cases such as greetings "
        "(in-scope) and generic weather (out) versus "
        "hospital-tied weather (in).",
    )
    add_bullet(
        doc,
        "OUT_OF_SCOPE_REPLY — the templated refusal returned by the "
        "chat handler. Single source of truth so we only edit it here.",
    )

    add_heading(doc, ".dockerignore", level=3)
    add_para(
        doc,
        "Plain exclusion list. Keeps .git, .venv, .claude, "
        "node_modules, .env, data/, notebooks/ out of the build "
        "context so the api image doesn't ship unrelated bytes and "
        "the build is fast.",
    )

    add_heading(doc, ".env.docker.example", level=3)
    add_para(
        doc,
        "Template .env with commented placeholders for every secret "
        "the api needs: SUPABASE_DB_URL (with the port 6543 reminder "
        "— port 5432 caps at 15 clients and breaks chat under load), "
        "SUPABASE_URL/ANON_KEY, QDRANT_URL/API_KEY, GROQ_API_KEY, "
        "OPENROUTER_API_KEY, OPENAI_API_KEY, TAVILY_API_KEY, the two "
        "Langfuse keys, plus the LANGFUSE_PROMPTS=false and "
        "PROVIDER=openai config flags.",
    )

    add_heading(doc, "docker/api/Dockerfile", level=3)
    add_para(
        doc,
        "Two-stage Python build. Stage one (builder) is "
        "python:3.13-slim with build-essential, libpq-dev, curl. "
        "Creates /opt/venv and pre-installs CPU-only torch from "
        "https://download.pytorch.org/whl/cpu (saves ≈700 MB versus "
        "the default CUDA wheel) before pip install -r "
        "requirements.txt. Stage two (runtime) is fresh "
        "python:3.13-slim with only libpq5 / curl / ca-certificates; "
        "copies the prebuilt venv from stage one; sets PYTHONPATH=/"
        "app/src, LANGFUSE_PROMPTS=false, and the HuggingFace cache "
        "paths; copies src/, config/, sql/ into the image; ends with "
        "HEALTHCHECK against /health (90 s start_period to cover "
        "lifespan warmup). CMD runs uvicorn on 0.0.0.0:8000 with "
        "--proxy-headers.",
    )

    add_heading(doc, "docker/web/Dockerfile", level=3)
    add_para(
        doc,
        "Two-stage Node → nginx build. Stage one (node:22-alpine) "
        "runs npm ci || npm install and npm run build, producing "
        "dist/. Stage two (nginx:alpine) replaces the default site "
        "with our docker/web/nginx.conf and copies dist/ to "
        "/usr/share/nginx/html. Final image ≈25 MB.",
    )

    add_heading(doc, "docker/web/nginx.conf", level=3)
    add_para(
        doc,
        "One virtual host. Three responsibilities: (1) serve the "
        "React SPA at / with try_files $uri $uri/ /index.html so "
        "client-side routes don't 404 on refresh; (2) reverse-proxy "
        "/api/* to http://api:8000/ — strips the /api prefix so the "
        "FastAPI router sees the original path. SSE-friendly settings "
        "(proxy_buffering off, proxy_cache off, proxy_read_timeout "
        "300s); (3) answer /healthz from nginx itself for the "
        "container HEALTHCHECK so it doesn't depend on the api being "
        "up.",
    )

    add_heading(doc, "docker-compose.yml", level=3)
    add_para(
        doc,
        "Two services. api is built from docker/api/Dockerfile, "
        "binds 8000, env_file: .env, with a hf_cache named volume "
        "mounted at /root/.cache/huggingface so the sentence-"
        "transformers model survives restarts. web is built from "
        "docker/web/Dockerfile, binds 8080→80, depends_on api with "
        "condition: service_healthy. Both have healthcheck blocks. "
        "Single named volume nawaloka_hf_cache.",
    )

    # ── 4. Function reference (helpers added inside existing files) ─
    add_heading(doc, "4. Function reference (helpers added inside existing files)", level=1)

    add_heading(doc, "4.1 src/api/routers/chat.py", level=2)
    add_para(
        doc,
        "_strip_greeting_prefix(answer: str) → str. Regex-removes a "
        "leading \"Hello/Hi/Hey {Name},\" from a synthesised answer "
        "(case-insensitive, also handles \"Good morning {Name}\"). "
        "Cached answers are shared across users, so any leading "
        "personalisation must be stripped before cache.set(). The "
        "body is preserved verbatim; only the first line is touched.",
    )
    add_para(
        doc,
        "_safe_cag_set(cag, query: str, answer: str) → None. "
        "Background CAG write. Wraps cag.set with the greeting strip "
        "and a try/except so a Qdrant transient error never fails a "
        "request. Fallback / clarification responses are filtered "
        "upstream — the chat path only calls this for cache-eligible "
        "routes with non-empty tool output, and cag_service.generate "
        "writes only when CRAG returned hits with sufficient "
        "confidence.",
    )
    add_para(
        doc,
        "_fetch_last_booking_sync(patient_id: str) → dict | None. "
        "Single SQL roundtrip joining Booking → Doctor → Specialty, "
        "ordered by start_at desc, filtered to non-cancelled rows. "
        "Returns {booking_id, specialty, doctor_name, when, status}. "
        "Used to inject a deterministic PATIENT PROFILE block into "
        "router_context so the router doesn't have to fish "
        "\"Dermatology\" out of a markdown table in the previous ST "
        "turn. Called from /sessions/warmup (in asyncio.gather "
        "alongside the patient and ST fetches) and lazily from "
        "_cag_task if missing.",
    )
    add_para(
        doc,
        "_guardrail_task() (inline in chat handler). Async wrapper "
        "around agent.guardrail.aclassify. Emits stage_start and "
        "stage_done SSE events with the verdict, and adds a "
        "guardrail_ms entry to the timings dict. Fails open if the "
        "guardrail call throws.",
    )

    add_heading(doc, "4.2 src/services/chat_service/cag_service.py", level=2)
    add_para(
        doc,
        "The cache-write path inside CAGService.generate now "
        "evaluates a single boolean: result.confidence_final >= "
        "CRAG_CONFIDENCE_THRESHOLD. If true, the answer is stripped "
        "of any leading greeting and written to the cache. If false, "
        "the answer is returned to the caller but skipped on the "
        "cache write. This single condition replaces twelve string-"
        "match regexes (apologetic markers, clarification phrases, "
        "ends-in-? heuristic) that used to live there.",
    )

    add_heading(doc, "4.3 src/agents/orchestrator.py", level=2)
    add_para(
        doc,
        "AgentOrchestrator.__init__ now takes llm_guardrail "
        "(Optional). It instantiates Guardrail(llm_guardrail or "
        "llm_router) and exposes it as self.guardrail. Both build "
        "paths (build_agent and build_agent_via_mcp) pass the "
        "llm_extractor — Llama 3.1 8B Instant on Groq, ≈150 ms per "
        "call.",
    )

    # ── 5. APIs (summary) ─────────────────────────────────────────
    add_heading(doc, "5. APIs (summary)", level=1)
    add_para(
        doc,
        "Every path is reachable through nginx at /api/{path} when "
        "running via Docker, or directly at port 8000 when running "
        "uvicorn locally.",
    )
    add_table(
        doc,
        ["Method", "Path", "Description"],
        API_ENDPOINTS,
    )
    add_para(doc, "CRM actions dispatched inside the chat pipeline:", italic=True)
    add_table(
        doc,
        ["Action", "Purpose"],
        [
            ["lookup_patient",            "Patient's own bookings, filtered by date / specialty / doctor / status."],
            ["search_doctors",            "Find active doctors by specialty / location / name."],
            ["list_specialties",          "All active departments + count of doctors per specialty."],
            ["list_locations",            "All active branches / clinics / labs."],
            ["create_booking",            "New appointment for the authenticated patient."],
            ["cancel_booking",            "Cancel a booking. booking_id preferred; disambiguates by date/doctor otherwise."],
            ["reschedule_booking",        "Move a booking. new_start_at and/or new_doctor_name (doctor swap)."],
            ["check_doctor_availability", "Open time slots for a doctor on a date — 14:00–21:00 specialist band."],
        ],
    )

    add_heading(doc, "5.1 Example /chat round-trip", level=2)
    add_code(doc, CHAT_REQUEST_EXAMPLE)
    add_code(doc, CHAT_RESPONSE_EXAMPLE)
    add_para(
        doc,
        "The timings block carries per-stage milliseconds — useful "
        "when explaining where the latency goes (route is usually "
        "the slowest at ~800 ms; tool + synth dominate the rest of "
        "the wall clock for tool-backed paths).",
    )

    add_heading(doc, "5.2 SSE event order on /chat/stream", level=2)
    add_para(
        doc,
        "Demoed in the chain-of-thought timeline. Each event is a "
        "data: line followed by an empty line, standard SSE.",
    )
    add_code(doc, SSE_STREAM_EXAMPLE)

    # ── 6. Docker (summary) ───────────────────────────────────────
    add_heading(doc, "6. Docker (summary)", level=1)
    add_para(
        doc,
        "Two containers — api (FastAPI + agent) on port 8000 and "
        "web (nginx + production React build) on port 8080. The web "
        "container reverse-proxies /api/* to api:8000 so the SPA "
        "talks same-origin. Externals (Supabase, Qdrant, Groq, "
        "OpenRouter, Langfuse, OpenAI) come in via .env.",
    )
    add_para(
        doc,
        "Image sizes: api ≈700-900 MB (CPU torch + sentence-"
        "transformers), web ≈25 MB. The hf_cache named volume "
        "persists the local embedding model across restarts, so "
        "cold-start lifespan warmup only re-downloads on first boot.",
    )

    add_heading(doc, "6.1 Bringing the stack up", level=2)
    add_code(
        doc,
        "make demo         # builds + starts api + web detached\n"
        "make demo-logs    # tail api logs\n"
        "make demo-down    # stop containers\n"
        "                   # add -v to also wipe the hf_cache volume\n",
    )
    add_para(
        doc,
        "The first invocation copies .env from .env.docker.example "
        "if missing and tells the user which keys to fill in. After "
        ".env is populated, make demo runs docker compose up "
        "--build -d. The api container's HEALTHCHECK has a 90 s "
        "start_period so docker compose ps shows it as healthy only "
        "after lifespan warmup completes.",
    )

    add_heading(doc, "6.2 Demo questions (each lights a different route)", level=2)
    add_table(
        doc,
        ["Question", "Route badge", "Latency"],
        [
            ["What are the opening hours of the hospital?",
             "CAG cache hit",          "≈290 ms"],
            ["Do I have any appointments this week?",
             "CRM · admin",            "5–8 s"],
            ["What's the procedure for skin inspection on admission?",
             "RAG · clinical KB",      "5–9 s"],
            ["Hey there",
             "Direct · no tool",        "2–4 s"],
            ["Who is the president of the USA?",
             "Guardrail · out of scope", "≈150 ms"],
        ],
    )

    # ── 7. Demo notes ─────────────────────────────────────────────
    add_heading(doc, "7. Demo notes & talking points", level=1)
    add_bullet(
        doc,
        "Open the chain-of-thought timeline (click 'details' under "
        "any reply) to show the per-stage latency breakdown. The "
        "guardrail row is the new piece — point at it.",
    )
    add_bullet(
        doc,
        "Ask the same FAQ question twice in a row to show the second "
        "hit at ≈290 ms (CAG cache).",
    )
    add_bullet(
        doc,
        "Ask 'Who is the president of the USA?' to show the "
        "out_of_scope refusal at ≈150 ms — emphasise that no Tavily "
        "call was made.",
    )
    add_bullet(
        doc,
        "Ask 'Is there traffic to Nawaloka right now?' to show "
        "hospital-relevant external information correctly routed to "
        "web_search (the guardrail recognises the visit-relevance).",
    )
    add_bullet(
        doc,
        "Ask a personal CRM question right after a generic FAQ to "
        "demonstrate the route gate — the personal query routes to "
        "CRM and never short-circuits to a cached generic answer.",
    )

    # ── 8. Comprehensive Docker reference ─────────────────────────
    add_docker_reference_section(doc, section_number=8)

    add_heading(doc, "9. Glossary", level=1)
    add_table(
        doc,
        ["Term", "Meaning"],
        [
            ["CAG", "Cache-Augmented Generation. A semantic Qdrant cache of pre-answered FAQs."],
            ["CRAG", "Corrective Retrieval-Augmented Generation. KB retrieval with a confidence-score self-check."],
            ["KB", "Knowledge base — the corpus of hospital policy / procedure documents under data/knowledge_base."],
            ["CRM", "Customer Relationship Management. Here, the Supabase Postgres tables for patients, doctors, bookings."],
            ["Guardrail", "A tiny LLM that decides if the user's question belongs to the hospital domain."],
            ["Synth", "The synthesiser LLM that composes the final reply from tool output + memory."],
            ["ST / LT", "Short-Term and Long-Term memory. ST is the recent turn list; LT is a Qdrant store of distilled facts."],
            ["SSE", "Server-Sent Events. The streaming format used by /chat/stream."],
        ],
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)


# ──────────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────────


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    docs_dir = repo_root / "docs"
    student_path = docs_dir / "STUDENT_GUIDELINE.docx"
    teacher_path = docs_dir / "TEACHER_GUIDELINE.docx"

    print(f"Building {student_path} …")
    build_student_guide(student_path)
    print(f"Building {teacher_path} …")
    build_teacher_guide(teacher_path)

    for p in (student_path, teacher_path):
        kb = p.stat().st_size // 1024
        print(f"  ✓ {p.name}  ({kb} KB)")


if __name__ == "__main__":
    main()
