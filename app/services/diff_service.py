"""
Diff and verification service for anti-hallucination guardrails.

Uses Python's difflib.SequenceMatcher (zero external dependencies) and deterministic
regex/token checks to verify that LLM-rewritten narratives preserve factual accuracy
and do not fabricate metrics or technologies.
"""

import difflib
import re
from collections.abc import Iterable
from typing import Any

from app.core.logging import get_logger

logger = get_logger(__name__)


# Curated technology vocabulary (stored lowercase; special-cased terms handled below).
CURATED_TECH_VOCAB: frozenset[str] = frozenset(
    {
        "python",
        "java",
        "javascript",
        "typescript",
        "golang",
        "rust",
        "c++",
        "c#",
        "ruby",
        "php",
        "scala",
        "kotlin",
        "swift",
        "bash",
        "react",
        "react.js",
        "reactjs",
        "angular",
        "vue",
        "vue.js",
        "next.js",
        "nextjs",
        "node.js",
        "nodejs",
        "express.js",
        "django",
        "drf",
        "flask",
        "fastapi",
        "spring boot",
        "aws",
        "gcp",
        "azure",
        "ec2",
        "ecs",
        "ecs fargate",
        "fargate",
        "eks",
        "sqs",
        "sns",
        "lambda",
        "s3",
        "cloudwatch",
        "docker",
        "kubernetes",
        "k8s",
        "helm",
        "argocd",
        "terraform",
        "ansible",
        "ci/cd",
        "github actions",
        "gitlab ci",
        "jenkins",
        "postgresql",
        "postgres",
        "mysql",
        "mongodb",
        "redis",
        "dynamodb",
        "snowflake",
        "bigquery",
        "elasticsearch",
        "kafka",
        "rabbitmq",
        "spark",
        "apache spark",
        "airflow",
        "graphql",
        "grpc",
        "sql",
        "nosql",
        "linux",
        "git",
        "nginx",
        "prometheus",
        "grafana",
        "opentelemetry",
        "otel",
        "datadog",
        "new relic",
        "elk stack",
        "oauth",
        "jwt",
        "rbac",
        "iam",
        "ollama",
        "pytorch",
        "tensorflow",
        "whisper",
        "pyqt6",
        "websockets",
        "prisma",
        "drizzle",
        "supabase",
        "tailwind",
        "tailwindcss",
    }
)

# Ambiguous English words that must match in uppercase/title-case form to count as tech
CASE_SENSITIVE_TECH_TOKENS: dict[str, tuple[str, ...]] = {
    "go": ("Go", "GO"),
    "rest": ("REST", "RESTful", "RESTFUL"),
}


