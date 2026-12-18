"""
Unit tests for DiffService — anti-hallucination guardrails.

These tests require no external services (no DB, no LLM, no API keys).
"""

import pytest

from app.services.diff_service import DiffService


@pytest.fixture
def svc():
    return DiffService()


class TestComputeDiff:
    def test_identical_texts(self, svc):
        result = svc.compute_diff("hello world", "hello world")
        assert result["similarity_ratio"] == 1.0
        assert result["additions_count"] == 0
        assert result["deletions_count"] == 0

    def test_completely_different(self, svc):
        result = svc.compute_diff("alpha beta gamma", "one two three")
        assert result["similarity_ratio"] < 0.3
        assert result["deletions_count"] > 0
        assert result["additions_count"] > 0

    def test_partial_change(self, svc):
        original = "Built a data pipeline using Apache Spark"
        rewritten = "Designed a data pipeline leveraging Apache Spark"
        result = svc.compute_diff(original, rewritten)
        assert 0.4 < result["similarity_ratio"] < 1.0


class TestCheckTruncation:
    def test_not_truncated(self, svc):
        original = "Led team of 5 engineers to deliver the platform on time."
        rewritten = (
            "Managed a team of 5 engineers, delivering the platform ahead of schedule."
        )
        result = svc.check_truncation(original, rewritten)
        assert result["is_truncated"] is False
        assert result["ends_cleanly"] is True

    def test_severely_truncated(self, svc):
        original = "Built and deployed a microservices architecture serving 10M requests per day."
        rewritten = "Built a micro"
        result = svc.check_truncation(original, rewritten)
        assert result["is_truncated"] is True
        assert result["length_ratio"] < 0.6

    def test_ends_mid_sentence(self, svc):
        original = "Reduced latency by 40% through caching layer."
        rewritten = "Reduced latency by 40% through"
        result = svc.check_truncation(original, rewritten)
        assert result["ends_cleanly"] is False
        assert result["is_truncated"] is True

    def test_empty_rewritten_is_truncated(self, svc):
        result = svc.check_truncation("Reduced latency by 40%.", "   ")
        assert result["is_truncated"] is True
        assert result["ends_cleanly"] is False


