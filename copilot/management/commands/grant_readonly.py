"""Management command that restricts the AI agent's DB role to SELECT-only on store_* tables."""

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "Grant SELECT-only access on store_* tables to the read-only PostgreSQL role."

    def handle(self, *args, **options):
        readonly_user = settings.DATABASES["readonly"]["USER"]
        quoted_user = connection.ops.quote_name(readonly_user)
        store_tables = [model._meta.db_table for model in apps.get_app_config("store").get_models()]

        with connection.cursor() as cursor:
            # First revoke any broad table privileges so auth_*, django_*, and copilot_* are inaccessible
            cursor.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {quoted_user};")
            for table in store_tables:
                quoted_table = connection.ops.quote_name(table)
                cursor.execute(f"GRANT SELECT ON TABLE {quoted_table} TO {quoted_user};")

        self.stdout.write(
            self.style.SUCCESS(
                f"Granted SELECT-only access to '{readonly_user}' on: {', '.join(store_tables)}"
            )
        )
