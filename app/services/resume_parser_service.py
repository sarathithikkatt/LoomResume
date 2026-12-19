"""
Resume-to-Vault importer service.

Validates PDF/DOCX uploads, extracts selectable text, and uses LLMService
to structure candidate history into a ParsedProfileSchema draft without mutating the DB.
"""

from __future__ import annotations

import io
import os
from typing import Any

from fastapi import HTTPException, UploadFile, status

from app.core.logging import get_logger
from app.schemas.schemas import ParsedProfileSchema
from app.services.llm_service import llm_service

logger = get_logger(__name__)

MAX_RESUME_BYTES = 5 * 1024 * 1024  # 5 MB
MIN_EXTRACTED_CHARS = 50

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
ALLOWED_MIME_BY_EXT: dict[str, frozenset[str]] = {
    ".pdf": frozenset(
        {"application/pdf", "application/x-pdf", "application/octet-stream", ""}
    ),
    ".docx": frozenset(
        {
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/zip",
            "application/octet-stream",
            "",
        }
    ),
}

PARSE_RESUME_PROMPT = """Extract structured career profile data from the resume text below.

Resume Text:
---
{resume_text}
---

Return a JSON object matching this exact schema:
{{
    "personal_info": {{
        "name": "Full Name",
        "label": "Headline / Target Role",
        "email": "email@example.com",
        "phone": "+1...",
        "location": "City, Country",
        "linkedin": "https://linkedin.com/in/...",
        "github": "https://github.com/..."
    }},
    "summary": "Professional summary paragraph",
    "experience": [
        {{
            "company": "Company Name",
            "role": "Job Title",
            "duration": "Jan 2023 - Present",
            "bullets": [
                {{
                    "text": "Exact achievement bullet preserving all metrics and numbers verbatim",
                    "tags": ["Python", "AWS"]
                }}
            ]
        }}
    ],
    "projects": [
        {{
            "name": "Project Name",
            "description": "Concise project description",
            "tags": ["Tech1", "Tech2"]
        }}
    ],
    "skills": {{
        "languages": ["Python", "Go"],
        "frameworks": ["FastAPI", "React"],
        "cloud_infra": ["AWS", "Docker"]
    }},
    "education": {{
        "degree": "B.S. in Computer Science",
        "institution": "University Name",
        "duration": "2018 - 2022",
        "stats": "GPA: 3.8 / 4.0",
        "awards": ["Dean's List"]
    }}
}}

CRITICAL: Preserve all metrics, percentages, numbers, and technologies verbatim from the resume text.
"""


