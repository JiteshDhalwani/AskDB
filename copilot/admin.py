from django.contrib import admin

from copilot.models import QueryLog, SchemaEmbedding


@admin.register(SchemaEmbedding)
class SchemaEmbeddingAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "updated_at")
    list_filter = ("kind",)


@admin.register(QueryLog)
class QueryLogAdmin(admin.ModelAdmin):
    list_display = ("question", "status", "retries", "execution_ms", "created_at")
    list_filter = ("status",)
    readonly_fields = ("created_at",)
