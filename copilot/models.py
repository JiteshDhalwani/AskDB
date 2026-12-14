"""Models for schema RAG embeddings (pgvector) and query audit logging."""

from django.conf import settings
from django.db import models
from pgvector.django import VectorField


class SchemaEmbedding(models.Model):
    """Stores vector embeddings for table schemas and few-shot SQL examples."""

    class Kind(models.TextChoices):
        TABLE = "table", "Table Schema"
        EXAMPLE = "example", "Few-Shot SQL Example"

    kind = models.CharField(max_length=20, choices=Kind.choices, db_index=True)
    name = models.CharField(max_length=120, unique=True)
    content = models.TextField()
    embedding = VectorField(dimensions=settings.EMBEDDING_DIMENSIONS)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"[{self.kind}] {self.name}"


class QueryLog(models.Model):
    """Audit log of every natural-language question processed by AskDB."""

    class Status(models.TextChoices):
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"
        BLOCKED = "blocked", "Blocked"

    question = models.TextField()
    generated_sql = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, db_index=True)
    retries = models.PositiveSmallIntegerField(default=0)
    execution_ms = models.PositiveIntegerField(default=0)
    answer = models.TextField(blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"[{self.status}] {self.question[:60]}"