class TestVerifyFacts:
    def test_all_facts_preserved(self, svc):
        original = "Reduced latency by 40% using Redis and Python on AWS."
        rewritten = "Achieved a 40% latency reduction by implementing Redis caching in Python on AWS."
        result = svc.verify_facts(original, rewritten)
        assert result["passed"] is True
        assert result["numeric_preservation"] == 1.0
        assert result["tech_preservation"] == 1.0
        assert result["missing_metrics"] == []
        assert result["missing_techs"] == []
        assert result["fabricated_metrics"] == []
        assert result["fabricated_tech"] == []

    def test_diff_01_metric_dropped(self, svc):
        """DIFF-01: Original has 40% and 500K+; reframed drops 40%."""
        original = "Scaled platform to 500K+ users while reducing latency by 40%."
        reframed = "Scaled distributed platform to 500K+ users with improved latency."
        result = svc.verify_facts(original, reframed)
        assert result["passed"] is False
        assert result["numeric_preservation"] == 0.5
        assert result["dropped_metrics"] == ["40%"]

    def test_diff_02_metric_fabricated(self, svc):
        """DIFF-02: Original has 40%; reframed adds $200K."""
        original = "Reduced cloud operational overhead by 40%."
        reframed = "Reduced cloud operational overhead by 40%, saving $200K annually."
        result = svc.verify_facts(original, reframed)
        assert result["passed"] is False
        assert result["fabricated_metrics"] == ["$200k"]

    def test_diff_03_tech_fabricated_not_in_vault(self, svc):
        """DIFF-03: Original mentions ECS; reframed adds Kubernetes (not in user_skills)."""
        original = "Migrated production services to ECS with zero downtime."
        reframed = (
            "Migrated production services to ECS and Kubernetes with zero downtime."
        )
        result = svc.verify_facts(
            original, reframed, user_skills=["ECS", "AWS", "Docker"]
        )
        assert result["passed"] is False
        assert result["fabricated_tech"] == ["kubernetes"]

    def test_diff_04_tech_allowed_in_vault(self, svc):
        """DIFF-04: Original mentions ECS; reframed mentions Docker (present in user_skills)."""
        original = "Migrated production services to ECS with zero downtime."
        reframed = "Containerized with Docker and migrated production services to ECS with zero downtime."
        result = svc.verify_facts(
            original, reframed, user_skills=["ECS", "Docker", "AWS"]
        )
        assert result["passed"] is True
        assert result["fabricated_tech"] == []

    def test_diff_05_zero_metric_bullet(self, svc):
        """DIFF-05: Original has no numbers; reframed has no numbers -> numeric_preservation=1.0, passed=True."""
        original = "Collaborated with cross-functional teams to deliver the project."
        reframed = (
            "Partnered with cross-functional teams to ship the platform initiative."
        )
        result = svc.verify_facts(original, reframed)
        assert result["numeric_preservation"] == 1.0
        assert result["passed"] is True

    def test_missing_tech_below_threshold_fails(self, svc):
        original = "Migrated infrastructure from AWS to GCP using Terraform and Docker."
        reframed = (
            "Migrated infrastructure to the cloud using infrastructure-as-code tools."
        )
        result = svc.verify_facts(original, reframed)
        assert result["passed"] is False
        assert result["tech_preservation"] < 0.8
        assert len(result["missing_techs"]) > 0

    def test_tech_threshold_allows_80_percent(self, svc):
        original = (
            "Built services using Python, FastAPI, PostgreSQL, Redis, and Docker."
        )
        reframed = (
            "Architected backend services with Python, FastAPI, PostgreSQL, and Redis."
        )
        result = svc.verify_facts(original, reframed)
        assert result["tech_preservation"] == 0.8
        assert result["passed"] is True

    def test_number_formatting_variants_and_commas(self, svc):
        original = "Scaled backend to 500,000 users and increased throughput 8× with 50ms latency."
        reframed = (
            "Scaled platform to 500K users and improved throughput 8x at 50ms latency."
        )
        result = svc.verify_facts(original, reframed)
        assert result["numeric_preservation"] == 1.0
        assert result["fabricated_metrics"] == []
        assert result["passed"] is True

    def test_k8s_and_ec2_not_misread_as_metrics(self, svc):
        original = "Operated k8s and EC2 clusters for backend workloads."
        reframed = "Managed k8s and EC2 infrastructure for distributed services."
        result = svc.verify_facts(original, reframed)
        assert result["original_metrics"] == []
        assert result["numeric_preservation"] == 1.0
        assert result["passed"] is True

    def test_case_sensitive_go_and_rest_avoid_english_false_positives(self, svc):
        original = "Helped teams go faster while building Python services."
        reframed = "Enabled engineering teams to move faster with Python services and handle the rest cleanly."
        result = svc.verify_facts(original, reframed)
        assert result["passed"] is True
        assert result["fabricated_tech"] == []

    def test_case_sensitive_go_rest_and_composite_skills(self, svc):
        original = "Built REST APIs in Go on ECS Fargate."
        reframed = "Architected RESTful services in Go on ECS Fargate with Docker."
        result = svc.verify_facts(
            original,
            reframed,
            user_skills=["", "ECS Fargate", "Docker"],
        )
        assert result["passed"] is True
        assert "go" in result["original_techs"]
        assert "rest" in result["original_techs"]
        assert result["fabricated_tech"] == []


class TestFullVerify:
    def test_good_refraction_passes(self, svc):
        original = "Built a CI/CD pipeline using Docker and Kubernetes, reducing deployment time by 60%."
        rewritten = "Architected a CI/CD pipeline leveraging Docker and Kubernetes, achieving a 60% reduction in deployment time."
        result = svc.full_verify(original, rewritten)
        assert result["passed"] is True
        assert result["facts"]["passed"] is True
        assert result["truncation"]["is_truncated"] is False

    def test_hallucinated_refraction_fails(self, svc):
        original = "Maintained a legacy Java application."
        rewritten = "Architected a microservices platform using Python and React, serving 50M users."
        result = svc.full_verify(original, rewritten)
        assert result["passed"] is False
        assert result["facts"]["passed"] is False
        assert "50m" in result["facts"]["fabricated_metrics"]
        assert "python" in result["facts"]["fabricated_tech"]
        assert "react" in result["facts"]["fabricated_tech"]
