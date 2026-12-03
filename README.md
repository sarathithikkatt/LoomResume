# LoomResume: The Cross-Functional Impact Engine

<div align="center">

![Python](https://img.shields.io/badge/Python-3.13+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16.4-black?style=for-the-badge&logo=next.js&logoColor=white)
![React](https://img.shields.io/badge/React-19.3-61DAFB?style=for-the-badge&logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-336791?style=for-the-badge&logo=postgresql&logoColor=white)
![LiteLLM](https://img.shields.io/badge/LiteLLM-Multi--Provider-7C3AED?style=for-the-badge)
![TailwindCSS](https://img.shields.io/badge/TailwindCSS-v4-38B2AC?style=for-the-badge&logo=tailwind-css&logoColor=white)
![Pytest](https://img.shields.io/badge/Pytest-3--Phase%20E2E-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)

**A database-backed career intelligence platform and anti-hallucination resume engine that turns raw engineering achievements into verified, role-tailored narratives, ATS-ready resumes, and targeted skill-gap blueprints.**

[What It Is](#-what-it-is) • [Features & Why They Exist](#-features--why-they-exist) • [Architecture](#-architecture) • [Data Model](#-data-model) • [Quick Start](#-quick-start) • [API Reference](#-api-reference) • [Frontend Studio](#-frontend-studio) • [Testing & Quality](#-testing--quality)

</div>

---

## 🎯 What It Is

**LoomResume** is a full-stack AI career identity platform (**FastAPI** + **PostgreSQL `pgvector`** + **LiteLLM** + **Next.js 16**) that treats your professional history as a structured, vector-indexed database—called the **Experience Vault**—rather than a disposable text document.

### The Problem with Conventional Resume Workflows
1. **Static Resume Sprawl:** Engineers maintain five diverging copies of a Word/LaTeX resume (`Backend.pdf`, `Platform.pdf`, `Lead.pdf`), causing metrics, dates, and phrasing to drift out of sync.
2. **Naive LLM Hallucinations:** Typical "AI resume generators" rewrite your career from a single prompt, routinely dropping hard metrics (e.g., `40%`, `500K+ users`), fabricating buzzwords you never used, or truncating bullet points.
3. **Opaque ATS Screening:** Pasting a resume into an Applicant Tracking System (ATS) gives little actionable feedback on whether you missed literal keyword tokens versus broader semantic experience—or what concrete projects would close your skill gaps.

### How LoomResume Solves It
Instead of generating career claims from scratch, LoomResume separates **truth** (your canonical Experience Vault in PostgreSQL), **relevance** (60/40 hybrid semantic + keyword scoring against a target Job Description), **framing** (6 specialized role lenses protected by deterministic diff and factual-token guardrails), and **presentation** (4 hot-swappable ATS HTML/CSS templates compiled to PDF).

---

## 🚀 Features & Why They Exist

Every subsystem in LoomResume is built around a specific engineering or career-workflow failure mode.

---

### 1. The Experience Vault & Live Vector Ingestion

**What it is:**
- Stores candidate identity (`users`), atomic achievement bullets (`experience_nodes`), portfolio items (`projects`), and categorized skills (`skills_profile`) in PostgreSQL.
- **Batch Ingestion (`app/scripts/ingest.py`, `POST /api/v1/ingest/`):** Parses `data/master_profile.json`, clears stale records for idempotent re-sync, and batch-embeds experience bullets and project descriptions into `pgvector` (`VECTOR(768)` by default, HNSW cosine-indexed) alongside GIN-indexed tag arrays.
- **Live Vault CRUD (`GET /api/v1/ingest/vault`, `POST/PUT/DELETE` for nodes/projects/skills, `PUT /api/v1/ingest/profile`):** Allows editing your summary, adding/updating/deleting bullets, projects, and skills directly from the UI or API, automatically regenerating embeddings whenever text changes.

**Why it is there:**
- **Atomic retrieval beats whole-resume prompting:** Storing each bullet point as an independent `ExperienceNode` with its own vector embedding lets the matching engine cherry-pick the 5–6 highest-signal achievements for a specific job rather than cramming irrelevant history onto the page.
- **Zero-drift single source of truth:** You maintain one canonical career record—versioned in JSON or edited live in the Vault UI—instead of manually synchronizing multiple static resume files.

---

### 2. Job Description (JD) Analysis & 60/40 Hybrid Matching

**What it is:**
- **Structured Extraction (`POST /api/v1/jd/analyze`):** Uses an LLM prompt (`JDService`) to extract technical `keywords`, `technologies`, `soft_skills`, `role_level`, `years_experience`, and `domain`, embeds the raw JD text, and creates a persistent `JDSession`.
- **Hybrid Scoring (`GET /api/v1/jd/{session_id}/score`):** Computes a `0–100` match breakdown:
  $$\text{Overall Score} = 0.60 \times \text{Semantic Score} + 0.40 \times \text{Keyword Score}$$
  - **Semantic Score (60%):** Average cosine similarity (`1 - (embedding <=> jd_embedding)`) across the top 5 matching `experience_nodes` (scaled `0–100`), also surfacing top-5 matching `projects`.
  - **Keyword Score (40%):** Case-insensitive exact set overlap between JD `keywords + technologies` and the candidate's `ExperienceNode.tags`, `Project.tags`, and `SkillsProfile.skill_name`, returning explicit `present_keywords` and `missing_keywords`.
- **Ranked Retrieval (`GET /api/v1/jd/{session_id}/matches`):** Returns the top-K experience bullets ordered by `pgvector` cosine similarity.

**Why it is there:**
- **Pure vector search misses literal ATS filters:** Semantic embeddings recognize that *"container orchestration"* relates to *"Kubernetes"*, but keyword-based ATS screens often demand exact tokens (`k8s`, `Terraform`, `SQS`).
- **Pure keyword matching misses conceptual relevance:** Exact string checks under-score engineers who solved the exact architectural problem using adjacent tools.
- **Actionable diagnostics over black-box scores:** Blending 60% semantic alignment with 40% exact lexical coverage mirrors both human engineering review and automated ATS screening—while giving you an explicit list of **missing keyword gaps**.

---

### 3. Multi-Lens Role Refraction Engine

**What it is:**
- Rewrites raw achievement bullets (`POST /api/v1/refraction/` for single nodes, `POST /api/v1/refraction/jd/{session_id}` for batch JD matches) through **6 specialized engineering and leadership lenses**:

| Lens ID | Focus Area | Narrative Emphasis |
| :--- | :--- | :--- |
| `platform` | **Platform Engineering** | Scalability, system design, API architecture, infrastructure as code, developer experience, platform reliability |
| `infrastructure` | **Infrastructure / DevOps** | Cloud architecture, deployment pipelines, monitoring, SRE practices, cost optimization, operational excellence |
| `leadership` | **Team Leadership** | Team management, mentorship, cross-functional collaboration, decision-making, stakeholder communication, strategic impact |
| `business_impact` | **Business Impact** | Revenue impact, cost savings, user growth, efficiency gains, market positioning, measurable outcomes |
| `data_engineering` | **Data Engineering** | Data pipelines, ETL/ELT, data modeling, analytics infrastructure, data quality, data-driven decisions |
| `security` | **Security & Compliance** | Security architecture, compliance, threat modeling, access control, vulnerability management |

- **Auto-Lens Selection (`_auto_select_lens`):** When a lens isn't explicitly chosen during JD refraction or resume generation, LoomResume scores JD keywords against curated per-lens signal vocabularies (defaulting safely to `business_impact` when no signal matches).
- **Persistent Caching:** Refractions are upserted per `(source_id, lens)` in the `refractions` table with their own embeddings.

**Why it is there:**
- **One achievement, multiple valid stories:** Migrating workloads from EC2 to ECS Fargate or building an SQS pipeline signals different strengths to a Platform Hiring Manager, an SRE Lead, a Security Architect, or a VP of Engineering. Refraction pivots *perspective* without altering *facts*.
- **Cost & speed efficiency:** Caching reframed bullets by `(source_id, lens)` avoids redundant LLM inference when iterating on templates or regenerating resumes.

---

### 4. Anti-Hallucination Guardrails, Diff Auditing & Self-Healing Retries

**What it is:**
- Every refracted bullet is audited by `DiffService.full_verify()` (`app/services/diff_service.py`) before it is saved:
  1. **Factual Token Preservation (`verify_facts`):** Extracts numeric metrics/percentages/multipliers (`\d+[\d,.]*[%×xX]?`) and known technology keywords from the original bullet and asserts a preservation rate of **`>= 80%` (`0.8`)** in the reframed text.
  2. **Truncation Detection (`check_truncation`):** Flags incomplete LLM generations when output length drops below **`60%`** of original (`length_ratio < 0.6`) or lacks terminal punctuation (`.!?)”"`) while shorter than **`85%`**.
  3. **Diff & Similarity Inspection (`compute_diff`, `GET /api/v1/refraction/{refraction_id}/diff`):** Computes line-level additions/deletions via `difflib.Differ` and similarity ratio via `difflib.SequenceMatcher`.
- **Self-Healing Retry Loop (`refraction_service.py`):** If verification fails, the engine retries up to **`MAX_RETRIES = 2`** times (up to **3 total attempts**), injecting an explicit verification-failure warning into the prompt and stepping down temperature (`0.50 -> 0.35 -> 0.20`) for tighter factual adherence.

**Why it is there:**
- **LLMs drop numbers and invent tech:** Left unchecked, language models routinely turn *"cut deployment time by 50% using ECS"* into *"significantly improved cloud deployment velocity"*—destroying the exact evidence recruiters hire on—or worse, inject technologies you never touched.
- **Deterministic checks around stochastic generation:** `DiffService` uses zero-dependency standard-library `difflib` and regex checks so every rewrite comes with auditable verification metadata (`Factual Tokens Preserved` + similarity ratio) visible directly in the UI.

---

### 5. Multi-Template ATS Resume Engine & Dual PDF Pipeline

**What it is:**
- **Tailored Compilation (`POST /api/v1/resume/generate`):** Retrieves the top matching `ExperienceNode` items (default `6`) for a `JDSession`, substitutes cached `Refraction` text for the active lens when present (falling back to `raw_text`), groups bullets by `company::role`, attaches the candidate summary, projects (default `3`), and categorized skills, compiles semantic HTML, and saves the snapshot to `resume_outputs`.
- **4 Hot-Swappable ATS CSS Templates (`POST /api/v1/resume/{resume_id}/template`):**

| Template | Typography & Page Margins | Intended Audience & Visual Style |
| :--- | :--- | :--- |
| `modern` | Helvetica Neue / Arial (`0.55in × 0.60in`) | Software Engineers & Tech Leads — crisp horizontal rules, balanced spacing, clean scannability |
| `classic` | Georgia / Times New Roman (`0.50in × 0.55in`) | Fintech, Enterprise & Traditional Engineering — serif hierarchy, classic Ivy-style layout |
| `minimal` | System Sans + Monospace Metadata (`0.45in × 0.50in`) | Senior ICs & Systems Engineers — compact margins, monospaced dates/categories, high density |
| `executive` | Segoe UI / System Sans + Navy (`#1e3a8a`) (`0.50in × 0.55in`) | Staff / Principal Engineers & Directors — navy accent header, left-bordered section bars, `Executive Experience` heading |

- **Resilient PDF Export (`GET /api/v1/resume/{resume_id}/pdf`, `POST /api/v1/resume/render-pdf`):** Uses **WeasyPrint** for full CSS `@page` PDF rendering and automatically falls back to a pure-Python **`pydyf`** text-stream PDF generator if native GTK3/Pango libraries are unavailable on the host.
- **Standalone 1-Page Playwright Builder (`build_resumes.py`):** A separate local utility script that compiles hardcoded HTML profiles (`Frontend`, `FullStack`, `Fintech`) via headless Chrome (`sync_playwright`) with strict `0.35in × 0.45in` print margins and verifies single-page output.

**Why it is there:**
- **ATS parsers hate multi-column graphics:** Single-column semantic HTML (`<header>`, `<section>`, `<ul>/<li>`) prevents text-extraction scrambling in legacy ATS software while preserving crisp print typography.
- **Decoupled layout switching:** Hot-swapping templates re-renders stored `resume_outputs` cleanly with zero LLM calls, letting you export `classic` for a bank and `minimal` for a startup in seconds.
- **No crash on Windows/minimal containers:** The `pydyf` fallback ensures `/pdf` endpoints always return a valid `%PDF-` binary even when WeasyPrint system dependencies aren't installed.

---

### 6. Gap-Filler Project Architect & Mock Interview Agent

**What it is:**
- **Gap-Filler Project Architect (`POST /api/v1/agents/gap-project`):** Reads `missing_keywords` and `present_keywords` from `jd_service.score_match()` and tasks an LLM (`AgentService`) with designing a production-grade portfolio project blueprint containing `project_name`, `tagline`, `architecture_summary`, `technologies`, phased `milestones` with `deliverables`, `metrics_to_measure`, and draft `resume_bullet_points` (*Add Once Built*).
- **Mock Interview Generator (`POST /api/v1/agents/mock-interview`):** Generates 4 deep, scenario-based technical interview questions tailored to the target JD's extracted skills, each paired with a `topic` badge and a `what_to_look_for` bar-raiser grading rubric.

**Why it is there:**
- **Close real gaps ethically instead of padding keywords:** When JD matching exposes missing competencies (e.g., `Kafka`, `Terraform`, `OpenTelemetry`), inventing experience is unethical and fails technical screens. The Gap-Filler Agent gives you a concrete, portfolio-worthy system blueprint bridging your *existing* stack to the *missing* tools—so you can actually build it, benchmark it, and earn those resume bullets.
- **Bridge application to offer:** Tailored resumes earn callbacks; scenario-based architectural questions and rubrics prepare you to pass the technical bar.

---

### 7. Provider-Agnostic AI Layer & Loom AI Assistant

**What it is:**
- **LiteLLM Multi-Provider Abstraction (`app/services/llm_service.py`):** Routes chat, JD extraction, refraction, and agent prompts through `litellm.acompletion`, defaulting to local **Ollama (`ollama/llama3.1:8b`)** and supporting OpenAI, Anthropic, DeepSeek, Grok, and 100+ providers with per-request `model` overrides.
- **Auto-Selecting Embeddings (`app/services/embedding_service.py`):** Uses local **Ollama `nomic-embed-text` (768d)** by default (`EMBEDDING_PROVIDER=auto` when no `OPENAI_API_KEY` is set) or **OpenAI `text-embedding-3-small` (1536d)** via `langchain-openai`.
- **Loom AI Assistant (`POST /api/v1/chat/`):** Conversational chat endpoint and UI view configured with `LOOM_SYSTEM_PROMPT` for free-form phrasing refinement, interview brainstorming, and architectural trade-off discussions.

**Why it is there:**
- **Local privacy + zero token cost out of the box:** Career data and job search activity stay 100% private on your machine with Ollama, while teams or users wanting frontier reasoning can plug in an OpenAI/Anthropic key in `.env` with zero code changes.

---

### 8. Interactive Next.js 16 Studio & 3-Phase E2E Verification

**What it is:**
- **Dark-Mode Developer Studio (`frontend/src/app/page.tsx`):** Next.js 16 + React 19 + Tailwind CSS v4 interface organized into **5 workspace tabs**, complete with live API/DB connection status and 1-click vault re-sync.
- **3-Phase E2E Verification (`tests/run_e2e_verification.py`, `tests/test_e2e_comprehensive.py`):** Automated test suite validating (1) every component in isolation, (2) cross-component interconnectivity and frontend-backend route contracts, and (3) a full 12-step unified candidate journey from health check to PDF download and career agents.

**Why it is there:**
- **Human-in-the-loop control:** Exposes every score, missing keyword, raw-vs-refracted diff, and token check in one visual workspace so nothing happens behind a black box.
- **Confidence across AI + DB boundaries:** Combining relational Postgres, `pgvector` HNSW indexes, stochastic LLM JSON outputs, and PDF compilation requires end-to-end verification across every handoff.

---

## 🏛 Architecture

```mermaid
flowchart TD
    subgraph UI ["Frontend Studio (Next.js 16 + React 19 + Tailwind CSS v4)"]
        T1["Tab 1: Experience Vault\n(Summary, Nodes, Projects, Skills CRUD)"]
        T2["Tab 2: JD Match & Refract\n(60/40 Score, Gap Badges, 6 Lenses, Diffs)"]
        T3["Tab 3: Resume Studio\n(4 Templates, Live HTML Preview, PDF)"]
        T4["Tab 4: Gap Projects & Mock\n(Blueprints & Scenario Questions)"]
        T5["Tab 5: Loom AI Assistant\n(Conversational Chat)"]
    end

    subgraph API ["Backend REST API (FastAPI + Pydantic v2 — /api/v1)"]
        R_Health["/health"]
        R_Ingest["/ingest\n(JSON Sync + Live CRUD)"]
        R_JD["/jd\n(Analyze, Score, Matches)"]
        R_Refract["/refraction\n(Single, Batch JD, Diff)"]
        R_Resume["/resume\n(Generate, Template Swap, PDF)"]
        R_Agents["/agents\n(Gap Project, Mock Interview)"]
        R_Chat["/chat"]
    end

    subgraph Services ["Core Services"]
        S_Embed["EmbeddingService\n(Ollama 768d / OpenAI 1536d)"]
        S_LLM["LLMService\n(LiteLLM Router)"]
        S_JD["JDService & RetrievalService\n(60% Vector Cosine + 40% Keyword)"]
        S_Refract["RefractionService\n(6 Lenses + Self-Healing Retries)"]
        S_Diff["DiffService\n(SequenceMatcher + Token & Truncation Checks)"]
        S_Resume["ResumeService\n(4 CSS Templates + WeasyPrint / pydyf PDF)"]
        S_Agent["AgentService & ChatService"]
    end

    subgraph Storage ["PostgreSQL 16 + pgvector"]
        DB[("users • experience_nodes • projects\nskills_profile • refractions\njd_sessions • resume_outputs")]
    end

    UI -->|REST / JSON| API
    R_Health --> DB
    R_Ingest --> S_Embed --> DB
    R_JD --> S_JD
    S_JD --> S_LLM
    S_JD --> S_Embed
    S_JD --> DB
    R_Refract --> S_Refract
    S_Refract --> S_Diff
    S_Refract --> S_LLM
    S_Refract --> S_Embed
    S_Refract --> DB
    R_Resume --> S_Resume --> DB
    R_Agents --> S_Agent --> S_LLM
    R_Chat --> S_Agent
```

---

## 🗄 Data Model

Defined in [`app/db/models.py`](app/db/models.py) and [`migrations/`](migrations/):

| Table | Purpose | Key Indexes |
| :--- | :--- | :--- |
| `users` | Candidate email, JSONB `personal_info` (name, label, phone, location, LinkedIn, GitHub), and `summary` | Unique `email` |
| `experience_nodes` | Individual career achievement bullets (`company`, `role`, `duration`, `raw_text`, `tags[]`, `embedding`) | HNSW (`vector_cosine_ops`), GIN (`tags`), `(user_id)`, `(user_id, company)` |
| `projects` | Portfolio/side projects (`name`, `description`, `tags[]`, `embedding`) | HNSW (`vector_cosine_ops`), GIN (`tags`) |
| `skills_profile` | Categorized candidate skills (`skill_name`, `category`, JSONB `details`) | Foreign key `user_id` |
| `refractions` | Cached lens-specific rewrites (`source_id`, `source_type`, `lens`, `reframed_text`, `embedding`) | Unique `(source_id, lens)`, HNSW (`vector_cosine_ops`) |
| `jd_sessions` | Analyzed job descriptions (`jd_text`, extracted `keywords[]`, `jd_embedding`) | HNSW (`vector_cosine_ops`), GIN (`keywords`) |
| `resume_outputs` | Compiled HTML resume snapshots (`experience_node_ids[]`, `project_ids[]`, `final_content`) | Foreign key `user_id` |

---

## 🛠 Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend API** | Python 3.13+, FastAPI, Uvicorn, Pydantic v2, Pydantic Settings |
| **Database & Vector Search** | PostgreSQL 16, `pgvector` (HNSW cosine distance `<=>`), SQLAlchemy 2.0, `psycopg2-binary`, SQL migrations (`migrations/`) |
| **LLM & Embeddings** | LiteLLM (Ollama, OpenAI, Anthropic, DeepSeek, Grok, etc.), `httpx` (Ollama `/api/embed`), `langchain-openai` (optional OpenAI embeddings) |
| **Diff & Guardrails** | Python stdlib `difflib` (`Differ`, `SequenceMatcher`) & regex token verification |
| **PDF Compilation** | WeasyPrint (primary HTML/CSS-to-PDF) with pure-Python `pydyf` fallback; optional Playwright + Chrome (`build_resumes.py`) |
| **Frontend Studio** | Next.js 16.4 (App Router), React 19.3, TypeScript 5, Tailwind CSS v4 (`@tailwindcss/turbopack`), Lucide React |
| **Testing & Tooling** | Pytest, `pytest-asyncio`, `pytest-cov`, Ruff, Black, Mypy, Alembic |

---

## 📁 Repository Structure

```text
LoomResume/
├── app/
│   ├── ai/agents/
│   │   └── base.py                  # Abstract BaseAgent interface
│   ├── api/v1/
│   │   ├── agents.py                # /api/v1/agents (gap-project, mock-interview)
│   │   ├── chats.py                 # /api/v1/chat
│   │   ├── health.py                # /api/v1/health
│   │   ├── ingest.py                # /api/v1/ingest (JSON sync + Vault CRUD endpoints)
│   │   ├── jd.py                    # /api/v1/jd (analyze, score, matches)
│   │   ├── refraction.py            # /api/v1/refraction (single, batch JD, diff)
│   │   └── resume.py                # /api/v1/resume (generate, template swap, PDF export)
│   ├── core/
│   │   ├── config.py                # Pydantic Settings (.env loading)
│   │   ├── database.py              # SQLAlchemy engine, session factory, pgvector init
│   │   └── logging.py               # Stdout + daily rotating file logger (logs/)
│   ├── db/
│   │   └── models.py                # SQLAlchemy ORM models + custom VECTOR type
│   ├── schemas/
│   │   └── schemas.py               # Pydantic request/response contracts
│   ├── scripts/
│   │   └── ingest.py                # CLI/API profile ingestion into PostgreSQL + embeddings
│   ├── services/
│   │   ├── agent_service.py         # Gap-filler project architect & mock interview generator
│   │   ├── chat_service.py          # Conversational Loom assistant
│   │   ├── diff_service.py          # Diff, truncation, and factual token guardrails
│   │   ├── embedding_service.py     # Auto-selecting Ollama / OpenAI embedder
│   │   ├── jd_service.py            # JD extraction & 60/40 hybrid match scoring
│   │   ├── llm_service.py           # Unified LiteLLM text & JSON generator
│   │   ├── refraction_service.py    # 6-lens rewriter + self-healing retry loop
│   │   ├── resume_service.py        # 4-template HTML compiler & WeasyPrint/pydyf PDF engine
│   │   └── retrieval_service.py     # pgvector HNSW similarity queries
│   └── main.py                      # FastAPI entry point, CORS, lifespan startup
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── page.tsx             # 5-tab dark-mode Studio UI & CRUD modals
│   │   │   ├── layout.tsx           # Root layout & Geist fonts
│   │   │   └── globals.css          # Tailwind CSS v4 entry
│   │   └── lib/
│   │       └── api.ts               # Typed API client for /api/v1
│   ├── next.config.ts               # Next.js 16 + Turbopack Tailwind config
│   └── package.json
├── migrations/                      # Ordered SQL migrations (001 through 010)
├── alembic/                         # Alembic environment scaffolding
├── data/
│   └── master_profile.json          # Canonical source-of-truth career profile
├── tests/
│   ├── run_e2e_verification.py      # Standalone 3-phase E2E verification runner
│   ├── test_e2e_comprehensive.py    # Comprehensive Pytest E2E suite
│   ├── test_diff_service.py         # Unit tests for anti-hallucination guardrails
│   ├── test_resume_service.py       # Unit tests for 4-template HTML & PDF generation
│   ├── test_retrieval_service.py    # Unit tests for pgvector retrieval queries
│   └── test_vault_endpoints.py      # Integration tests for Experience Vault CRUD
├── build_resumes.py                 # Standalone Playwright Chrome 1-page PDF compiler
├── docker-compose.yml               # pgvector/pgvector:pg16 + FastAPI container stack
├── Dockerfile                       # Python 3.13 + WeasyPrint system deps image
├── pyproject.toml                   # Python dependencies & tool configs
├── alembic.ini                      # Alembic config
└── .env.example                     # Environment variable template
```

---

## ⚡ Quick Start

### Prerequisites
- **Python >= 3.13**
- **Node.js >= 20** and **npm**
- **Docker & Docker Compose** (for PostgreSQL 16 + `pgvector`)
- **Ollama** (recommended for free local inference & embeddings) with:
  ```bash
  ollama pull llama3.1:8b
  ollama pull nomic-embed-text
  ```
  *(Or configure `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` in `.env`.)*

### 1. Clone & Configure Environment
```bash
git clone https://github.com/sarathithikkatt/LoomResume.git
cd LoomResume

# Copy environment template and edit credentials/models if needed
cp .env.example .env
```

### 2. Start PostgreSQL (`pgvector`) & Apply Schema Migrations
```bash
# Start PostgreSQL 16 with pgvector
docker compose up -d db

# Apply all ordered SQL migrations (001 through 010)
# Linux / macOS:
for f in migrations/*.sql; do
  docker exec -i loom_resume_db psql -U postgres -d loom_resume < "$f"
done
```

On Windows PowerShell:
```powershell
Get-ChildItem migrations/*.sql | Sort-Object Name | ForEach-Object {
  Get-Content $_.FullName -Raw | docker exec -i loom_resume_db psql -U postgres -d loom_resume
}
```

### 3. Install Python Dependencies & Ingest Your Career Profile
```bash
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -e .[dev]

# Edit data/master_profile.json with your own profile, then ingest:
python -m app.scripts.ingest
```

### 4. Start the Backend API Server
```bash
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- Swagger / OpenAPI Docs: [http://localhost:8000/docs](http://localhost:8000/docs)
- Health Check: [http://localhost:8000/api/v1/health/](http://localhost:8000/api/v1/health/)

### 5. Launch the Next.js Frontend Studio
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open [http://localhost:3000](http://localhost:3000).

### Alternative: Full Docker Compose Backend
To run both PostgreSQL and FastAPI inside Docker (note: if connecting to Ollama on your host machine, point `OLLAMA_API_BASE` to `http://host.docker.internal:11434`):
```bash
docker compose up -d --build
```

### Alternative: Standalone Playwright Resume Script
To compile the standalone static HTML resume profiles in `build_resumes.py` using local Chrome/Playwright:
```bash
pip install playwright
python build_resumes.py
```

---

## ⚙️ Configuration

Environment variables are loaded from `.env` via `app/core/config.py` (see `.env.example`):

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DATABASE_URL` | `postgresql://postgres:password@localhost:5432/loom_resume` | Full PostgreSQL connection string (overrides individual `POSTGRES_*` fields if set) |
| `LOG_LEVEL` | `INFO` | Logging verbosity (`logs/loom_resume_YYYY-MM-DD.log` + stdout) |
| `LLM_DEFAULT_PROVIDER` | `ollama` | Default LLM provider label |
| `LLM_DEFAULT_MODEL` | `ollama/llama3.1:8b` | Any LiteLLM model string (e.g., `ollama/llama3.1:8b`, `gpt-4o`, `claude-sonnet-4-20250514`) |
| `OLLAMA_API_BASE` | `http://localhost:11434` | Ollama server base URL for both LLM and embeddings |
| `OPENAI_API_KEY` | `None` | Optional OpenAI API key for GPT models and `text-embedding-3-small` |
| `ANTHROPIC_API_KEY` | `None` | Optional Anthropic API key for Claude models |
| `EMBEDDING_PROVIDER` | `auto` | `"auto"` (uses Ollama unless `OPENAI_API_KEY` is set without `ollama` override), `"ollama"`, or `"openai"` |
| `OLLAMA_EMBEDDING_MODEL` | `nomic-embed-text` | Ollama embedding model name |
| `EMBEDDING_DIMENSIONS` | `768` | Vector column size (`768` for `nomic-embed-text`; update DB schema to `1536` if switching to OpenAI embeddings) |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000/api/v1` | Frontend API base URL override in `frontend/` |

---

## 📡 API Reference

All routes are served under `/api/v1` (except the root status probe `/`).

### Health & Ingestion / Experience Vault CRUD
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Root API alive check |
| `GET` | `/api/v1/health/` | Database connectivity probe (`SELECT 1`) |
| `POST` | `/api/v1/ingest/` | Trigger profile ingestion from `data/master_profile.json` (or custom `profile_path`) |
| `GET` | `/api/v1/ingest/vault` | Fetch full vault (`user`, `nodes`, `projects`, `skills`) |
| `PUT` | `/api/v1/ingest/profile` | Update candidate `personal_info` fields and `summary` |
| `POST` | `/api/v1/ingest/nodes` | Create an experience node and generate its vector embedding |
| `PUT` | `/api/v1/ingest/nodes/{node_id}` | Update an experience node and refresh embedding if `raw_text` changed |
| `DELETE` | `/api/v1/ingest/nodes/{node_id}` | Delete an experience node |
| `POST` | `/api/v1/ingest/projects` | Create a project with vector embedding |
| `PUT` | `/api/v1/ingest/projects/{project_id}` | Update a project and refresh embedding if `description` changed |
| `DELETE` | `/api/v1/ingest/projects/{project_id}` | Delete a project |
| `POST` | `/api/v1/ingest/skills` | Add a skill with category |
| `DELETE` | `/api/v1/ingest/skills/{skill_id}` | Delete a skill |

### Job Description Analysis & Matching
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/jd/analyze` | Extract keywords/technologies/role level via LLM, embed JD, and save session |
| `GET` | `/api/v1/jd/{session_id}/score?user_id={id}` | Compute 60/40 hybrid score, semantic/keyword sub-scores, present/missing keywords, and top matches |
| `GET` | `/api/v1/jd/{session_id}/matches?user_id={id}` | Retrieve top ranked experience nodes for the JD session |

### Role Refraction & Diff Verification
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/refraction/` | Refract one experience node through a selected lens with guardrail retries |
| `POST` | `/api/v1/refraction/jd/{session_id}` | Batch refract top matching nodes for a JD session (auto-selects lens if omitted) |
| `GET` | `/api/v1/refraction/{refraction_id}/diff` | Retrieve line diff, truncation check, and factual token verification details |

### Resume Compilation & PDF Export
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/resume/generate` | Compile and persist a tailored HTML resume (`template`: `modern`, `classic`, `minimal`, `executive`) |
| `GET` | `/api/v1/resume/{resume_id}` | Fetch persisted resume HTML and metadata |
| `POST` | `/api/v1/resume/{resume_id}/template` | Hot-swap template styling on an existing resume without LLM re-generation |
| `GET` | `/api/v1/resume/{resume_id}/pdf` | Render and stream resume PDF (WeasyPrint with `pydyf` fallback) |
| `POST` | `/api/v1/resume/render-pdf` | Convert arbitrary HTML string directly to PDF binary |

### Career Agents & Chat
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/agents/gap-project` | Generate a gap-filler architecture blueprint targeting missing JD keywords |
| `POST` | `/api/v1/agents/mock-interview` | Generate 4 scenario-based technical interview questions & grading rubrics |
| `POST` | `/api/v1/chat/` | Send a message to the Loom Career Identity Assistant |

---

## 💻 Frontend Studio

The Next.js studio at [http://localhost:3000](http://localhost:3000) surfaces the full workflow across **5 tabs**:

1. **Experience Vault:** Inspect and edit your Master Profile Summary, add/edit/delete Experience Nodes and Key Projects, manage categorized Skills, and trigger **Re-sync Vault** from `master_profile.json`.
2. **JD Match & Refract:** Paste any target Job Description (or load the built-in Sample Senior Platform JD), view Overall / Semantic / ATS Keyword Match scores and Present vs. Missing Keyword badges, choose one of the 6 Refraction Lenses, and refract top matched nodes side-by-side with `Factual Tokens Preserved` verification badges.
3. **Resume Studio:** Preview the tailored resume HTML, hot-swap between **Modern Clean**, **Classic Ivy**, **Tech Minimalist**, and **Executive Accent** styles, and download the compiled PDF.
4. **Gap Projects & Mock:** Generate a tailored Gap-Filler Project Blueprint (system summary, phased milestones, and draft resume bullets) and 4 Bar-Raiser Mock Interview Questions for the active JD session.
5. **Loom AI Assistant:** Chat directly with Loom to brainstorm narrative tweaks, trade-offs, or interview talking points.

---

## 🧪 Testing & Quality

### Unit & Integration Tests (No External LLM/DB Required for Unit Tests)
```bash
# Run unit tests for diff guardrails, resume HTML/PDF rendering, and retrieval queries
pytest tests/test_diff_service.py tests/test_resume_service.py tests/test_retrieval_service.py
```

### Full Test Suite & 3-Phase E2E Verification
Requires PostgreSQL (`pgvector`) with migrated/ingested data and configured LLM + embedding services (e.g., running Ollama):
```bash
# Run the complete Pytest suite (including integration & E2E suites)
pytest

# Run the formatted 3-Phase E2E verification report (Component -> Interconnect -> Candidate Journey)
python tests/run_e2e_verification.py
```

### Formatting, Linting & Static Type Checking
```bash
black --check app tests
ruff check app tests
mypy app
```
