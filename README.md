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
- **Multi-Field Industry Expert Reviewer (`app/services/expert_service.py`, `app/api/v1/experts.py`, `IndustryExpertPanel.tsx`):**
  - Audits compiled resumes against **8 industry rubrics** (`software_engineering`, `finance`, `product_management`, `data_science`, `design`, `healthcare`, `academia`, `sales_growth` under `app/core/industry_rubrics/`) in two stages: deterministic structural/section/page-count checks followed by an LLM domain audit with DiffService-verified bullet rewrite suggestions that can be applied directly back into the Experience Vault.

---

### 6. Gap-Filler Project Architect, Mock Interview Agent & Loom AI Assistant

**What it is:**
- **Gap-Filler Project Architect (`POST /api/v1/agents/gap-project`, `/stream`):** Reads `missing_keywords` and `present_keywords` from `jd_service.score_match()` and designs a production-grade portfolio project blueprint (`project_name`, `tagline`, `architecture_summary`, `technologies`, phased `milestones` with `deliverables`, `metrics_to_measure`, and draft `resume_bullet_points`).
- **Mock Interview Generator (`POST /api/v1/agents/mock-interview`, `/stream`):** Generates 4 scenario-based technical interview questions tailored to JD skills, each with a `topic` badge and `what_to_look_for` bar-raiser grading rubric.
- **Loom AI Assistant (`POST /api/v1/chat/`, `/stream`):** Conversational assistant configured with `LOOM_SYSTEM_PROMPT` for bullet refinement, interview prep, and architectural trade-offs.
- **Disconnect-Aware SSE Streaming (`app/core/sse.py`):** Streaming endpoints poll `request.is_disconnected()` via `stream_llm_chunks` / `run_cancellable_with_disconnect` to cancel in-flight LLM generation when a client aborts.

---

### 7. Provider-Agnostic AI Layer (BYOK), Decoupled Embeddings & Security