class DiffService:
    """Compares original and rewritten text to detect hallucinations and truncation."""

    # Matches percentages, currencies, multipliers, scale numbers, and time/size metrics
    # without matching digits embedded in identifiers like k8s, EC2, S3, SOC2, PyQt6.
    METRIC_PATTERN = re.compile(
        r"(?<![A-Za-z0-9.])"
        r"[$€£]?"
        r"\d[\d,]*(?:\.\d+)?"
        r"(?:\s?(?:%|ms|kb|mb|gb|tb)|[kmbt×xs])?"
        r"\+?"
        r"(?![A-Za-z0-9])",
        re.IGNORECASE,
    )
    COMPANY_PATTERN = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b")

    @staticmethod
    def normalize_metric(token: str) -> str:
        """Normalize commas, whitespace, multiplication symbol, and casing."""
        cleaned = re.sub(r"\s+", "", token.strip().lower())
        return cleaned.replace(",", "").replace("×", "x")

    @staticmethod
    def _metric_equivalence_key(normalized_metric: str) -> str:
        """
        Produce a canonical equivalence key so formatting variants like
        '500000' and '500k' (or '$200,000' and '$200k') compare equal.
        """
        m = re.fullmatch(
            r"([$€£]?)(\d+(?:\.\d+)?)([kmb]?)(\+?)",
            normalized_metric,
        )
        if not m:
            return normalized_metric
        currency, num_str, suffix, plus = m.groups()
        if not suffix:
            # Keep bare integer/float normalized cleanly (e.g. 500000 -> 500000.0 -> 500000)
            val = float(num_str)
            canonical_num = str(int(val)) if val.is_integer() else str(val)
            return f"{currency}{canonical_num}{plus}"
        multipliers = {"k": 1_000, "m": 1_000_000, "b": 1_000_000_000}
        val = float(num_str) * multipliers[suffix]
        canonical_num = str(int(val)) if val.is_integer() else str(val)
        return f"{currency}{canonical_num}{plus}"

    def extract_metrics(self, text: str) -> list[str]:
        """Extract normalized numeric metric tokens from text in deterministic order."""
        seen: dict[str, None] = {}
        for match in self.METRIC_PATTERN.findall(text):
            norm = self.normalize_metric(match)
            if norm:
                seen.setdefault(norm, None)
        return list(seen.keys())

    @staticmethod
    def _compile_token_pattern(token: str) -> re.Pattern[str]:
        escaped = re.escape(token)
        return re.compile(rf"(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_])", re.IGNORECASE)

    def _build_tech_vocab(self, user_skills: Iterable[str] | None) -> set[str]:
        vocab = set(CURATED_TECH_VOCAB)
        if user_skills:
            for raw_skill in user_skills:
                skill = raw_skill.strip().lower()
                if not skill or skill in CASE_SENSITIVE_TECH_TOKENS:
                    continue
                vocab.add(skill)
                # Extract known curated tokens contained in composite skill strings (e.g. "ECS Fargate")
                for term in CURATED_TECH_VOCAB:
                    if self._compile_token_pattern(term).search(skill):
                        vocab.add(term)
        return vocab

    def extract_tech_tokens(
        self,
        text: str,
        user_skills: Iterable[str] | None = None,
    ) -> set[str]:
        """Extract lowercased technology tokens from text using curated vocab + user skills."""
        found: set[str] = set()
        vocab = self._build_tech_vocab(user_skills)

        for term in vocab:
            if term in CASE_SENSITIVE_TECH_TOKENS:
                continue
            if self._compile_token_pattern(term).search(text):
                found.add(term)

        # Case-sensitive checks for ambiguous English words ("Go", "REST")
        for canonical, variants in CASE_SENSITIVE_TECH_TOKENS.items():
            for variant in variants:
                pattern = re.compile(
                    rf"(?<![A-Za-z0-9_]){re.escape(variant)}(?![A-Za-z0-9_])"
                )
                if pattern.search(text):
                    found.add(canonical)
                    break

        return found

    def compute_diff(self, original: str, rewritten: str) -> dict[str, Any]:
        """
        Compute a structured diff between original and rewritten text.

        Returns:
            additions: new content added
            deletions: content removed
            unchanged: preserved content
            similarity_ratio: float 0.0-1.0
        """
        orig_lines = original.strip().splitlines()
        rewrite_lines = rewritten.strip().splitlines()

        differ = difflib.Differ()
        diff = list(differ.compare(orig_lines, rewrite_lines))

        additions = [line[2:] for line in diff if line.startswith("+ ")]
        deletions = [line[2:] for line in diff if line.startswith("- ")]
        unchanged = [line[2:] for line in diff if line.startswith("  ")]

        matcher = difflib.SequenceMatcher(None, original, rewritten)
        similarity = matcher.ratio()

        return {
            "additions": additions,
            "deletions": deletions,
            "unchanged": unchanged,
            "similarity_ratio": round(similarity, 4),
            "additions_count": len(additions),
            "deletions_count": len(deletions),
        }

    def check_truncation(self, original: str, rewritten: str) -> dict[str, Any]:
        """
        Detect if the LLM prematurely truncated its response.

        Checks:
        1. Rewritten is suspiciously shorter (< 60% of original length)
        2. Rewritten ends mid-sentence (no terminal punctuation)
        3. Significant content loss
        """
        orig_len = len(original.strip())
        rewrite_len = len(rewritten.strip())

        ratio = rewrite_len / max(orig_len, 1)
        ends_cleanly = rewritten.strip()[-1] in '.!?)"”' if rewritten.strip() else False

        is_truncated = ratio < 0.6 or (not ends_cleanly and ratio < 0.85)

        return {
            "is_truncated": is_truncated,
            "length_ratio": round(ratio, 3),
            "ends_cleanly": ends_cleanly,
            "original_length": orig_len,
            "rewritten_length": rewrite_len,
        }

    def verify_facts(
        self,
        original: str,
        rewritten: str,
        user_skills: Iterable[str] | None = None,
    ) -> dict[str, Any]:
        """
        Verify factual preservation and reverse hallucination constraints:
        - Numeric metrics require strict 100% preservation (empty metrics -> 1.0).
        - Technology tokens require >= 80% preservation (empty techs -> 1.0).
        - Reverse check fails if rewritten introduces any numeric metric absent from original.
        - Reverse check fails if rewritten introduces any tech token absent from original and user_skills.
        """
        orig_metrics = self.extract_metrics(original)
        rewrite_metrics = self.extract_metrics(rewritten)

        orig_metric_keys = {self._metric_equivalence_key(m) for m in orig_metrics}
        rewrite_metric_keys = {self._metric_equivalence_key(m) for m in rewrite_metrics}

        dropped_metrics = sorted(
            m
            for m in orig_metrics
            if self._metric_equivalence_key(m) not in rewrite_metric_keys
        )
        fabricated_metrics = sorted(
            m
            for m in rewrite_metrics
            if self._metric_equivalence_key(m) not in orig_metric_keys
        )

        if orig_metrics:
            numeric_preservation = (len(orig_metrics) - len(dropped_metrics)) / len(
                orig_metrics
            )
        else:
            numeric_preservation = 1.0

        orig_techs = self.extract_tech_tokens(original, user_skills=user_skills)
        rewrite_techs = self.extract_tech_tokens(rewritten, user_skills=user_skills)
        allowed_techs = set(orig_techs) | self._build_allowed_user_skills(user_skills)

        dropped_techs = sorted(orig_techs - rewrite_techs)
        fabricated_tech = sorted(rewrite_techs - allowed_techs)

        if orig_techs:
            tech_preservation = (len(orig_techs) - len(dropped_techs)) / len(orig_techs)
        else:
            tech_preservation = 1.0

        total_facts = len(orig_metrics) + len(orig_techs)
        missing_count = len(dropped_metrics) + len(dropped_techs)
        preservation_rate = (
            1.0 - (missing_count / total_facts) if total_facts > 0 else 1.0
        )

        passed = (
            numeric_preservation == 1.0
            and tech_preservation >= 0.8
            and len(fabricated_metrics) == 0
            and len(fabricated_tech) == 0
        )

        return {
            "passed": passed,
            "preservation_rate": round(preservation_rate, 3),
            "numeric_preservation": round(numeric_preservation, 3),
            "tech_preservation": round(tech_preservation, 3),
            "original_metrics": sorted(orig_metrics),
            "missing_metrics": dropped_metrics,
            "dropped_metrics": dropped_metrics,
            "fabricated_metrics": fabricated_metrics,
            "original_techs": sorted(orig_techs),
            "missing_techs": dropped_techs,
            "dropped_techs": dropped_techs,
            "fabricated_tech": fabricated_tech,
            "total_facts_checked": total_facts,
            "facts_missing": missing_count,
        }

    def _build_allowed_user_skills(self, user_skills: Iterable[str] | None) -> set[str]:
        if not user_skills:
            return set()
        allowed: set[str] = set()
        for raw_skill in user_skills:
            skill = raw_skill.strip().lower()
            if not skill:
                continue
            allowed.add(skill)
            for token in self.extract_tech_tokens(raw_skill, user_skills=user_skills):
                allowed.add(token)
        return allowed

    def full_verify(
        self,
        original: str,
        rewritten: str,
        user_skills: Iterable[str] | None = None,
    ) -> dict[str, Any]:
        """Run all verification checks and return a combined verdict."""
        diff = self.compute_diff(original, rewritten)
        truncation = self.check_truncation(original, rewritten)
        facts = self.verify_facts(original, rewritten, user_skills=user_skills)

        passed = bool(facts["passed"] and not truncation["is_truncated"])

        return {
            "passed": passed,
            "diff": diff,
            "truncation": truncation,
            "facts": facts,
        }


# Module-level singleton
diff_service = DiffService()
