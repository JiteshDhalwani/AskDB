"""Management command to index store table schemas and few-shot SQL examples into pgvector."""

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import models

from copilot.agent.llm import get_embeddings_model
from copilot.models import SchemaEmbedding

# Curated few-shot examples that teach the agent join paths, date syntax, and conventions
FEW_SHOT_EXAMPLES: list[tuple[str, str, str]] = [
    (
        "example_top_customers_by_spend",
        "Who are the top 5 customers by total completed spend?",
        (
            "SELECT c.name, c.country, SUM(o.total_amount) AS total_spend, COUNT(o.id) AS order_count "
            "FROM store_customer c "
            "JOIN store_order o ON o.customer_id = c.id "
            "WHERE o.status = 'completed' "
            "GROUP BY c.id, c.name, c.country "
            "ORDER BY total_spend DESC LIMIT 5"
        ),
    ),
    (
        "example_revenue_by_category",
        "What is the total completed revenue by product category?",
        (
            "SELECT cat.name AS category, SUM(oi.quantity * oi.unit_price) AS total_revenue "
            "FROM store_category cat "
            "JOIN store_product p ON p.category_id = cat.id "
            "JOIN store_orderitem oi ON oi.product_id = p.id "
            "JOIN store_order o ON o.id = oi.order_id "
            "WHERE o.status = 'completed' "
            "GROUP BY cat.id, cat.name "
            "ORDER BY total_revenue DESC LIMIT 100"
        ),
    ),
    (
        "example_monthly_revenue_2025",
        "Show monthly completed revenue for 2025.",
        (
            "SELECT DATE_TRUNC('month', created_at)::date AS month, SUM(total_amount) AS revenue "
            "FROM store_order "
            "WHERE status = 'completed' AND created_at >= '2025-01-01' AND created_at < '2026-01-01' "
            "GROUP BY month ORDER BY month ASC LIMIT 12"
        ),
    ),
    (
        "example_orders_by_status",
        "How many orders are in each order status?",
        (
            "SELECT status, COUNT(*) AS order_count, SUM(total_amount) AS total_amount "
            "FROM store_order "
            "GROUP BY status ORDER BY order_count DESC LIMIT 10"
        ),
    ),
    (
        "example_top_selling_products",
        "What are the top 5 best-selling products by units sold?",
        (
            "SELECT p.name, SUM(oi.quantity) AS units_sold, SUM(oi.quantity * oi.unit_price) AS revenue "
            "FROM store_product p "
            "JOIN store_orderitem oi ON oi.product_id = p.id "
            "JOIN store_order o ON o.id = oi.order_id "
            "WHERE o.status = 'completed' "
            "GROUP BY p.id, p.name "
            "ORDER BY units_sold DESC LIMIT 5"
        ),
    ),
    (
        "example_customers_by_country",
        "How many customers do we have in each country?",
        (
            "SELECT country, COUNT(*) AS customer_count "
            "FROM store_customer "
            "GROUP BY country ORDER BY customer_count DESC LIMIT 50"
        ),
    ),
    (
        "example_average_order_value_by_country",
        "What is the average completed order value by customer country?",
        (
            "SELECT c.country, ROUND(AVG(o.total_amount), 2) AS avg_order_value, COUNT(o.id) AS orders "
            "FROM store_customer c "
            "JOIN store_order o ON o.customer_id = c.id "
            "WHERE o.status = 'completed' "
            "GROUP BY c.country ORDER BY avg_order_value DESC LIMIT 50"
        ),
    ),
    (
        "example_low_stock_products",
        "Which products have fewer than 20 units left in stock?",
        (
            "SELECT p.name, cat.name AS category, p.stock_quantity, p.price "
            "FROM store_product p "
            "JOIN store_category cat ON cat.id = p.category_id "
            "WHERE p.stock_quantity < 20 "
            "ORDER BY p.stock_quantity ASC LIMIT 100"
        ),
    ),
    (
        "example_refund_rate",
        "What percentage of all orders were refunded?",
        (
            "SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'refunded') / NULLIF(COUNT(*), 0), 2) "
            "AS refund_percentage, COUNT(*) FILTER (WHERE status = 'refunded') AS refunded_orders, "
            "COUNT(*) AS total_orders FROM store_order LIMIT 1"
        ),
    ),
    (
        "example_customer_signups_by_year",
        "How many customers signed up each year?",
        (
            "SELECT EXTRACT(YEAR FROM signup_date)::int AS signup_year, COUNT(*) AS new_customers "
            "FROM store_customer "
            "GROUP BY signup_year ORDER BY signup_year ASC LIMIT 20"
        ),
    ),
]


def _describe_model(model: type[models.Model]) -> str:
    """Turn a Django model into a concise schema description for the LLM."""
    lines = [f"Table: {model._meta.db_table} (Django model: {model.__name__})"]
    for field in model._meta.concrete_fields:
        col_type = field.get_internal_type()
        details = [col_type]
        if isinstance(field, models.ForeignKey):
            target_table = field.related_model._meta.db_table
            details.append(f"FK -> {target_table}.id")
        if field.choices:
            choices_str = ", ".join(repr(val) for val, _ in field.choices)
            details.append(f"allowed values: {choices_str}")
        lines.append(f"  - {field.column} ({'; '.join(details)})")
    return "\n".join(lines)


class Command(BaseCommand):
    help = "Embed store table schemas and few-shot SQL examples into pgvector (SchemaEmbedding)."

    def handle(self, *args, **options):
        documents: list[tuple[str, str, str]] = []

        # 1. Auto-describe all models in the store app
        for model in apps.get_app_config("store").get_models():
            documents.append(
                (SchemaEmbedding.Kind.TABLE, model._meta.db_table, _describe_model(model))
            )

        # 2. Add curated few-shot SQL examples
        for name, question, sql in FEW_SHOT_EXAMPLES:
            content = f"Question: {question}\nSQL: {sql}"
            documents.append((SchemaEmbedding.Kind.EXAMPLE, name, content))

        # 3. Generate embeddings in one batch call via Gemini
        embeddings_model = get_embeddings_model()
        texts = [content for _, _, content in documents]
        vectors = embeddings_model.embed_documents(
            texts,
            output_dimensionality=settings.EMBEDDING_DIMENSIONS,
        )

        # 4. Upsert into PostgreSQL pgvector table
        for (kind, name, content), vector in zip(documents, vectors):
            SchemaEmbedding.objects.update_or_create(
                name=name,
                defaults={
                    "kind": kind,
                    "content": content,
                    "embedding": vector,
                },
            )

        table_count = sum(1 for k, _, _ in documents if k == SchemaEmbedding.Kind.TABLE)
        example_count = sum(1 for k, _, _ in documents if k == SchemaEmbedding.Kind.EXAMPLE)
        self.stdout.write(
            self.style.SUCCESS(
                f"Indexed {table_count} table schemas and {example_count} few-shot SQL examples into pgvector."
            )
        )
