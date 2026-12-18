# LoomResume Roadmap & Planning Reference

> **Purpose:** Grounded engineering snapshot of what is currently implemented, known bugs and architectural constraints observed in the codebase, and prioritized next phases for planning. See [README.md](README.md) for full architecture, endpoints, configuration, and setup commands.

---

## 1. Current Baseline (Implemented & Verified)

### Backend (`app/`)
- **Database & Migrations:** PostgreSQL 16 + `pgvector` with squashed Alembic baseline (`alembic/versions/001_initial_schema.py`) covering 7 tables (`users`, `experience_nodes`, `projects`, `skills_profile`, `refractions`, `jd_sessions`, `resume_outputs`), HNSW cosine indexes, GIN array indexes, and B-Tree indexes. Startup `validate_embedding_dimensions()` (`app/core/database.py`) raises `RuntimeError` if DB `VECTOR(...)` column dimensions diverge from `settings.EMBEDDING_DIMENSIONS`.
- **Experience Vault & Resume Importer (`app/api/v1/ingest.py`, `app/scripts/ingest.py`, `app/services/resume_parser_service.py`):**
  - Batch sync from `data/master_profile.json` and full Vault CRUD (`GET /vault`, `PUT /profile`, `POST/PUT/DELETE` for nodes/projects/skills).
  - Automatic embedding refresh and stale `Refraction` cache invalidation when `ExperienceNode.raw_text` changes; metadata-only edits preserve cached refractions; node deletion cascades to `Refraction` rows.
  - PDF/DOCX importer (`/parse-resume` + `/commit-profile`) with extension/MIME validation, 5 MB limit, `< 50` char scanned-PDF rejection (`422`), LLM structuring (`15,000` char cap) into reviewable `ParsedProfileSchema`, and idempotent DB commit.
- **JD Analysis & 60/40 Hybrid Matching (`app/services/jd_service.py`, `app/core/aliases.py`):**
  - LLM keyword/tech/role-level extraction + `pgvector` embedding.
  - 60% semantic cosine similarity (top 5 nodes; also surfaces top 5 projects in `top_matches`) + 40% lexical overlap normalized via `TECH_ALIASES` (`normalize_tech_token`, `canonical_key_map`) while preserving original JD badge casing.
- **Multi-Lens Refraction & Anti-Hallucination Guardrails (`app/services/refraction_service.py`, `app/services/diff_service.py`):**
  - 6 lenses (`platform`, `infrastructure`, `leadership`, `business_impact`, `data_engineering`, `security`) + `_auto_select_lens()` + `(source_id, lens)` DB caching.
  - Deterministic verification (`DiffService.full_verify`): **100%** numeric metric preservation (with equivalence normalization like `500000` == `500k` and identifier exclusions like `k8s`, `EC2`, `S3`, `SOC2`, `PyQt6`), **`>= 80%`** technology preservation (`CURATED_TECH_VOCAB` + user `SkillsProfile`, case-sensitive `"Go"` / `"REST"`), **reverse hallucination checks** (zero fabricated metrics or unverified technologies), and truncation detection.
  - Up to `MAX_RETRIES = 2` (3 attempts) with temperature step-down (`0.50 -> 0.35 -> 0.20`), structured retry feedback, and **non-persisting fallback** (`used_fallback: true`, returns original `raw_text`).
- **Resume Compilation & PDF Pipeline (`app/services/resume_service.py`, `app/api/v1/resume.py`):**
  - `select_coherent_nodes()` enforces `min_recent_bullets=2` recency floor, top-K fill, and 1-bullet orphan company elimination.
  - 4 ATS CSS templates (`modern`, `classic`, `minimal`, `executive`), WeasyPrint `inspect_page_count()`, `auto_fit` (`TIGHT_FIT_CSS` + iterative project/bullet trimming to 1 page), SSRF-safe URL checking (`validate_html_resource_urls`, `_SafeURLFetcher` allowing only `data:` resource URIs), and pure-Python `pydyf` fallback.
