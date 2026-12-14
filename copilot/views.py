"""Views for the AskDB REST API (/api/ask/, /api/history/, /api/health/) and web workbench (/)."""

import hashlib
import time

from django.apps import apps
from django.conf import settings
from django.core.cache import cache
from django.db import connections
from django.views.generic import TemplateView
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from copilot.agent import run_sql_agent
from copilot.models import QueryLog, SchemaEmbedding
from copilot.serializers import (
    AskRequestSerializer,
    AskResponseSerializer,
    HealthResponseSerializer,
    QueryLogSerializer,
)


def _cache_key(question: str) -> str:
    """Build a deterministic Redis key from a normalized question."""
    normalized = " ".join(question.strip().lower().split())
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]
    return f"askdb:q:{digest}"


class AskView(APIView):
    """Run the self-correcting NL-to-SQL LangGraph agent and return a grounded answer."""

    @extend_schema(request=AskRequestSerializer, responses=AskResponseSerializer)
    def post(self, request):
        serializer = AskRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        question = serializer.validated_data["question"].strip()
        use_cache = serializer.validated_data["use_cache"]
        key = _cache_key(question)

        # 1. Fast path: return cached response from Redis if available
        if use_cache:
            cached_payload = cache.get(key)
            if cached_payload is not None:
                return Response({**cached_payload, "cached": True})

        # 2. Run the LangGraph agent and time the full execution
        start = time.perf_counter()
        try:
            result = run_sql_agent(question)
        except RuntimeError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        execution_ms = int((time.perf_counter() - start) * 1000)

        # 3. Determine final status and persist audit log in Postgres
        if result.get("blocked"):
            query_status = QueryLog.Status.BLOCKED
        elif result.get("error"):
            query_status = QueryLog.Status.FAILED
        else:
            query_status = QueryLog.Status.SUCCESS

        QueryLog.objects.create(
            question=question,
            generated_sql=result.get("sql", ""),
            status=query_status,
            retries=result.get("retries", 0),
            execution_ms=execution_ms,
            answer=result.get("answer", ""),
            error=result.get("error") or result.get("block_reason") or "",
        )

        payload = {
            "answer": result.get("answer", ""),
            "sql": result.get("sql", ""),
            "rows": result.get("rows", []),
            "status": query_status,
            "retries": result.get("retries", 0),
            "execution_ms": execution_ms,
            "cached": False,
        }

        # 4. Cache successful responses in Redis so repeat questions return immediately
        if use_cache and query_status == QueryLog.Status.SUCCESS:
            cache.set(key, payload, timeout=settings.CACHE_TTL_SECONDS)

        return Response(payload, status=status.HTTP_200_OK)


class HistoryListView(generics.ListAPIView):
    """Return a paginated audit log of past questions, generated SQL, and retry stats."""

    queryset = QueryLog.objects.all()
    serializer_class = QueryLogSerializer


class HealthCheckView(APIView):
    """Check PostgreSQL (default + readonly), Redis, and pgvector index readiness."""

    @extend_schema(responses=HealthResponseSerializer)
    def get(self, request):
        checks: dict[str, str | int] = {}

        # Check primary read/write database
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SELECT 1")
            checks["postgres_default"] = "ok"
        except Exception as exc:
            checks["postgres_default"] = f"error: {exc}"

        # Check restricted read-only database role
        try:
            with connections["readonly"].cursor() as cursor:
                cursor.execute("SELECT 1")
            checks["postgres_readonly"] = "ok"
        except Exception as exc:
            checks["postgres_readonly"] = f"error: {exc}"

        # Check Redis connectivity
        try:
            cache.set("askdb:healthcheck", "ok", timeout=10)
            checks["redis"] = "ok" if cache.get("askdb:healthcheck") == "ok" else "unavailable"
        except Exception as exc:
            checks["redis"] = f"error: {exc}"

        # Check whether pgvector schema embeddings have been indexed
        try:
            checks["indexed_schema_docs"] = SchemaEmbedding.objects.count()
        except Exception:
            checks["indexed_schema_docs"] = 0

        all_ok = (
            checks["postgres_default"] == "ok"
            and checks["postgres_readonly"] == "ok"
            and checks["redis"] == "ok"
        )
        return Response(
            {"status": "ok" if all_ok else "degraded", "checks": checks},
            status=status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class HomeView(TemplateView):
    """Render the AskDB workbench UI with live store schema metadata."""

    template_name = "copilot/index.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tables = []
        for model in apps.get_app_config("store").get_models():
            columns = []
            for field in model._meta.concrete_fields:
                col_type = field.get_internal_type().replace("Field", "").lower()
                columns.append(
                    {
                        "name": field.column,
                        "type": col_type,
                        "is_pk": field.primary_key,
                        "is_fk": field.is_relation,
                    }
                )
            tables.append({"name": model._meta.db_table, "columns": columns})
        context["schema_tables"] = tables
        return context

