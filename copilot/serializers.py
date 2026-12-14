"""DRF serializers for AskDB's API endpoints."""

from rest_framework import serializers

from copilot.models import QueryLog


class AskRequestSerializer(serializers.Serializer):
    question = serializers.CharField(
        min_length=3,
        max_length=500,
        help_text="A plain-English analytics question about the e-commerce store.",
    )
    use_cache = serializers.BooleanField(
        required=False,
        default=True,
        help_text="Return a cached Redis answer when available.",
    )


class AskResponseSerializer(serializers.Serializer):
    answer = serializers.CharField()
    sql = serializers.CharField(allow_blank=True)
    rows = serializers.ListField(child=serializers.DictField())
    status = serializers.ChoiceField(choices=QueryLog.Status.choices)
    retries = serializers.IntegerField()
    execution_ms = serializers.IntegerField()
    cached = serializers.BooleanField()


class QueryLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = QueryLog
        fields = [
            "id",
            "question",
            "generated_sql",
            "status",
            "retries",
            "execution_ms",
            "answer",
            "error",
            "created_at",
        ]


class HealthResponseSerializer(serializers.Serializer):
    status = serializers.CharField(help_text="'ok' when all dependencies are healthy, else 'degraded'.")
    checks = serializers.DictField()