- **Career Agents, Chat & SSE Streaming (`app/services/agent_service.py`, `app/services/chat_service.py`, `app/core/sse.py`):**
  - Sync and SSE streaming endpoints for batch JD refraction, gap-filler project blueprints, mock interview rubrics, and Loom chat, with disconnect polling (`request.is_disconnected()`) to cancel in-flight LLM tasks.
- **Security (`app/core/security.py`):**
  - Optional `AUTH_ENABLED` supporting HS256 Bearer JWT (`create_access_token` / `decode_access_token`) and static `API_KEY` (`Bearer` / `X-API-Key`), with ownership guards on Vault and Resume routes.

### Frontend (`frontend/src/`)
- Modular Next.js 16.4 / React 19.3 / Tailwind CSS v4 studio under `WorkspaceShell.tsx`:
  - URL-synced `?tab=...&session_id=...&resume_id=...` state with `popstate` support, API/DB health badge, and non-blocking toast notifications.
  - `VaultTab` + `ImportResumeModal` + `NodeModal` + `ProjectModal`.
  - `JDMatchTab` + `ScoreBreakdownCard` + `RefractionDiffCard` (live SSE stream progress, `Verified` / `Fallback to Raw Text` badges, Metrics/Tech preservation %).
  - `ResumeStudioTab` + `TemplateSwitcher` + `OverflowBanner` (1-click `Auto-Fit to 1 Page`) + PDF download.
  - `AgentsTab` + `GapBlueprintCard` + `MockInterviewCard` (SSE streaming) and `ChatTab` (SSE streaming).

### Verified Test Baselines
- **Mocked Backend Unit & API Suite:** `pytest --ignore=tests/test_e2e_comprehensive.py` — **76 passed** (using `tests/conftest.py` `FakeSession` without live PostgreSQL or LLM).
- **Frontend Component & Page Suite:** `cd frontend && npm test` — **14 passed across 4 files** (`Components.test.tsx`, `ImportResumeModal.test.tsx`, `page.test.tsx`, `ResumeStudioTab.test.tsx`).
- **Live-Stack E2E Suites:** `tests/test_e2e_comprehensive.py` and `tests/run_e2e_verification.py` (require running PostgreSQL + `pgvector` and configured LLM/embedding provider).

---

## 2. Known Bugs, Gaps & Constraints (Observed in Code)

These concrete gaps directly affect correctness, security, multi-user readiness, and UX:

### Correctness & Security Gaps
1. **Template Hot-Swap Drops Refracted Text (`app/db/models.py`, `app/services/resume_service.py`):**
   - `ResumeOutput` only stores `id`, `user_id`, `experience_node_ids`, `project_ids`, `final_content`, and `created_at` (no `jd_session_id`, `lens`, or `template` columns).
   - `ResumeService.re_render_resume_template_with_meta()` queries `ExperienceNode` rows and calls `self._group_experience_blocks(node_dicts)` **without** loading `Refraction` text for the active lens. Switching templates (or clicking `Auto-Fit to 1 Page` in Resume Studio) silently reverts refracted bullets back to `raw_text`.
2. **Missing HTML Escaping & Link Sanitization in Resume Compiler (`app/services/resume_service.py`, `ResumeStudioTab.tsx`):**
   - `ResumeService.render_html()` interpolates `name`, `label`, `summary`, `company`, `role`, `duration`, bullets, project fields, skills, and `linkedin`/`github` URLs directly into raw HTML strings without `html.escape()` or scheme checks (`http:`/`https:`), and `ResumeStudioTab.tsx` renders `final_content` via `dangerouslySetInnerHTML`.
3. **PDF Download Link Bypasses Auth Headers (`frontend/src/components/resume/ResumeStudioTab.tsx`):**
   - The `Download PDF` button is a plain `<a href={api.getResumePdfUrl(...)}>`, which does not send `Authorization: Bearer ...` headers from `getAuthHeaders()` when `AUTH_ENABLED=true`.
4. **Embedding Provider vs. DB Dimension Guard Gap (`app/core/database.py`, `app/services/embedding_service.py`):**
   - `validate_embedding_dimensions()` validates PostgreSQL column dimensions against `settings.EMBEDDING_DIMENSIONS` (default `768`), not `embedding_service.dimensions`. If `OPENAI_API_KEY` is added with `EMBEDDING_PROVIDER=auto`, `EmbeddingService` emits `1536`-dim OpenAI vectors while startup validation passes on `768`, causing runtime DB insert errors.

