"""
Canonical technology and keyword alias normalization.

Maps common abbreviations, punctuation variants, and colloquial shorthand
to canonical lowercase tokens while allowing callers to preserve original
display strings for UI badges.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

TECH_ALIASES: dict[str, str] = {
    # Container orchestration & DevOps
    "k8s": "kubernetes",
    "kube": "kubernetes",
    "kubernetes": "kubernetes",
    "docker": "docker",
    "docker compose": "docker-compose",
    "docker-compose": "docker-compose",
    "cicd": "ci/cd",
    "ci cd": "ci/cd",
    "ci/cd": "ci/cd",
    "github actions": "github actions",
    "gh actions": "github actions",
    "tf": "terraform",
    "terraform": "terraform",
    "iac": "infrastructure as code",
    # Cloud providers & AWS services
    "amazon web services": "aws",
    "aws": "aws",
    "google cloud": "gcp",
    "google cloud platform": "gcp",
    "gcp": "gcp",
    "microsoft azure": "azure",
    "azure": "azure",
    "aws ecs": "ecs",
    "ecs fargate": "ecs",
    "fargate": "fargate",
    "aws sqs": "sqs",
    "aws sns": "sns",
    "aws lambda": "lambda",
    "aws eks": "eks",
    "eks": "eks",
    "aws ec2": "ec2",
    "aws s3": "s3",
    "aws rds": "rds",
    # Databases & storage
    "postgres": "postgresql",
    "pg": "postgresql",
    "psql": "postgresql",
    "postgresql": "postgresql",
    "mongo": "mongodb",
    "mongodb": "mongodb",
    "elastic": "elasticsearch",
    "es": "elasticsearch",
    "elasticsearch": "elasticsearch",
    "dynamo": "dynamodb",
    "dynamodb": "dynamodb",
    "redis": "redis",
    "snowflake": "snowflake",
    "bigquery": "bigquery",
    "mysql": "mysql",
    # Languages
    "py": "python",
    "python": "python",
    "golang": "go",
    "go": "go",
    "js": "javascript",
    "javascript": "javascript",
    "ts": "typescript",
    "typescript": "typescript",
    "cpp": "c++",
    "c++": "c++",
    "csharp": "c#",
    "c#": "c#",
    "dotnet": ".net",
    ".net": ".net",
    # Frontend frameworks & libraries
    "reactjs": "react",
    "react.js": "react",
    "react": "react",
    "vuejs": "vue",
    "vue.js": "vue",
    "vue": "vue",
    "angularjs": "angular",
    "angular.js": "angular",
    "angular": "angular",
    "nextjs": "next.js",
    "next.js": "next.js",
    "tailwind": "tailwindcss",
    "tailwind css": "tailwindcss",
    "tailwindcss": "tailwindcss",
    # Backend frameworks & APIs
    "node": "node.js",
    "nodejs": "node.js",
    "node.js": "node.js",
    "express": "express.js",
    "expressjs": "express.js",
    "express.js": "express.js",
    "drf": "django rest framework",
    "django rest framework": "django rest framework",
    "fastapi": "fastapi",
    "rest api": "rest",
    "rest apis": "rest",
    "restful": "rest",
    "restful api": "rest",
    "restful apis": "rest",
    "rest": "rest",
    "gql": "graphql",
    "graphql": "graphql",
    "grpc": "grpc",
    # Messaging, streaming & data
    "apache kafka": "kafka",
    "kafka": "kafka",
    "rabbit mq": "rabbitmq",
    "rabbitmq": "rabbitmq",
    "apache spark": "spark",
    "spark": "spark",
    "apache airflow": "airflow",
    "airflow": "airflow",
    # Observability
    "otel": "opentelemetry",
    "open telemetry": "opentelemetry",
    "opentelemetry": "opentelemetry",
    "elk": "elk stack",
    "elk stack": "elk stack",
    "prometheus": "prometheus",
    "grafana": "grafana",
    # AI & misc
    "llms": "llm",
    "large language model": "llm",
    "large language models": "llm",
    "llm": "llm",
    "retrieval augmented generation": "rag",
    "rag": "rag",
    "sklearn": "scikit-learn",
    "scikit-learn": "scikit-learn",
    "microservice": "microservices",
    "microservices": "microservices",
}


def normalize_tech_token(token: str) -> str:
    """
    Normalize a single keyword or technology token to its canonical lowercase form.

    Preserves unrecognized tokens as lowercased, whitespace-collapsed strings.
    """
    cleaned = re.sub(r"\s+", " ", token.strip().lower())
    if not cleaned:
        return ""
    if cleaned in TECH_ALIASES:
        return TECH_ALIASES[cleaned]

    # Normalize common ".js" / "js" variations not explicitly enumerated
    if cleaned.endswith(".js") and len(cleaned) > 3:
        base = cleaned[:-3]
        if base in TECH_ALIASES:
            return TECH_ALIASES[base]
    return cleaned


def canonical_key_map(tokens: Iterable[str]) -> dict[str, str]:
    """
    Map canonical normalized keys -> first-seen original display string.

    Useful for preserving original JD casing on UI keyword badges while
    deduplicating and matching on canonical keys.
    """
    mapping: dict[str, str] = {}
    for raw in tokens:
        display = raw.strip()
        if not display:
            continue
        canon = normalize_tech_token(display)
        if canon and canon not in mapping:
            mapping[canon] = display
    return mapping


def canonical_key_set(tokens: Iterable[str]) -> set[str]:
    """Return the set of canonical keys for a collection of tokens."""
    keys: set[str] = set()
    for raw in tokens:
        canon = normalize_tech_token(raw)
        if canon:
            keys.add(canon)
    return keys
