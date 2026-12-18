# LoomResume: The Cross-Functional Impact Engine

<div align="center">

![Python](https://img.shields.io/badge/Python-3.13+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16.4-black?style=for-the-badge&logo=next.js&logoColor=white)
![React](https://img.shields.io/badge/React-19.3-61DAFB?style=for-the-badge&logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-336791?style=for-the-badge&logo=postgresql&logoColor=white)
![LiteLLM](https://img.shields.io/badge/LiteLLM-Multi--Provider-7C3AED?style=for-the-badge)
![TailwindCSS](https://img.shields.io/badge/TailwindCSS-v4-38B2AC?style=for-the-badge&logo=tailwind-css&logoColor=white)
![Pytest](https://img.shields.io/badge/Pytest-Unit%20%2B%20E2E-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)
![Vitest](https://img.shields.io/badge/Vitest-React%20Testing%20Library-6E9F18?style=for-the-badge&logo=vitest&logoColor=white)

**A database-backed career intelligence platform and anti-hallucination resume engine that turns raw engineering achievements into verified, role-tailored narratives, ATS-ready resumes, and targeted skill-gap blueprints.**

[What It Is](#-what-it-is) • [Features & Why They Exist](#-features--why-they-exist) • [Architecture](#-architecture) • [Data Model](#-data-model) • [Quick Start](#-quick-start) • [API Reference](#-api-reference) • [Frontend Studio](#-frontend-studio) • [Testing & Quality](#-testing--quality) • [Roadmap](ROADMAP.md)

</div>

---

## 🎯 What It Is

**LoomResume** is a full-stack AI career identity platform (**FastAPI** + **PostgreSQL `pgvector`** + **LiteLLM** + **Next.js 16**) that treats your professional history as a structured, vector-indexed database—called the **Experience Vault**—rather than a disposable text document.

### The Problem with Conventional Resume Workflows
1. **Static Resume Sprawl:** Engineers maintain diverging copies of Word/LaTeX resumes (`Backend.pdf`, `Platform.pdf`, `Lead.pdf`), causing metrics, dates, and phrasing to drift out of sync.
2. **Naive LLM Hallucinations:** Typical "AI resume generators" rewrite an entire resume from a single prompt, routinely dropping hard metrics (e.g., `40%`, `500K+ users`), fabricating buzzwords you never used, or truncating bullet points.
3. **Opaque ATS Screening:** Pasting a resume into an Applicant Tracking System (ATS) rarely distinguishes literal keyword gaps (or alias mismatches like `k8s` vs. `Kubernetes`) from broader semantic experience—or shows what concrete projects would close skill gaps.

### How LoomResume Solves It
Instead of generating career claims from scratch, LoomResume separates **truth** (your canonical Experience Vault in PostgreSQL), **relevance** (60/40 hybrid semantic + alias-normalized keyword scoring against a target Job Description), **framing** (6 specialized role lenses protected by deterministic diff, metric, tech, and reverse-hallucination guardrails), and **presentation** (coherence-selected bullets across 4 hot-swappable ATS HTML/CSS templates with 1-page overflow detection and SSRF-safe PDF export).

> Looking for known technical debt, architectural gaps, and upcoming milestones? See **[ROADMAP.md](ROADMAP.md)**.

---

## 🚀 Features & Why They Exist

Every subsystem in LoomResume is built around a specific engineering or career-workflow failure mode.

---

### 1. The Experience Vault, Live Vector CRUD & Resume Importer

**What it is:**
- Stores candidate identity (`users`), atomic achievement bullets (`experience_nodes`), portfolio items (`projects`), and categorized skills (`skills_profile`) in PostgreSQL.
- **Batch JSON Ingestion (`app/scripts/ingest.py`, `POST /api/v1/ingest/`):** Parses `data/master_profile.json`, clears stale records for idempotent re-sync, and batch-embeds experience bullets and project descriptions into `pgvector` (`VECTOR(768)` by default, HNSW cosine-indexed) alongside GIN-indexed tag arrays.
- **PDF/DOCX Resume Importer (`app/services/resume_parser_service.py`, `POST /api/v1/ingest/parse-resume`, `POST /api/v1/ingest/commit-profile`, `ImportResumeModal.tsx`):**
  - Validates `.pdf` and `.docx` extensions + MIME types with a streaming **5 MB** (`MAX_RESUME_BYTES`) upload cap.
  - Extracts selectable text via `pypdf` / `python-docx` and rejects scanned image-only PDFs or sparse documents (`< 50` extracted characters) with HTTP `422`.
  - Uses `LLMService.generate_json` (up to `15,000` extracted chars) to build a non-mutating `ParsedProfileSchema` review draft.
  - Lets users inspect, edit, or delete parsed bullets in the UI modal before committing idempotently via `commit-profile` with batch vector embeddings.
- **Live Vault CRUD & Cache Invalidation (`GET /api/v1/ingest/vault`, `PUT /api/v1/ingest/profile`, `POST/PUT/DELETE` for nodes/projects/skills):**
  - Updating `raw_text` on an `ExperienceNode` regenerates its vector embedding and invalidates stale cached `Refraction` rows (`source_id == node.id`), whereas metadata-only edits (`company`, `role`, `duration`, `tags`) preserve cached refractions.
  - Deleting an `ExperienceNode` cascade-deletes its cached `Refraction` rows. Updating a project `description` refreshes its embedding.

**Why it is there:**
- **Zero-friction onboarding + zero-drift single source of truth:** Bootstrap your vault from an existing PDF/DOCX resume or `master_profile.json`, then maintain one canonical career record instead of synchronizing multiple static resume files.

---

### 2. Job Description (JD) Analysis & 60/40 Hybrid Matching

**What it is:**
- **Structured Extraction (`POST /api/v1/jd/analyze`):** Uses `JDService` + `LLMService.generate_json` to extract technical `keywords`, `technologies`, `soft_skills`, `role_level`, `years_experience`, and `domain`, embeds the raw JD text, and persists a `JDSession`.
- **Hybrid Scoring (`GET /api/v1/jd/{session_id}/score`):** Computes a `0–100` match breakdown:
  $$\text{Overall Score} = 0.60 \times \text{Semantic Score} + 0.40 \times \text{Keyword Score}$$
  - **Semantic Score (60%):** Average cosine similarity (`1 - (embedding <=> jd_embedding)`) across the top 5 matching `experience_nodes` (scaled `0–100`), also surfacing top-5 matching `projects` in `top_matches`.
  - **Alias-Normalized Keyword Score (40%):** Normalizes JD `keywords + technologies` and candidate `ExperienceNode.tags`, `Project.tags`, and `SkillsProfile.skill_name` through `app/core/aliases.py` (`TECH_ALIASES`, `normalize_tech_token`, `canonical_key_map`, `canonical_key_set`), handling variants like `k8s`/`Kubernetes`, `pg`/`postgres`/`PostgreSQL`, `React.js`/`reactjs`/`React`, `OTel`/`OpenTelemetry`, and `.js` suffixes while preserving the JD's original casing on `present_keywords` and `missing_keywords` badges.
- **Ranked Retrieval (`GET /api/v1/jd/{session_id}/matches`):** Returns the top-K experience bullets ordered by `pgvector` cosine similarity.

**Why it is there:**
- **Alias-aware ATS accuracy:** Avoids false-negative keyword gaps on shorthand/punctuation differences while still surfacing real missing capabilities.

---

### 3. Multi-Lens Role Refraction Engine & SSE Streaming

**What it is:**
- Rewrites raw achievement bullets (`POST /api/v1/refraction/` for single nodes, `POST /api/v1/refraction/jd/{session_id}` for batch JD matches, and `POST /api/v1/refraction/jd/{session_id}/stream` for real-time SSE batch streaming) through **6 specialized engineering and leadership lenses**:

| Lens ID | Focus Area | Narrative Emphasis |
| :--- | :--- | :--- |
| `platform` | **Platform Engineering** | Scalability, system design, API architecture, infrastructure as code, developer experience, platform reliability |
| `infrastructure` | **Infrastructure / DevOps** | Cloud architecture, deployment pipelines, monitoring, SRE practices, cost optimization, operational excellence |
| `leadership` | **Team Leadership** | Team management, mentorship, cross-functional collaboration, decision-making, stakeholder communication, strategic impact |
| `business_impact` | **Business Impact** | Revenue impact, cost savings, user growth, efficiency gains, market positioning, measurable outcomes |
| `data_engineering` | **Data Engineering** | Data pipelines, ETL/ELT, data modeling, analytics infrastructure, data quality, data-driven decisions |
| `security` | **Security & Compliance** | Security architecture, compliance, threat modeling, access control, vulnerability management |

- **Auto-Lens Selection (`_auto_select_lens`):** Scores JD keywords against curated per-lens signal vocabularies when a lens isn't specified (defaulting to `business_impact` on zero matches).
- **Persistent Caching:** Validated refractions are upserted per `(source_id, lens)` in the `refractions` table with their own vector embeddings.
- **Real-Time SSE Progress (`app/core/sse.py`):** Batch streaming emits `started`, `node_started`, `progress` (attempt index and `generating`/`retrying` state), `node_complete`, `error`, and `done` events, cancelling in-flight tasks cleanly if the client disconnects.

---

### 4. Anti-Hallucination Guardrails, Reverse Checks & Safe Fallback

**What it is:**
- Every refracted bullet is audited by `DiffService.full_verify()` (`app/services/diff_service.py`) before persistence:
  1. **Strict Numeric Metric Preservation (100%):** `METRIC_PATTERN` extracts percentages, currencies, multipliers, scale numbers, and time/size metrics while ignoring digits inside tech identifiers (`k8s`, `EC2`, `S3`, `SOC2`, `PyQt6`). `_metric_equivalence_key` equates formatting variants (`500000` == `500k`, `$200,000` == `$200k`, `×` == `x`), asserting **`numeric_preservation == 1.0`**.
  2. **Technology Token Preservation (`>= 80%`):** Extracts known tech tokens against `CURATED_TECH_VOCAB` + the user's `SkillsProfile`, using `CASE_SENSITIVE_TECH_TOKENS` for `"Go"` and `"REST"` so lowercase English words don't cause false positives, asserting **`tech_preservation >= 0.8`**.
  3. **Reverse Hallucination Checks:** Fails verification if the rewrite introduces **any** fabricated numeric metric (`len(fabricated_metrics) == 0`) absent from the original bullet OR **any** fabricated technology (`len(fabricated_tech) == 0`) absent from both the original bullet and the candidate's verified `SkillsProfile`.
  4. **Truncation Detection (`check_truncation`):** Flags outputs shorter than **`60%`** of original length (`length_ratio < 0.6`), or lacking terminal punctuation (`.!?)"”`) when shorter than **`85%`**.
  5. **Diff & Similarity Inspection (`compute_diff`, `GET /api/v1/refraction/{refraction_id}/diff`):** Line-level additions/deletions (`difflib.Differ`) and similarity ratio (`difflib.SequenceMatcher`).
- **Self-Healing Retry Loop & Non-Persisting Fallback (`app/services/refraction_service.py`):**
  - Retries up to **`MAX_RETRIES = 2`** times (up to **3 total attempts**), stepping down temperature (`0.50 -> 0.35 -> 0.20`) and injecting structured feedback (`_build_retry_feedback`) listing specific `dropped_metrics`, `dropped_techs`, `fabricated_metrics`, `fabricated_tech`, and truncation alerts.
  - If all retries fail verification, **does NOT persist unverified text**—returns `refraction_id: null`, `reframed_text: original_text`, `used_fallback: true`, and `fallback_reason`.

---

### 5. Coherence-Selected ATS Resume Engine, 4 Templates, 1-Page Auto-Fit & SSRF-Safe PDF

**What it is:**
- **Constrained Coherence Selection (`select_coherent_nodes`, `role_recency_key` in `app/services/resume_service.py`):**
  - Prevents top-K vector search from omitting a candidate's current role or creating awkward 1-bullet orphan company sections:
    1. *Recency Floor:* Reserves `min_recent_bullets` (default `2`) from the most recent role (determined via `Present`/`Current`, `end_date`, `duration` month-year parsing, `start_date`, or `created_at`).
    2. *Top-K Fill:* Fills remaining slots up to `top_experience_nodes` (default `6`) by vector similarity.
    3. *Orphan Prevention:* For older companies with exactly 1 selected bullet, promotes a 2nd bullet (swapping out the lowest-scoring bullet from an over-represented company) or drops the orphan and backfills from represented companies. Single-company histories degrade gracefully to pure top-K.
- **4 Hot-Swappable ATS CSS Templates (`POST /api/v1/resume/{resume_id}/template`):**

| Template | Typography & Page Margins | Intended Audience & Visual Style |
| :--- | :--- | :--- |
| `modern` | Helvetica Neue / Arial (`0.55in × 0.60in`) | Software Engineers & Tech Leads — crisp horizontal rules, balanced spacing |
| `classic` | Georgia / Times New Roman (`0.50in × 0.55in`) | Fintech, Enterprise & Traditional Engineering — serif hierarchy, classic Ivy-style layout |
| `minimal` | System Sans + Monospace Metadata (`0.45in × 0.50in`) | Senior ICs & Systems Engineers — compact margins, monospaced dates/categories, high density |
| `executive` | Segoe UI / System Sans + Navy (`#1e3a8a`) (`0.50in × 0.55in`) | Staff / Principal Engineers & Directors — navy accent header, left-bordered section bars, `Executive Experience` heading |

- **1-Page Overflow Detection & `auto_fit`:**
  - `inspect_page_count()` uses WeasyPrint to report `page_count` and `is_overflowing` (`page_count > 1`).
  - Passing `auto_fit=true` applies `TIGHT_FIT_CSS` (`0.35in × 0.45in` margins, `8.6pt` font) and iteratively trims projects and lowest-scoring bullets until the resume fits on 1 page.
- **SSRF-Safe PDF Rendering + Pure-Python Fallback (`GET /api/v1/resume/{resume_id}/pdf`, `POST /api/v1/resume/render-pdf`):**
  - `validate_html_resource_urls()` and `_SafeURLFetcher` strictly block `file://`, `http://`, `https://`, and relative URLs in resource-fetching tags (`<img>`, `<link>`, `<script>`, `<iframe>`, `<embed>`, `<object data=...>`, CSS `url(...)`, `@import`), allowing only `data:` URIs (and ignoring `<a href>` hyperlinks), returning HTTP `400` on violations.
  - Renders via **WeasyPrint**, falling back to pure-Python **`pydyf`** text-stream PDF output if native GTK3/Pango libraries are unavailable.

---

### 6. Gap-Filler Project Architect, Mock Interview Agent & Loom AI Assistant

**What it is:**
- **Gap-Filler Project Architect (`POST /api/v1/agents/gap-project`, `/stream`):** Reads `missing_keywords` and `present_keywords` from `jd_service.score_match()` and designs a production-grade portfolio project blueprint (`project_name`, `tagline`, `architecture_summary`, `technologies`, phased `milestones` with `deliverables`, `metrics_to_measure`, and draft `resume_bullet_points`).
- **Mock Interview Generator (`POST /api/v1/agents/mock-interview`, `/stream`):** Generates 4 scenario-based technical interview questions tailored to JD skills, each with a `topic` badge and `what_to_look_for` bar-raiser grading rubric.
- **Loom AI Assistant (`POST /api/v1/chat/`, `/stream`):** Conversational assistant configured with `LOOM_SYSTEM_PROMPT` for bullet refinement, interview prep, and architectural trade-offs.
- **Disconnect-Aware SSE Streaming (`app/core/sse.py`):** Streaming endpoints poll `request.is_disconnected()` via `stream_llm_chunks` / `run_cancellable_with_disconnect` to cancel in-flight LLM generation when a client aborts.

---

### 7. Provider-Agnostic AI Layer, Security & Schema Guardrails

**What it is:**
- **LiteLLM Multi-Provider Abstraction (`app/services/llm_service.py`):** Routes text, JSON (with regex repair + retry), and streaming calls through `litellm.acompletion`, defaulting to local **Ollama (`ollama/llama3.1:8b`)** and supporting per-request `model` overrides on chat, refraction, and agent routes.
  - `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` are read from `.env` via `Settings` ([app/core/config.py](app/core/config.py)). Because `Settings` sets `extra="ignore"` without calling `load_dotenv()`, other LiteLLM provider keys (e.g., `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`) should be set in the shell/container environment.
  - Currently uses server-level API configuration (no per-user UI/request BYOK yet; see [ROADMAP.md](ROADMAP.md)).
- **Auto-Selecting Embeddings (`app/services/embedding_service.py`):** Uses local **Ollama `nomic-embed-text` (768d)** when `EMBEDDING_PROVIDER=ollama` or `EMBEDDING_PROVIDER=auto` without `OPENAI_API_KEY`, or **OpenAI `text-embedding-3-small` (1536d)** via `langchain-openai` when `OPENAI_API_KEY` is set.
- **Startup Embedding Dimension Guard (`app/core/database.py`):** `validate_embedding_dimensions()` runs during FastAPI `lifespan` startup, querying PostgreSQL `pg_attribute` to raise a `RuntimeError` if DB `VECTOR(...)` columns disagree with `settings.EMBEDDING_DIMENSIONS` (e.g., `768` vs `1536`).
- **Optional JWT / API-Key Auth & Ownership Enforcement (`app/core/security.py`):**
  - When `AUTH_ENABLED=false` (default), local single-user workflows remain zero-config.
  - When `AUTH_ENABLED=true`, protected routes require a valid HS256 Bearer JWT (`create_access_token` / `decode_access_token`) or static `API_KEY` (via `Bearer` or `X-API-Key`, optional `X-User-Id`), and Vault/Resume routes enforce `user_id` ownership (`403` on cross-user access).

---

### 8. Modular Next.js 16 Studio & Multi-Layer Testing

**What it is:**
- **Dark-Mode Developer Studio (`frontend/src/`):** Next.js 16.4 + React 19.3 + Tailwind CSS v4 studio organized into modular components under `WorkspaceShell.tsx` with **URL-synced state (`?tab=...&session_id=...&resume_id=...`)**, browser `popstate` support, non-blocking toasts, live API/DB health badge, and 1-click Vault re-sync.
- **Automated Testing Across 3 Layers:**
  - **Fast Mocked Backend Suite (`tests/`, excluding live E2E):** Uses `tests/conftest.py` (`FakeSession` in-memory SQLAlchemy stand-in) covering diff guardrails, alias matching, refraction retries, coherence selection, 1-page fitting, SSRF prevention, JWT/API-key auth, SSE streaming/disconnects, DB dimension guard, and Vault CRUD (`76` tests, no DB or LLM required).
  - **Frontend Component Suite (`frontend/src/__tests__/`):** Vitest + React Testing Library + jsdom covering `WorkspaceShell` URL sync, `ImportResumeModal`, `ResumeStudioTab` overflow banner, `JDMatchTab` verification badges/streaming, `AgentsTab`, `ChatTab`, and `VaultTab` (`14` tests across `4` test files).
  - **Live-Stack E2E Verification (`tests/test_e2e_comprehensive.py`, `tests/run_e2e_verification.py`):** Validates real PostgreSQL + `pgvector`, Ollama/LLM inference, REST contracts, and a full candidate journey through PDF export.

---

## 🏛 Architecture

```mermaid
flowchart TD
    subgraph UI ["Frontend Studio (Next.js 16 + React 19 + Tailwind CSS v4)"]
        Shell["WorkspaceShell (URL State Sync + Health + Toasts)"]
        T1["VaultTab + Modals (ImportResumeModal, NodeModal, ProjectModal)"]
        T2["JDMatchTab (ScoreBreakdownCard, RefractionDiffCard, SSE Stream)"]
        T3["ResumeStudioTab (TemplateSwitcher, OverflowBanner, PDF Export)"]
        T4["AgentsTab (GapBlueprintCard, MockInterviewCard, SSE Stream)"]
        T5["ChatTab (Loom AI Assistant, SSE Stream)"]
        Shell --> T1 & T2 & T3 & T4 & T5
    end

    subgraph API ["Backend REST & SSE API (FastAPI + Pydantic v2 — /api/v1)"]
        Sec["security.py (Optional HS256 JWT / API-Key Auth + Ownership)"]
        R_Health["/health"]
        R_Ingest["/ingest (Sync, Vault CRUD, parse-resume, commit-profile)"]
        R_JD["/jd (analyze, score, matches)"]
        R_Refract["/refraction (single, batch JD, SSE stream, diff)"]
        R_Resume["/resume (generate, template swap, get, PDF)"]
        R_Agents["/agents (gap-project, mock-interview + SSE streams)"]
        R_Chat["/chat (+ SSE stream)"]
        Sec --> R_Ingest & R_JD & R_Refract & R_Resume & R_Agents & R_Chat
    end

    subgraph Services ["Core Services & Guardrails"]
        S_Embed["EmbeddingService (Ollama 768d / OpenAI 1536d)"]
        S_LLM["LLMService (LiteLLM Router + JSON Repair)"]
        S_Parser["ResumeParserService (PDF/DOCX -> ParsedProfileSchema)"]
        S_JD["JDService + aliases.py (60% Cosine + 40% Canonical Aliases)"]
        S_Refract["RefractionService (6 Lenses + Temperature Step-Down + Fallback)"]
        S_Diff["DiffService (100% Metrics, >=80% Tech, Reverse Checks, Truncation)"]
        S_Resume["ResumeService (Coherence Selector, 4 CSS Templates, 1-Page Fit, SSRF Guard, WeasyPrint/pydyf)"]
        S_Agent["AgentService & ChatService + sse.py"]
    end

    subgraph Storage ["PostgreSQL 16 + pgvector (Alembic Schema + Dimension Guard)"]
        DB[("users • experience_nodes • projects\nskills_profile • refractions\njd_sessions • resume_outputs")]
    end

    UI -->|REST / SSE + Bearer Auth| API
    R_Health --> DB
    R_Ingest --> S_Parser --> S_LLM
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

Defined in [`app/db/models.py`](app/db/models.py) and [`alembic/versions/001_initial_schema.py`](alembic/versions/001_initial_schema.py) (baseline matching historical SQL scripts in [`migrations/`](migrations/)):

| Table | Purpose | Key Indexes |
| :--- | :--- | :--- |
| `users` | Candidate email, JSONB `personal_info` (name, label, phone, location, LinkedIn, GitHub), and `summary` | Unique `email` |
| `experience_nodes` | Individual career achievement bullets (`company`, `role`, `duration`, `start_date`, `end_date`, `raw_text`, `tags[]`, `embedding`) | HNSW (`vector_cosine_ops`), GIN (`tags`), `(user_id)`, `(user_id, company)` |
| `projects` | Portfolio/side projects (`name`, `description`, `tags[]`, `embedding`) | HNSW (`vector_cosine_ops`), GIN (`tags`) |
| `skills_profile` | Categorized candidate skills (`skill_name`, `category`, JSONB `details`) | Foreign key `user_id` |
| `refractions` | Cached lens-specific rewrites (`source_id`, `source_type`, `lens`, `reframed_text`, `embedding`) | Unique `(source_id, lens)`, HNSW (`vector_cosine_ops`), B-Tree `(source_id, lens)` |
| `jd_sessions` | Analyzed job descriptions (`jd_text`, extracted `keywords[]`, `jd_embedding`) | HNSW (`vector_cosine_ops`), GIN (`keywords`) |
| `resume_outputs` | Compiled HTML resume snapshots (`experience_node_ids[]`, `project_ids[]`, `final_content`) | Foreign key `user_id` |

---

## 🛠 Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend API** | Python 3.13+, FastAPI, Uvicorn, Pydantic v2, Pydantic Settings, PyJWT, python-multipart |
| **Database & Vector Search** | PostgreSQL 16, `pgvector` (HNSW cosine distance `<=>`), SQLAlchemy 2.0, `psycopg2-binary`, Alembic |
| **LLM & Embeddings** | LiteLLM (Ollama, OpenAI, Anthropic, DeepSeek, Grok, etc.), `httpx` (Ollama `/api/embed`), `langchain-openai` (optional OpenAI embeddings) |
| **Parsing & Guardrails** | `pypdf`, `python-docx`, Python stdlib `difflib` (`Differ`, `SequenceMatcher`), regex token & SSRF URL validators |
| **PDF Compilation** | WeasyPrint (primary HTML/CSS-to-PDF with 1-page overflow detection & SSRF-safe fetcher) + pure-Python `pydyf` fallback |
| **Frontend Studio** | Next.js 16.4 (App Router, Turbopack), React 19.3, TypeScript 5, Tailwind CSS v4 (`@tailwindcss/turbopack`), Lucide React |
| **Testing & Tooling** | Pytest, `pytest-asyncio`, `pytest-cov`, Vitest, React Testing Library, jsdom, Ruff, Black, Mypy, ESLint |

---

## 📁 Repository Structure

```text
LoomResume/
├── app/
│   ├── ai/agents/
│   │   └── base.py                  # Abstract BaseAgent interface (reserved for future agent subclasses)
│   ├── api/v1/
│   │   ├── agents.py                # /api/v1/agents (gap-project, mock-interview + SSE streams)
│   │   ├── chats.py                 # /api/v1/chat (+ SSE stream)
│   │   ├── health.py                # /api/v1/health
│   │   ├── ingest.py                # /api/v1/ingest (JSON sync, Vault CRUD, parse-resume, commit-profile)
│   │   ├── jd.py                    # /api/v1/jd (analyze, score, matches)
│   │   ├── refraction.py            # /api/v1/refraction (single, batch JD, SSE stream, diff)
│   │   └── resume.py                # /api/v1/resume (generate, template swap, get, PDF export, render-pdf)
│   ├── core/
│   │   ├── aliases.py               # Canonical tech alias normalization (TECH_ALIASES)
│   │   ├── config.py                # Pydantic Settings (.env loading)
│   │   ├── database.py              # SQLAlchemy engine, pgvector init, startup dimension guard
│   │   ├── logging.py               # Stdout + daily rotating file logger (logs/)
│   │   ├── security.py              # Optional HS256 JWT / static API-key auth + user resolution
│   │   └── sse.py                   # SSE event formatting & disconnect-aware task cancellation
│   ├── db/
│   │   └── models.py                # SQLAlchemy ORM models + custom VECTOR type
│   ├── schemas/
│   │   └── schemas.py               # Pydantic request/response contracts (including ParsedProfileSchema)
│   ├── scripts/
│   │   └── ingest.py                # CLI/API profile ingestion into PostgreSQL + embeddings
│   ├── services/
│   │   ├── agent_service.py         # Gap-filler project architect & mock interview generator
│   │   ├── chat_service.py          # Conversational Loom assistant
│   │   ├── diff_service.py          # 100% metric, >=80% tech, reverse hallucination & truncation guardrails
│   │   ├── embedding_service.py     # Auto-selecting Ollama (768d) / OpenAI (1536d) embedder
│   │   ├── jd_service.py            # JD extraction & 60/40 hybrid match scoring with aliases
│   │   ├── llm_service.py           # Unified LiteLLM text, JSON (with repair) & stream generator
│   │   ├── refraction_service.py    # 6-lens rewriter, structured retry loop & non-persisting fallback
│   │   ├── resume_parser_service.py # PDF/DOCX validator, text extractor & LLM draft structurer
│   │   ├── resume_service.py        # Coherence selector, 4 CSS templates, 1-page auto-fit & SSRF-safe PDF
│   │   └── retrieval_service.py     # pgvector HNSW similarity queries
│   └── main.py                      # FastAPI entry point, CORS, lifespan startup validation
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── page.tsx             # Suspense wrapper rendering WorkspaceShell
│   │   │   ├── layout.tsx           # Root layout & Geist fonts
│   │   │   └── globals.css          # Tailwind CSS v4 entry
│   │   ├── components/
│   │   │   ├── WorkspaceShell.tsx   # Main navigation, URL state sync, health badge & toasts
│   │   │   ├── agents/              # AgentsTab, GapBlueprintCard, MockInterviewCard
│   │   │   ├── chat/                # ChatTab (SSE streaming)
│   │   │   ├── jd/                  # JDMatchTab, ScoreBreakdownCard, RefractionDiffCard
│   │   │   ├── resume/              # ResumeStudioTab, TemplateSwitcher, OverflowBanner
│   │   │   └── vault/               # VaultTab, ImportResumeModal, NodeModal, ProjectModal
│   │   ├── lib/
│   │   │   ├── api.ts               # Typed API client, SSE consumers & auth headers
│   │   │   └── types.ts             # Shared TypeScript domain interfaces
│   │   └── __tests__/               # Vitest + RTL component & page tests (4 files)
│   ├── next.config.ts               # Next.js 16 + Turbopack Tailwind config
│   ├── vitest.config.mts            # Vitest jsdom & V8 coverage config
│   ├── vitest.setup.ts
│   └── package.json
├── alembic/
│   ├── env.py
│   └── versions/
│       └── 001_initial_schema.py    # Squashed baseline schema migration (pgvector, tables, HNSW & GIN)
├── migrations/                      # Historical SQL migrations (001 through 010)
├── data/
│   └── master_profile.json          # Canonical source-of-truth career profile
├── tests/
│   ├── conftest.py                  # In-memory FakeSession & FastAPI TestClient fixtures
│   ├── run_e2e_verification.py      # Standalone 3-phase E2E verification runner (live DB + LLM)
│   ├── test_api_and_services.py     # API route, LLM, embedding & error-branch unit tests
│   ├── test_database.py             # Startup embedding dimension mismatch guard tests
│   ├── test_diff_service.py         # Anti-hallucination & reverse-check guardrail unit tests
│   ├── test_e2e_comprehensive.py    # Live-stack Pytest E2E suite (PostgreSQL + Ollama)
│   ├── test_jd_service.py           # Canonical tech alias & hybrid scoring unit tests
│   ├── test_refraction_service.py   # Retry feedback, temp step-down & fallback unit tests
│   ├── test_resume_service.py       # Coherence selector, 1-page auto-fit & PDF unit tests
│   ├── test_retrieval_service.py    # pgvector retrieval query unit tests
│   ├── test_security.py             # SSRF prevention & JWT/API-key auth tests
│   ├── test_sse.py                  # SSE lifecycle & client disconnect cancellation tests
│   └── test_vault_endpoints.py      # Vault CRUD, cache invalidation & resume importer tests
├── docker-compose.yml               # pgvector/pgvector:pg16 + FastAPI container stack
├── Dockerfile                       # Python 3.13 + WeasyPrint system deps image (runs alembic upgrade head)
├── pyproject.toml                   # Python dependencies & tool configs (black, ruff, mypy, pytest)
├── alembic.ini                      # Alembic config
├── .env.example                     # Environment variable template
├── README.md                        # System documentation
└── ROADMAP.md                       # Current status, known gaps & planning roadmap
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

# Apply the squashed Alembic schema migration (enables pgvector, tables, HNSW & GIN indexes)
alembic upgrade head
```

### 3. Install Python Dependencies & Ingest Your Career Profile
```bash
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -e .[dev]

# Edit data/master_profile.json with your own profile (or upload a PDF/DOCX in the UI), then ingest:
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
To run both PostgreSQL and FastAPI inside Docker (`Dockerfile` runs `alembic upgrade head` automatically on startup; if connecting to Ollama on your host machine, point `OLLAMA_API_BASE` to `http://host.docker.internal:11434`):
```bash
docker compose up -d --build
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
| `EMBEDDING_PROVIDER` | `auto` | `"auto"` (uses Ollama unless `OPENAI_API_KEY` is set), `"ollama"`, or `"openai"` |
| `OLLAMA_EMBEDDING_MODEL` | `nomic-embed-text` | Ollama embedding model name |
| `EMBEDDING_DIMENSIONS` | `768` | Vector column size (`768` for `nomic-embed-text`; set to `1536` before running `alembic upgrade head` if using OpenAI embeddings) |
| `AUTH_ENABLED` | `false` | Optional Bearer JWT / API-key auth enforcement (`true` for hosted deployments) |
| `JWT_SECRET_KEY` | `loom-resume-dev-secret-change-in-production` | HS256 signing secret when `AUTH_ENABLED=true` |
| `API_KEY` | `None` | Optional static API key accepted via Bearer or `X-API-Key` header |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000/api/v1` | Frontend API base URL override in `frontend/` |
| `NEXT_PUBLIC_API_TOKEN` | `undefined` | Optional fallback Bearer token used by `frontend/src/lib/api.ts` when `localStorage.loom_auth_token` is unset |

> **Provider Key Note:** `Settings` sets `extra="ignore"` and does not invoke `load_dotenv()`. If using other LiteLLM providers (such as `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`, or `XAI_API_KEY`), pass them in your shell or container environment rather than only inside `.env`. Likewise, if you set `OPENAI_API_KEY` strictly for LLM chat/refraction on an existing 768-dim database, explicitly set `EMBEDDING_PROVIDER=ollama` so embeddings stay at 768 dimensions.

---

## 📡 API Reference

All routes are served under `/api/v1` (except the root status probe `/`). When `AUTH_ENABLED=true`, routes (other than `/health/`) require `Authorization: Bearer <jwt-or-api-key>` or `X-API-Key`.

### Health & Ingestion / Experience Vault CRUD
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Root API alive check |
| `GET` | `/api/v1/health/` | Database connectivity probe (`SELECT 1`) |
| `POST` | `/api/v1/ingest/` | Trigger profile ingestion from `data/master_profile.json` (or custom `profile_path`) |
| `GET` | `/api/v1/ingest/vault` | Fetch full vault (`user`, `nodes`, `projects`, `skills`) |
| `PUT` | `/api/v1/ingest/profile` | Update candidate `personal_info` fields and `summary` |
| `POST` | `/api/v1/ingest/nodes` | Create an experience node and generate its vector embedding |
| `PUT` | `/api/v1/ingest/nodes/{node_id}` | Update an experience node; refreshes embedding and invalidates cached refractions if `raw_text` changed |
| `DELETE` | `/api/v1/ingest/nodes/{node_id}` | Delete an experience node and cascade-delete cached refractions |
| `POST` | `/api/v1/ingest/parse-resume` | Extract selectable PDF/DOCX text into a structured `ParsedProfileSchema` draft without mutating DB |
| `POST` | `/api/v1/ingest/commit-profile` | Persist a user-reviewed `ParsedProfileSchema` draft idempotently with batch embeddings |
| `POST` | `/api/v1/ingest/projects` | Create a project with vector embedding |
| `PUT` | `/api/v1/ingest/projects/{project_id}` | Update a project and refresh embedding if `description` changed |
| `DELETE` | `/api/v1/ingest/projects/{project_id}` | Delete a project |
| `POST` | `/api/v1/ingest/skills` | Add a skill with category |
| `DELETE` | `/api/v1/ingest/skills/{skill_id}` | Delete a skill |

### Job Description Analysis & Matching
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/jd/analyze` | Extract keywords/technologies/role level via LLM, embed JD, and save session |
| `GET` | `/api/v1/jd/{session_id}/score?user_id={id}` | Compute 60/40 hybrid score, semantic/alias-normalized keyword sub-scores, present/missing keywords, and top matches |
| `GET` | `/api/v1/jd/{session_id}/matches?user_id={id}` | Retrieve top ranked experience nodes for the JD session |

### Role Refraction & Diff Verification
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/refraction/` | Refract one experience node through a selected lens (optional `model` override) with guardrail retries & safe fallback |
| `POST` | `/api/v1/refraction/jd/{session_id}` | Batch refract top matching nodes for a JD session (auto-selects lens if omitted; optional `model` override) |
| `POST` | `/api/v1/refraction/jd/{session_id}/stream` | Stream batch JD refraction progress, retry state, and verification results via SSE |
| `GET` | `/api/v1/refraction/{refraction_id}/diff` | Retrieve line diff, truncation check, and factual token verification details |

### Resume Compilation & PDF Export
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/resume/generate` | Compile and persist a coherence-selected HTML resume (`template`: `modern`, `classic`, `minimal`, `executive`; optional `auto_fit`) |
| `GET` | `/api/v1/resume/{resume_id}` | Fetch persisted resume HTML, `page_count`, and `is_overflowing` metadata |
| `POST` | `/api/v1/resume/{resume_id}/template` | Hot-swap template styling and optional `auto_fit` compaction on an existing resume |
| `GET` | `/api/v1/resume/{resume_id}/pdf` | Render and stream SSRF-validated resume PDF (WeasyPrint with `pydyf` fallback) |
| `POST` | `/api/v1/resume/render-pdf` | Convert arbitrary SSRF-validated HTML string directly to PDF binary |

### Career Agents & Chat
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/agents/gap-project` | Generate a gap-filler architecture blueprint targeting missing JD keywords (optional `model`) |
| `POST` | `/api/v1/agents/gap-project/stream` | Stream gap-filler project blueprint generation via SSE |
| `POST` | `/api/v1/agents/mock-interview` | Generate 4 scenario-based technical interview questions & grading rubrics (optional `model`) |
| `POST` | `/api/v1/agents/mock-interview/stream` | Stream mock interview generation via SSE |
| `POST` | `/api/v1/chat/` | Send a message to the Loom Career Identity Assistant (optional `model`, `system_prompt`, `temperature`) |
| `POST` | `/api/v1/chat/stream` | Stream Loom Career Identity Assistant responses via SSE |

---

## 💻 Frontend Studio

The Next.js studio at [http://localhost:3000](http://localhost:3000) surfaces the full workflow across **5 URL-synced tabs** (`?tab=vault|jd|resume|gap|chat&session_id=...&resume_id=...`):

1. **Experience Vault:** Inspect and edit your Master Profile Summary, upload a PDF/DOCX resume via **Import Resume** to review and edit extracted bullets before committing, add/edit/delete Experience Nodes and Key Projects, manage categorized Skills, and trigger **Re-sync Vault** from `master_profile.json`.
2. **JD Match & Refract:** Paste any target Job Description (or load the built-in Sample Senior Platform JD), view Overall / Semantic / ATS Keyword Match scores and alias-normalized Present vs. Missing Keyword badges, choose one of the 6 Refraction Lenses, and refract top matched nodes individually or via **Stream Batch Refract All** with live status, `Verified` / `Fallback to Raw Text` badges, and Metrics/Tech preservation indicators.
3. **Resume Studio:** Preview the tailored resume HTML, hot-swap between **Modern Clean**, **Classic Ivy**, **Tech Minimalist**, and **Executive Accent**, inspect `page_count` and the `OverflowBanner` with 1-click **Auto-Fit to 1 Page**, and download the compiled PDF.
4. **Gap Projects & Mock:** Stream a tailored Gap-Filler Project Blueprint (system summary, phased milestones, and draft resume bullets) and 4 Bar-Raiser Mock Interview Questions for the active JD session.
5. **Loom AI Assistant:** Stream responses directly from Loom to brainstorm narrative tweaks, trade-offs, or interview talking points.

---

## 🧪 Testing & Quality

### Fast Mocked Backend Unit & API Tests (No DB / LLM Required)
Uses `tests/conftest.py` (`FakeSession`) and mocks LLM/embedding calls:
```bash
pytest --ignore=tests/test_e2e_comprehensive.py
```

### Frontend Unit & Component Tests (Vitest + React Testing Library)
```bash
cd frontend
npm test          # Runs Vitest suite
npm run test:cov  # Runs Vitest with V8 coverage
npm run lint      # ESLint check
npm run build     # Next.js production build
```

### Full Live-Stack Test Suite & 3-Phase E2E Verification
Requires PostgreSQL (`pgvector`) with migrated/ingested data and configured LLM + embedding services (e.g., running Ollama):
```bash
# Run the complete Pytest suite (including live DB/LLM integration & E2E suites)
pytest

# Run the formatted 3-Phase E2E verification report (Component -> Interconnect -> Candidate Journey)
python tests/run_e2e_verification.py
```

### Formatting, Linting & Static Type Checking (Backend)
```bash
black --check app tests
ruff check app tests
mypy app
```