### Data Model & AI Pipeline Gaps
5. **`education` Section Dropped During Ingestion & Resume Rendering (`data/master_profile.json`, `app/schemas/schemas.py`, `app/db/models.py`, `app/scripts/ingest.py`, `app/services/resume_service.py`):**
   - `master_profile.json` and `ParsedProfileSchema` include `education`, and `ResumeParserService` extracts it, but there is no DB table/column, ingestion persistence, Vault editor, or resume HTML section for education.
6. **Projects Are Not Ranked by JD Relevance (`app/services/resume_service.py`):**
   - `generate_resume_for_jd()` loads projects via `db.query(Project).filter(Project.user_id == user_id).limit(top_projects)` rather than ranking by `pgvector` similarity to `jd_embedding` (even though `retrieval_service.search_projects_by_embedding()` already exists).
7. **Server-Only LLM Keys & No End-User BYOK (`app/core/config.py`, `app/services/llm_service.py`, `app/schemas/schemas.py`, `frontend/`):**
   - Only `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` are declared in `Settings` (with `extra="ignore"` and no `load_dotenv()`), so other LiteLLM provider keys (e.g., `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`) require process/Docker environment variables.
   - No per-user or per-request `api_key` / `model` settings UI exists in the frontend. On the backend, `JDAnalyzeRequest` and `/ingest/parse-resume` do not accept a `model` override, and `LLMService._prepare_call()` does not accept a per-request `api_key`.

### Product, Multi-Tenancy & UX Gaps
8. **No Auth Endpoints or Login/Multi-User Flow (`app/core/security.py`, `frontend/src/lib/api.ts`):**
   - `security.py` includes JWT helpers (`create_access_token`) and `api.ts` reads `localStorage.loom_auth_token`, but there are no `/auth/register`, `/auth/login`, password/OAuth verification, or user-switching flows.
9. **No History Browser or Persistence for Agents/Chat (`app/db/models.py`, `frontend/src/components/WorkspaceShell.tsx`):**
   - Users cannot browse, rename, or delete saved `JDSession`s or `ResumeOutput`s in the UI (beyond copying `?session_id=` / `?resume_id=` URLs). Gap-filler blueprints, mock interviews, and chat messages live only in React state and are lost on refresh.
10. **Personal Info Edit UI & Stream Cancel Controls Missing (`frontend/src/components/vault/VaultTab.tsx`, `AgentsTab.tsx`, `ChatTab.tsx`, `JDMatchTab.tsx`):**
    - `PUT /api/v1/ingest/profile` supports updating `name`, `label`, `phone`, `location`, `linkedin`, and `github`, but `VaultTab.tsx` only exposes an edit form for `summary`.
    - `api.ts` supports `AbortSignal` on SSE streams and the backend cancels tasks on disconnect, but the UI does not yet wire Cancel/Stop buttons to an `AbortController`.
11. **Code Hygiene, Tooling & CI Gaps:**
    - `app/ai/agents/base.py` (`BaseAgent`) is an unused stub not subclassed by `AgentService` or `ChatService`.
    - `app/scripts/ingest.py` line 207 logs `"Disabled (no OPENAI_API_KEY)"` instead of reflecting Ollama/active `EmbeddingService` status.
    - Sample generated resume files (`Anoop_Sidhan_Resume_*.html/.pdf`, `Syfe_Backend_Engineer_Resume.pdf`) sit in the repo root.
    - No GitHub Actions CI workflow (`.github/workflows/`) or headless browser E2E test suite (Playwright) exists yet.

---

## 3. Recommended Roadmap Phases