**What it is:**
- **LiteLLM Multi-Provider Abstraction + Per-Request BYOK (`app/services/llm_service.py`, `app/core/llm_context.py`, `SettingsModal.tsx`):**
  - Routes text, JSON (with regex repair + retry), and streaming calls through `litellm.acompletion`, supporting local **Ollama (`ollama/llama3.1:8b`)**, custom OpenAI-compatible endpoints (LM Studio, vLLM), and cloud providers (OpenAI, Anthropic, Gemini, DeepSeek, OpenRouter, etc.).
  - **UI BYOK ("Model & Keys" Drawer):** Users can configure a custom model, API key, and base URL in the browser (`sessionStorage` by default, or opt-in `localStorage`), sent per request via `X-LLM-Model`, `X-LLM-Api-Key`, and `X-LLM-Base-Url` headers with zero global key mutation or database key storage.
  - **Server-Side `.env` Configuration:** `Settings` ([app/core/config.py](app/core/config.py)) also supports server-wide defaults via `.env` (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`, `OPENROUTER_API_KEY`, `LLM_API_KEY`, `LLM_API_BASE`).
- **Decoupled Local ONNX Embeddings (`app/services/embedding_service.py`):**
  - Defaults to **`EMBEDDING_PROVIDER=local`** using CPU-only ONNX **`fastembed`** (`BAAI/bge-base-en-v1.5`, **768 dimensions**), decoupling `pgvector` search from whichever LLM provider or BYOK key you choose in the UI.
  - Supports opt-in **`ollama`** (`nomic-embed-text`, 768d) and **`openai`** (`text-embedding-3-small`, 1536d via `langchain-openai` optional extra or built-in HTTP client) overrides.
- **Startup Embedding Dimension Guard (`app/core/database.py`):** `validate_embedding_dimensions()` runs during FastAPI `lifespan` startup, verifying both that `embedding_service.dimensions == settings.EMBEDDING_DIMENSIONS` and that PostgreSQL `VECTOR(...)` columns match `settings.EMBEDDING_DIMENSIONS` (raising `RuntimeError` on mismatch).
- **Optional JWT / API-Key Auth & Ownership Enforcement (`app/core/security.py`):**
  - When `AUTH_ENABLED=false` (default), local single-user workflows remain zero-config.
  - When `AUTH_ENABLED=true`, protected routes require a valid HS256 Bearer JWT (`create_access_token` / `decode_access_token`) or static `API_KEY` (via `Bearer` or `X-API-Key`, optional `X-User-Id`), and Vault/Resume/Expert routes enforce `user_id` ownership (`403` on cross-user access).

---

### 8. Modular Next.js 16 Studio & Multi-Layer Testing

**What it is:**
- **Dark-Mode Developer Studio (`frontend/src/`):** Next.js 16.4 (standalone production build) + React 19.3 + Tailwind CSS v4 studio organized under `WorkspaceShell.tsx` with **URL-synced state (`?tab=...&session_id=...&resume_id=...`)**, browser `popstate` support, **Model & Keys (BYOK)** drawer, non-blocking toasts, live API/DB health badge, and 1-click Vault re-sync.
- **Automated Testing Across 3 Layers:**
  - **Fast Mocked Backend Suite (`tests/`, excluding live E2E):** Uses `tests/conftest.py` (`FakeSession` in-memory SQLAlchemy stand-in) covering diff guardrails, alias matching, refraction retries, coherence selection, 1-page fitting, SSRF prevention, JWT/API-key auth, SSE streaming/disconnects, DB dimension guard, BYOK headers/embeddings, Industry Expert auditing, and Vault CRUD (no DB or LLM required).
  - **Frontend Component Suite (`frontend/src/__tests__/`):** Vitest + React Testing Library + jsdom across `5` test files covering `WorkspaceShell` URL sync, `ImportResumeModal`, `ResumeStudioTab` overflow banner, `SettingsModal` BYOK & `IndustryExpertPanel`, `JDMatchTab` verification badges/streaming, `AgentsTab`, `ChatTab`, and `VaultTab`.
  - **Live-Stack E2E Verification (`tests/test_e2e_comprehensive.py`, `tests/run_e2e_verification.py`):** Validates real PostgreSQL + `pgvector`, Ollama/LLM inference, REST contracts, and a full candidate journey through PDF export.

---

## 🏛 Architecture

```mermaid
flowchart TD
    subgraph UI ["Frontend Studio (Next.js 16 + React 19 + Tailwind CSS v4)"]
        Shell["WorkspaceShell (URL State Sync + SettingsModal BYOK + Health)"]
        T1["VaultTab + Modals (ImportResumeModal, NodeModal, ProjectModal)"]
        T2["JDMatchTab (ScoreBreakdownCard, RefractionDiffCard, SSE Stream)"]
        T3["ResumeStudioTab (TemplateSwitcher, OverflowBanner, IndustryExpertPanel, PDF Export)"]
        T4["AgentsTab (GapBlueprintCard, MockInterviewCard, SSE Stream)"]
        T5["ChatTab (Loom AI Assistant, SSE Stream)"]
        Shell --> T1 & T2 & T3 & T4 & T5
    end

    subgraph API ["Backend REST & SSE API (FastAPI + Pydantic v2 — /api/v1)"]
        Sec["security.py (Optional Auth) + llm_context.py (X-LLM-* BYOK Headers)"]
        R_Health["/health"]
        R_Ingest["/ingest (Sync, Vault CRUD, parse-resume, commit-profile)"]
        R_JD["/jd (analyze, score, matches)"]
        R_Refract["/refraction (single, batch JD, SSE stream, diff)"]
        R_Resume["/resume (generate, template swap, get, PDF)"]
        R_Expert["/experts (fields, review, SSE stream)"]
        R_Agents["/agents (gap-project, mock-interview + SSE streams)"]
        R_Chat["/chat (+ SSE stream)"]
        Sec --> R_Ingest & R_JD & R_Refract & R_Resume & R_Expert & R_Agents & R_Chat
    end

    subgraph Services ["Core Services & Guardrails"]
        S_Embed["EmbeddingService (fastembed 768d default / Ollama 768d / OpenAI 1536d)"]
        S_LLM["LLMService (LiteLLM Router + Per-Call BYOK + JSON Repair)"]
        S_Parser["ResumeParserService (PDF/DOCX -> ParsedProfileSchema)"]
        S_JD["JDService + aliases.py (60% Cosine + 40% Canonical Aliases)"]
        S_Refract["RefractionService (6 Lenses + Temperature Step-Down + Fallback)"]
        S_Diff["DiffService (100% Metrics, >=80% Tech, Reverse Checks, Truncation)"]
        S_Resume["ResumeService (Coherence Selector, 4 CSS Templates, 1-Page Fit, SSRF Guard, WeasyPrint/pydyf)"]
        S_Expert["ExpertService (8 YAML Industry Rubrics + Verified Rewrite Suggestions)"]
        S_Agent["AgentService & ChatService + sse.py"]
    end

    subgraph Storage ["PostgreSQL 16 + pgvector (Alembic Schema + Dimension Guard)"]
        DB[("users • experience_nodes • projects\nskills_profile • refractions\njd_sessions • resume_outputs")]
    end

    UI -->|REST / SSE + Auth + X-LLM-*| API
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
    R_Expert --> S_Expert
    S_Expert --> S_Diff
    S_Expert --> S_LLM
    R_Agents --> S_Agent --> S_LLM
    R_Chat --> S_Agent
```

---

## 🗄 Data Model

Defined in [`app/db/models.py`](app/db/models.py) and Alembic migrations [`001_initial_schema.py`](alembic/versions/001_initial_schema.py) and [`002_resume_meta_and_education.py`](alembic/versions/002_resume_meta_and_education.py) (building on historical SQL scripts in [`migrations/`](migrations/)):

| Table | Purpose | Key Indexes |
| :--- | :--- | :--- |
| `users` | Candidate email, JSONB `personal_info` (name, label, phone, location, LinkedIn, GitHub), JSONB `education`, and `summary` | Unique `email` |
| `experience_nodes` | Individual career achievement bullets (`company`, `role`, `duration`, `start_date`, `end_date`, `raw_text`, `tags[]`, `embedding`) | HNSW (`vector_cosine_ops`), GIN (`tags`), `(user_id)`, `(user_id, company)` |
| `projects` | Portfolio/side projects (`name`, `description`, `tags[]`, `embedding`) | HNSW (`vector_cosine_ops`), GIN (`tags`) |
| `skills_profile` | Categorized candidate skills (`skill_name`, `category`, JSONB `details`) | Foreign key `user_id` |
| `refractions` | Cached lens-specific rewrites (`source_id`, `source_type`, `lens`, `reframed_text`, `embedding`) | Unique `(source_id, lens)`, HNSW (`vector_cosine_ops`), B-Tree `(source_id, lens)` |
| `jd_sessions` | Analyzed job descriptions (`jd_text`, extracted `keywords[]`, `jd_embedding`) | HNSW (`vector_cosine_ops`), GIN (`keywords`) |
| `resume_outputs` | Compiled HTML resume snapshots (`jd_session_id`, `lens`, `template`, `experience_node_ids[]`, `project_ids[]`, `final_content`) | Foreign keys `user_id`, `jd_session_id` |

---

## 🛠 Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend API** | Python 3.13+, FastAPI, Uvicorn, Pydantic v2, Pydantic Settings, PyJWT, PyYAML, python-multipart |
| **Database & Vector Search** | PostgreSQL 16, `pgvector` (HNSW cosine distance `<=>`), SQLAlchemy 2.0, `psycopg2-binary`, Alembic |
| **LLM & Embeddings** | LiteLLM (Ollama, OpenAI, Anthropic, Gemini, DeepSeek, OpenRouter, vLLM/LM Studio), CPU ONNX `fastembed` (`BAAI/bge-base-en-v1.5`, default 768d), `httpx` (Ollama / OpenAI HTTP), optional `langchain-openai` (`[openai]` extra) |
| **Parsing & Guardrails** | `pypdf`, `python-docx`, Python stdlib `difflib` (`Differ`, `SequenceMatcher`), regex token & SSRF URL validators |
| **PDF Compilation** | WeasyPrint (primary HTML/CSS-to-PDF with 1-page overflow detection & SSRF-safe fetcher) + pure-Python `pydyf` fallback |
| **Frontend Studio** | Next.js 16.4 (App Router, Turbopack, standalone output), React 19.3, TypeScript 5, Tailwind CSS v4 (`@tailwindcss/turbopack`), Lucide React |
| **Containers & Testing** | Multi-stage Dockerfiles (`backend` + `frontend` + optional `local-llm` Ollama profile), Pytest, `pytest-asyncio`, `pytest-cov`, Vitest, React Testing Library, jsdom, Ruff, Black, Mypy, ESLint |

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
│   │   ├── experts.py               # /api/v1/experts (fields, review + SSE stream)
│   │   ├── health.py                # /api/v1/health
│   │   ├── ingest.py                # /api/v1/ingest (JSON sync, Vault CRUD, parse-resume, commit-profile)
│   │   ├── jd.py                    # /api/v1/jd (analyze, score, matches)
│   │   ├── refraction.py            # /api/v1/refraction (single, batch JD, SSE stream, diff)
│   │   └── resume.py                # /api/v1/resume (generate, template swap, get, PDF export, render-pdf)
│   ├── core/
│   │   ├── aliases.py               # Canonical tech alias normalization (TECH_ALIASES)
│   │   ├── config.py                # Pydantic Settings (.env loading)
│   │   ├── database.py              # SQLAlchemy engine, pgvector init, startup dimension guard
│   │   ├── industry_rubrics/        # 8 YAML industry review rubrics (software, finance, healthcare, etc.)
│   │   ├── llm_context.py           # Per-request BYOK context & X-LLM-* header dependency
│   │   ├── logging.py               # Stdout + daily rotating file logger (logs/)
│   │   ├── security.py              # Optional HS256 JWT / static API-key auth + user resolution
│   │   └── sse.py                   # SSE event formatting & disconnect-aware task cancellation
│   ├── db/
│   │   └── models.py                # SQLAlchemy ORM models + custom VECTOR type
│   ├── schemas/
│   │   └── schemas.py               # Pydantic request/response contracts (including ParsedProfileSchema & Expert schemas)
│   ├── scripts/
│   │   └── ingest.py                # CLI/API profile ingestion into PostgreSQL + embeddings
│   ├── services/
│   │   ├── agent_service.py         # Gap-filler project architect & mock interview generator
│   │   ├── chat_service.py          # Conversational Loom assistant
│   │   ├── diff_service.py          # 100% metric, >=80% tech, reverse hallucination & truncation guardrails
│   │   ├── embedding_service.py     # Local fastembed ONNX (default 768d) / Ollama (768d) / OpenAI (1536d)
│   │   ├── expert_service.py        # Two-stage deterministic + LLM industry rubric reviewer
│   │   ├── jd_service.py            # JD extraction & 60/40 hybrid match scoring with aliases
│   │   ├── llm_service.py           # Unified LiteLLM router with per-request BYOK & JSON repair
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
│   │   │   ├── SettingsModal.tsx    # Model & Keys (BYOK) slide-over drawer
│   │   │   ├── WorkspaceShell.tsx   # Main navigation, URL state sync, health badge & toasts
│   │   │   ├── agents/              # AgentsTab, GapBlueprintCard, MockInterviewCard
│   │   │   ├── chat/                # ChatTab (SSE streaming)
│   │   │   ├── jd/                  # JDMatchTab, ScoreBreakdownCard, RefractionDiffCard
│   │   │   ├── resume/              # ResumeStudioTab, TemplateSwitcher, OverflowBanner, IndustryExpertPanel
│   │   │   └── vault/               # VaultTab, ImportResumeModal, NodeModal, ProjectModal
│   │   ├── lib/
│   │   │   ├── api.ts               # Typed API client, SSE consumers, Auth & X-LLM-* headers
│   │   │   ├── llmSettings.ts       # Browser BYOK storage helpers (sessionStorage / localStorage)
│   │   │   └── types.ts             # Shared TypeScript domain interfaces
│   │   └── __tests__/               # Vitest + RTL component & page tests (5 files)
│   ├── Dockerfile                   # Multi-stage Node 20 Alpine standalone Next.js image
│   ├── .dockerignore
│   ├── next.config.ts               # Next.js 16 standalone + Turbopack Tailwind config
│   ├── vitest.config.mts            # Vitest jsdom & V8 coverage config
│   ├── vitest.setup.ts
│   └── package.json
├── alembic/
│   ├── env.py
│   └── versions/
│       ├── 001_initial_schema.py           # Squashed baseline schema migration (pgvector, tables, HNSW & GIN)
│       └── 002_resume_meta_and_education.py # Adds users.education and resume_outputs jd_session_id/lens/template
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
│   ├── test_expert_and_byok.py      # Industry Expert reviewer, BYOK context & embedding tests
│   ├── test_jd_service.py           # Canonical tech alias & hybrid scoring unit tests
│   ├── test_refraction_service.py   # Retry feedback, temp step-down & fallback unit tests
│   ├── test_resume_service.py       # Coherence selector, 1-page auto-fit & PDF unit tests
│   ├── test_retrieval_service.py    # pgvector retrieval query unit tests
│   ├── test_security.py             # SSRF prevention & JWT/API-key auth tests
│   ├── test_sse.py                  # SSE lifecycle & client disconnect cancellation tests
│   └── test_vault_endpoints.py      # Vault CRUD, cache invalidation & resume importer tests
├── docker-compose.yml               # pgvector/pgvector:pg16 + FastAPI + Next.js (+ local-llm Ollama profile)
├── Dockerfile                       # Multi-stage Python 3.13 + WeasyPrint + Alembic runtime image
├── .dockerignore
├── pyproject.toml                   # Python dependencies & tool configs (black, ruff, mypy, pytest)
├── alembic.ini                      # Alembic config
├── .env.example                     # Environment variable template
├── README.md                        # System documentation
└── ROADMAP.md                       # Current status, known gaps & planning roadmap
```

---

## ⚡ Quick Start

Choose either **Full Docker Stack** (fastest way to run everything) or **Local Development** (best for editing backend/frontend code).

In both modes, vector embeddings default to **local CPU-only ONNX (`fastembed`, `BAAI/bge-base-en-v1.5`, 768d)**—meaning `pgvector` semantic search works out of the box regardless of whether you run **Ollama locally** or bring **your own cloud API keys**.

### Prerequisites
- **Docker & Docker Compose** (required for PostgreSQL 16 + `pgvector`, or full-stack containers)
- **For Local Development (without Docker app containers):**
  - **Python >= 3.13**
  - **Node.js >= 20** and **npm**
  - *(Optional for local PDF rendering)* Native **WeasyPrint** system libraries (Pango / Cairo / HarfBuzz). The Docker image includes these automatically; if missing locally, LoomResume falls back to pure-Python `pydyf` PDF output (with `page_count` inspection disabled).
- **AI Inference (choose one):**
  - **Local AI (Free / Private):** [Ollama](https://ollama.com/) (bundled via `--profile local-llm` in Docker, or installed locally), LM Studio, or vLLM.
  - **Your Own API Keys:** OpenAI, Anthropic, Google Gemini, DeepSeek, or OpenRouter (configured in the UI **Model & Keys** drawer or `.env`).

---

### Option 1: Full Docker Stack (Recommended)

#### 1A. Clone & Create `.env`
```bash
git clone https://github.com/sarathithikkatt/LoomResume.git
cd LoomResume

# Linux / macOS / Git Bash:
cp .env.example .env

# Windows PowerShell:
# Copy-Item .env.example .env
```

#### 1B. Start Containers (Pick Local Ollama OR Your Own API Keys)

- **Path A — Local AI with Bundled Ollama Container (Free, Zero API Keys):**
  Starts `db`, `backend` (auto-runs `alembic upgrade head`), `frontend`, `ollama`, and `ollama-init` (automatically pulls `OLLAMA_LLM_MODEL`, defaulting to `llama3.1:8b`):
  ```bash
  docker compose --profile local-llm up -d --build
  ```

- **Path B — Your Own Cloud API Keys (or Host-Installed Ollama):**
  Starts `db`, `backend`, and `frontend` **without** downloading the Ollama container:
  ```bash
  docker compose up -d --build
  ```
  - **In the UI (BYOK):** Open [http://localhost:3000](http://localhost:3000), click **Model & Keys** in the header, select **Cloud API**, choose your provider/model, and paste your API key (stored in `sessionStorage` by default, or opt-in `localStorage`).
  - **Or server-side in `.env`:** Set `LLM_DEFAULT_PROVIDER`, `LLM_DEFAULT_MODEL`, and the matching key (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`, `OPENROUTER_API_KEY`, or `LLM_API_KEY` + `LLM_API_BASE`) before running `docker compose up -d --build`.
  - **Using Ollama already running on your host machine?** Set `DOCKER_OLLAMA_API_BASE=http://host.docker.internal:11434` in `.env` (on Linux, add `extra_hosts: ["host.docker.internal:host-gateway"]` under `backend` in `docker-compose.yml`).

#### 1C. Populate Your Vault & Open the App
- **Option 1 (UI):** Open [http://localhost:3000](http://localhost:3000) and upload a PDF/DOCX in **Experience Vault → Import Resume**.
- **Option 2 (CLI):** Edit `data/master_profile.json` (or test with the sample profile) and run:
  ```bash
  docker compose exec backend python -m app.scripts.ingest
  ```
- Frontend Studio: [http://localhost:3000](http://localhost:3000)
- Backend Swagger / Health: [http://localhost:8000/docs](http://localhost:8000/docs) • [http://localhost:8000/api/v1/health/](http://localhost:8000/api/v1/health/)

---

### Option 2: Local Development (Python `.venv` + Next.js Dev Server)

#### 1. Clone & Create `.env`
```bash
git clone https://github.com/sarathithikkatt/LoomResume.git
cd LoomResume

# Linux / macOS / Git Bash:
cp .env.example .env

# Windows PowerShell:
# Copy-Item .env.example .env
```

#### 2. Configure AI & Embeddings (Before Migrating the Database)

- **Path A — Local AI with Ollama (or LM Studio / vLLM):**
  1. Install and start [Ollama](https://ollama.com/) (`http://localhost:11434`), then pull a chat model:
     ```bash
     ollama pull llama3.1:8b
     ```
  2. Keep `.env` defaults (`LLM_DEFAULT_MODEL=ollama/llama3.1:8b`, `EMBEDDING_PROVIDER=local`, `EMBEDDING_DIMENSIONS=768`).
     *(Embeddings run locally on CPU via `fastembed` `BAAI/bge-base-en-v1.5`, so you don't need an Ollama embedding model unless you set `EMBEDDING_PROVIDER=ollama` and pull `nomic-embed-text`.)*
  3. **Using LM Studio, vLLM, or another OpenAI-compatible server?** Either configure **Self-Hosted** in the UI **Model & Keys** drawer (`Endpoint Base URL`, e.g., `http://localhost:1234/v1`), or set `LLM_DEFAULT_MODEL` and `LLM_API_BASE` in `.env`.

- **Path B — Using Your Own API Keys (OpenAI, Anthropic, Gemini, DeepSeek, OpenRouter):**
  - **B1 (Recommended): UI BYOK ("Model & Keys" Drawer)**
    Leave `.env` at its defaults (`EMBEDDING_PROVIDER=local`, `EMBEDDING_DIMENSIONS=768`). Once the app is running, click **Model & Keys** in the top bar, switch to **Cloud API**, choose your provider and model, and paste your API key. Keys are sent per request via `X-LLM-*` headers while embeddings remain local 768d ONNX.
  - **B2: Server-Side Defaults in `.env`**
    Set your default model and key in `.env` (used for CLI/Swagger/default requests):
    ```env
    # OpenAI example:
    LLM_DEFAULT_PROVIDER=openai
    LLM_DEFAULT_MODEL=gpt-4o
    OPENAI_API_KEY=sk-...

    # Or Anthropic / Gemini / DeepSeek / OpenRouter:
    # LLM_DEFAULT_PROVIDER=anthropic
    # LLM_DEFAULT_MODEL=claude-sonnet-4-20250514   # or gemini/gemini-2.5-flash, deepseek/deepseek-chat
    # ANTHROPIC_API_KEY=sk-ant-...

    # Keep local 768d embeddings (free, zero re-indexing if you switch LLM providers):
    EMBEDDING_PROVIDER=local
    EMBEDDING_DIMENSIONS=768
    ```
  - **B3 (Optional): OpenAI Cloud Embeddings (`1536` dims)**
    If you specifically want `text-embedding-3-small` instead of local `fastembed`, set these **before** running `alembic upgrade head`:
    ```env
    OPENAI_API_KEY=sk-...
    EMBEDDING_PROVIDER=openai
    EMBEDDING_DIMENSIONS=1536
    ```

> **Switching Embedding Dimensions (`768` ↔ `1536`):** Startup `validate_embedding_dimensions()` rejects mismatches between `EMBEDDING_DIMENSIONS`, the active provider, and PostgreSQL column dimensions. If you switch between `768` (`local`/`ollama`) and `1536` (`openai`) after migrating, reset the DB volume and re-ingest:
> ```bash
> docker compose down -v
> docker compose up -d db
> alembic upgrade head
> python -m app.scripts.ingest
> ```

#### 3. Create Virtual Environment & Install Backend Dependencies
```bash
python -m venv .venv

# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -e ".[dev]"
# Optional: include langchain-openai if using EMBEDDING_PROVIDER=openai
# pip install -e ".[dev,openai]"
```

#### 4. Start PostgreSQL (`pgvector`) & Apply Schema Migrations
```bash
# Start PostgreSQL 16 with pgvector
docker compose up -d db

# Apply Alembic migrations (enables pgvector, tables, HNSW & GIN indexes, education & resume metadata)
alembic upgrade head
```

#### 5. Populate Your Experience Vault (CLI or UI)
- **CLI:** Edit `data/master_profile.json` (or keep the sample profile) and ingest:
  ```bash
  python -m app.scripts.ingest
  ```
- **UI:** Skip the CLI step and upload a PDF/DOCX in **Experience Vault → Import Resume** once running.

#### 6. Start the Backend API Server
```bash
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- Swagger / OpenAPI Docs: [http://localhost:8000/docs](http://localhost:8000/docs)
- Health Check: [http://localhost:8000/api/v1/health/](http://localhost:8000/api/v1/health/)

#### 7. Launch the Next.js Frontend Studio
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open [http://localhost:3000](http://localhost:3000).

*(Optional)* Create `frontend/.env.local` if pointing to a custom backend URL or enabling `AUTH_ENABLED=true`:
```env
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
# NEXT_PUBLIC_API_TOKEN=<jwt-or-static-api-key>
```

---

## ⚙️ Configuration

Environment variables are loaded from `.env` via `app/core/config.py` (see [.env.example](.env.example)):

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DATABASE_URL` | `postgresql://postgres:password@localhost:5432/loom_resume` | Full PostgreSQL connection string (overrides individual `POSTGRES_*` fields if set) |
| `LOG_LEVEL` | `INFO` | Logging verbosity (`logs/loom_resume_YYYY-MM-DD.log` + stdout) |
| `LLM_DEFAULT_PROVIDER` | `ollama` | Default LLM provider label |
| `LLM_DEFAULT_MODEL` | `ollama/llama3.1:8b` | Default LiteLLM model string (`ollama/llama3.1:8b`, `gpt-4o`, `claude-sonnet-4-20250514`, `gemini/gemini-2.5-flash`, `deepseek/deepseek-chat`, etc.) |
| `OLLAMA_API_BASE` | `http://localhost:11434` | Ollama server URL (`DOCKER_OLLAMA_API_BASE` overrides this inside Docker Compose; defaults to `http://ollama:11434`) |
| `OLLAMA_LLM_MODEL` | `llama3.1:8b` | Model pulled automatically by Docker Compose `ollama-init` when running `--profile local-llm` |
| `LLM_API_BASE` / `LLM_API_KEY` | `None` | Optional fallback base URL & API key for OpenAI-compatible servers (vLLM, LM Studio, LiteLLM proxies) |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` / `DEEPSEEK_API_KEY` / `OPENROUTER_API_KEY` | `None` | Optional server-side cloud LLM keys read from `.env` (can be overridden per request in the UI **Model & Keys** drawer) |
| `EMBEDDING_PROVIDER` | `local` | `"local"` (CPU ONNX `fastembed`, default), `"ollama"`, `"openai"`, or `"auto"` |
| `LOCAL_EMBEDDING_MODEL` | `BAAI/bge-base-en-v1.5` | `fastembed` ONNX embedding model (`768` dims; optional `LOCAL_EMBEDDING_CACHE_DIR` cache path) |
| `OLLAMA_EMBEDDING_MODEL` | `nomic-embed-text` | Ollama embedding model (`768` dims when `EMBEDDING_PROVIDER=ollama`) |
| `EMBEDDING_DIMENSIONS` | `768` | Vector column size (`768` for `fastembed`/`nomic-embed-text`; set to `1536` **before** `alembic upgrade head` if using `EMBEDDING_PROVIDER=openai`) |
| `AUTH_ENABLED` | `false` | Optional Bearer JWT / API-key auth enforcement (`true` for hosted deployments) |
| `JWT_SECRET_KEY` | `loom-resume-dev-secret-change-in-production` | HS256 signing secret when `AUTH_ENABLED=true` |
| `API_KEY` | `None` | Optional static API key accepted via Bearer or `X-API-Key` header |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000/api/v1` | Frontend API base URL override in `frontend/.env.local` (or Docker build arg/env) |
| `NEXT_PUBLIC_API_TOKEN` | `undefined` | Optional fallback Bearer token used by `frontend/src/lib/api.ts` when `localStorage.loom_auth_token` is unset |

---

## 📡 API Reference

All routes are served under `/api/v1` (except the root status probe `/`). When `AUTH_ENABLED=true`, routes (other than `/health/`) require `Authorization: Bearer <jwt-or-api-key>` or `X-API-Key`. All LLM-powered endpoints (`/ingest/parse-resume`, `/jd/analyze`, `/refraction/*`, `/experts/review*`, `/agents/*`, `/chat/*`) also accept optional per-request BYOK headers (`X-LLM-Model`, `X-LLM-Api-Key`, `X-LLM-Base-Url`).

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

### Industry Expert Review
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/experts/fields` | List all 8 supported industry rubrics and structural standards |
| `POST` | `/api/v1/experts/review` | Run 2-stage deterministic + LLM industry expert audit with DiffService-verified rewrites |
| `POST` | `/api/v1/experts/review/stream` | Stream Stage 1 deterministic checks and Stage 2 LLM expert audit via SSE |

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

The Next.js studio at [http://localhost:3000](http://localhost:3000) surfaces the full workflow across **5 URL-synced tabs** (`?tab=vault|jd|resume|gap|chat&session_id=...&resume_id=...`) plus a global **Model & Keys (BYOK)** slide-over drawer:

1. **Experience Vault:** Inspect and edit your Master Profile Summary, upload a PDF/DOCX resume via **Import Resume** to review and edit extracted bullets before committing, add/edit/delete Experience Nodes and Key Projects, manage categorized Skills, and trigger **Re-sync Vault** from `master_profile.json`.
2. **JD Match & Refract:** Paste any target Job Description (or load the built-in Sample Senior Platform JD), view Overall / Semantic / ATS Keyword Match scores and alias-normalized Present vs. Missing Keyword badges, choose one of the 6 Refraction Lenses, and refract top matched nodes individually or via **Stream Batch Refract All** with live status, `Verified` / `Fallback to Raw Text` badges, and Metrics/Tech preservation indicators.
3. **Resume Studio:** Preview the tailored resume HTML, hot-swap between **Modern Clean**, **Classic Ivy**, **Tech Minimalist**, and **Executive Accent**, inspect `page_count` and the `OverflowBanner` with 1-click **Auto-Fit to 1 Page**, run the **Industry Expert** audit (`IndustryExpertPanel`) across 8 domain rubrics with 1-click verified rewrite application, and download the compiled PDF.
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
