import os

import django
from django.core.management import call_command
from django.db import connection


if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    # A rolling deploy can start two containers against the same schema.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_lock(%s, %s)", [1696604708, 1])
    try:
        call_command("migrate", interactive=False)
    finally:
        connection.close()