### Phase 1 — Correctness, Security & Rendering Fidelity (Immediate)
- **Preserve Refractions on Template Swap & Auto-Fit:** Add `jd_session_id`, `lens`, and `template` columns to `ResumeOutput` (new Alembic migration `002_*`), persist them in `generate_resume_for_jd()`, and load cached `Refraction` rows inside `re_render_resume_template_with_meta()` so switching templates or auto-fitting keeps refracted bullets.
- **XSS Hardening in Resume HTML & Preview:** Escape all user-supplied text with `html.escape()` in `ResumeService.render_html()`, validate `linkedin`/`github` href schemes (`https://` / `http://`), and render Resume Studio preview inside a sandboxed `<iframe srcDoc=...>` (eliminating `dangerouslySetInnerHTML`).
- **Authenticated PDF Download:** Replace `<a href>` in `ResumeStudioTab.tsx` with a `fetch(..., { headers: getAuthHeaders() })` blob download so `AUTH_ENABLED=true` works seamlessly.
- **Embedding Dimension Safety Check:** Validate `embedding_service.dimensions == settings.EMBEDDING_DIMENSIONS` at startup in `validate_embedding_dimensions()` to prevent silent 768d vs. 1536d mismatches.
- **Rank Projects by JD Similarity:** Wire `retrieval_service.search_projects_by_embedding()` into `ResumeService.generate_resume_for_jd()` when `jd_session.jd_embedding` is present.

### Phase 2 — Core Career Features & UX Polish
- **Persist & Render Education:** Add `education` storage (`users.personal_info` JSONB or dedicated `education` table), persist it in `ingest.py` and `/commit-profile`, add Vault UI editing, and render an `Education` section in `ResumeService.render_html()`.
- **Personal Info Editor & Stream Cancellation:** Add UI controls in `VaultTab.tsx` for `personal_info` fields (`PUT /ingest/profile`) and wire `AbortController` Stop buttons to `JDMatchTab`, `AgentsTab`, and `ChatTab` SSE streams.
- **Session, Resume & Agent History:** Add `GET /api/v1/jd/sessions`, `GET /api/v1/resume/`, and persistence tables (or JSONB logs) for Gap Blueprints, Mock Interviews, and Chat threads so users can switch between past applications in the UI.
- **Diff Inspection UI:** Expose word/line-level highlights (`GET /api/v1/refraction/{refraction_id}/diff` additions/deletions) directly in `RefractionDiffCard.tsx`.

### Phase 3 — BYOK (Bring Your Own Key) & Multi-User Readiness
- **Per-Request / UI BYOK Support:**
  - Accept per-request `api_key` and `model` (e.g., via `X-LLM-Api-Key` / `X-LLM-Model` headers or request context) across all LLM routes (`/jd/analyze`, `/ingest/parse-resume`, `/refraction/*`, `/agents/*`, `/chat/*`), passing `api_key` directly to `litellm.acompletion(...)` without mutating module-level keys.
  - Keep vector embeddings on a consistent server-side provider/dimension (`EMBEDDING_PROVIDER=ollama` at 768d or unified 1536d) so `pgvector` indexes remain uniform across users.
  - Add a Frontend Settings drawer/modal to select provider/model and store user API keys in `localStorage` (or session memory) with clear privacy warnings, plus optional `load_dotenv()` / expanded provider settings for self-hosters.
- **Authentication & User Onboarding Flow:** Implement `/api/v1/auth/*` endpoints (login/register or OAuth/magic-link) issuing HS256 JWTs via `security.create_access_token()`, plus a Frontend auth screen populating `loom_auth_token`.

### Phase 4 — Quality Automation, CI & Career Intelligence Extensions
- **CI Pipeline & Browser E2E:** Add `.github/workflows/ci.yml` running `black --check`, `ruff check`, `mypy app`, `pytest --ignore=tests/test_e2e_comprehensive.py`, `npm run lint`, `npm test`, `npm run build`, and optional Playwright browser E2E flows.
- **Architecture Cleanup:** Either adopt `BaseAgent` (`app/ai/agents/base.py`) across `AgentService`/`ChatService` or remove the unused abstraction; move root sample PDF/HTML exports into an `examples/` directory; fix `ingest.py` log message for Ollama embeddings.
- **Advanced Features (Post-Core):** Cover-letter generation lens grounded in Vault + JD gaps, ATS keyword injection suggestions with hallucination-safe diffing, and multi-page CV mode vs. strict 1-page resume mode.
