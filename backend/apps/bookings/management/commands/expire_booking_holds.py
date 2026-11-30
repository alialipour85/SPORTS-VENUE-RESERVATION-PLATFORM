from django.core.management.base import BaseCommand

from apps.bookings.services import expire_due


class Command(BaseCommand):
    help = "Expire stale booking holds and release their claims safely."

    def handle(self, *args, **options):
        expire_due()
        self.stdout.write(self.style.SUCCESS("Expired booking holds processed."))