class ResumeParserService:
    """Extracts text from uploaded PDF/DOCX resumes and builds a structured profile draft."""

    @staticmethod
    def validate_extension_and_mime(
        filename: str | None, content_type: str | None
    ) -> str:
        name = (filename or "").strip()
        _, ext = os.path.splitext(name.lower())
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported file type. Only PDF (.pdf) and DOCX (.docx) files are accepted.",
            )

        mime = (content_type or "").split(";", 1)[0].strip().lower()
        if mime not in ALLOWED_MIME_BY_EXT[ext]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid MIME type '{mime}' for {ext} upload.",
            )
        return ext

    @staticmethod
    async def read_bounded_bytes(upload: UploadFile) -> bytes:
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = await upload.read(64 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_RESUME_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="Uploaded file exceeds the 5MB maximum size limit.",
                )
            chunks.append(chunk)
        return b"".join(chunks)

    @staticmethod
    def extract_text_from_pdf(raw_bytes: bytes) -> str:
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
        except Exception as err:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid or unreadable PDF file: {err}",
            ) from err

        parts: list[str] = []
        for page in reader.pages:
            text = page.extract_text() or ""
            if text.strip():
                parts.append(text.strip())
        return "\n".join(parts)

    @staticmethod
    def extract_text_from_docx(raw_bytes: bytes) -> str:
        from docx import Document

        try:
            doc = Document(io.BytesIO(raw_bytes))
        except Exception as err:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid or unreadable DOCX file: {err}",
            ) from err

        parts: list[str] = []
        for para in doc.paragraphs:
            if para.text.strip():
                parts.append(para.text.strip())
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(
                    cell.text.strip() for cell in row.cells if cell.text.strip()
                )
                if row_text:
                    parts.append(row_text)
        return "\n".join(parts)

    @staticmethod
    def _sanitize_llm_payload(raw: dict[str, Any]) -> dict[str, Any]:
        """Coerce nullable LLM fields to match ParsedProfileSchema cleanly."""
        pi = raw.get("personal_info") or {}
        clean_pi = {
            k: str(pi.get(k) or "")
            for k in (
                "name",
                "label",
                "email",
                "phone",
                "location",
                "linkedin",
                "github",
            )
        }

        clean_exp: list[dict[str, Any]] = []
        for entry in raw.get("experience") or []:
            if not isinstance(entry, dict):
                continue
            bullets: list[dict[str, Any]] = []
            for b in entry.get("bullets") or []:
                if isinstance(b, str) and b.strip():
                    bullets.append({"text": b.strip(), "tags": []})
                elif isinstance(b, dict) and str(b.get("text") or "").strip():
                    bullets.append(
                        {
                            "text": str(b["text"]).strip(),
                            "tags": [
                                str(t).strip()
                                for t in (b.get("tags") or [])
                                if str(t).strip()
                            ],
                        }
                    )
            clean_exp.append(
                {
                    "company": str(entry.get("company") or "Unknown Company"),
                    "role": str(entry.get("role") or "Engineer"),
                    "duration": str(entry.get("duration") or ""),
                    "bullets": bullets,
                }
            )

        clean_projects: list[dict[str, Any]] = []
        for proj in raw.get("projects") or []:
            if not isinstance(proj, dict) or not str(proj.get("name") or "").strip():
                continue
            clean_projects.append(
                {
                    "name": str(proj["name"]).strip(),
                    "description": str(proj.get("description") or ""),
                    "tags": [
                        str(t).strip()
                        for t in (proj.get("tags") or [])
                        if str(t).strip()
                    ],
                }
            )

        clean_skills: dict[str, list[str]] = {}
        raw_skills = raw.get("skills") or {}
        if isinstance(raw_skills, dict):
            for cat, items in raw_skills.items():
                if isinstance(items, list):
                    cleaned_items = [str(i).strip() for i in items if str(i).strip()]
                    if cleaned_items:
                        clean_skills[str(cat)] = cleaned_items
        elif isinstance(raw_skills, list):
            cleaned_items = [str(i).strip() for i in raw_skills if str(i).strip()]
            if cleaned_items:
                clean_skills["technical_skills"] = cleaned_items

        raw_edu = raw.get("education")
        clean_edu: dict[str, Any] | list[dict[str, Any]] | None = None
        if isinstance(raw_edu, dict) and any(
            str(v or "").strip() for v in raw_edu.values()
        ):
            clean_edu = raw_edu
        elif isinstance(raw_edu, list):
            items = [e for e in raw_edu if isinstance(e, dict)]
            if items:
                clean_edu = items

        return {
            "personal_info": clean_pi,
            "summary": str(raw.get("summary") or ""),
            "experience": clean_exp,
            "projects": clean_projects,
            "skills": clean_skills,
            "education": clean_edu,
        }

    async def parse_upload(
        self, upload: UploadFile, model: str | None = None
    ) -> ParsedProfileSchema:
        """Validate, extract text, and parse an uploaded resume into ParsedProfileSchema."""
        ext = self.validate_extension_and_mime(upload.filename, upload.content_type)
        raw_bytes = await self.read_bounded_bytes(upload)

        if ext == ".pdf":
            extracted = self.extract_text_from_pdf(raw_bytes)
            if len(extracted.strip()) < MIN_EXTRACTED_CHARS:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=(
                        "PDF contains fewer than 50 characters of selectable text and appears to be "
                        "a scanned image. Please upload a PDF with selectable text or a DOCX file."
                    ),
                )
        else:
            extracted = self.extract_text_from_docx(raw_bytes)
            if len(extracted.strip()) < MIN_EXTRACTED_CHARS:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="DOCX document contains fewer than 50 characters of readable text.",
                )

        logger.info(
            f"Extracted {len(extracted)} chars from {upload.filename}; structuring via LLM"
        )
        raw_json = await llm_service.generate_json(
            prompt=PARSE_RESUME_PROMPT.format(resume_text=extracted[:15000]),
            model=model,
            system_prompt="You are a precise resume parser that outputs clean JSON matching master_profile.json.",
        )
        sanitized = self._sanitize_llm_payload(raw_json)
        return ParsedProfileSchema.model_validate(sanitized)


resume_parser_service = ResumeParserService()
