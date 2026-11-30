import os
from datetime import datetime, time, timedelta
from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.files import File
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.bookings.models import BookingClaim, Reservation, ReservationTransition
from apps.payments.models import PaymentAttempt, VenueCollection
from apps.reviews.models import Review
from apps.schedules.models import Closure, TimeSlot, WeeklyAvailabilityRule
from apps.venues.models import Amenity, Complex, Facility, SportType

OWNER_USERNAME = "_varzeshyar_demo_owner"
CUSTOMER_USERNAME = "_varzeshyar_demo_customer"

DEMO_COMPLEXES = (
    ("aftab", "مجموعهٔ ورزشی آفتاب", "تهران", "ونک", "خیابان ونک، کوچهٔ ارغوان",
     "زمین تنیس و سالن بدمینتون برای تمرین انفرادی و گروهی.",
     Complex.Status.APPROVED, (
         ("tennis", "زمین تنیس آفتاب", "تنیس", 4, ("رختکن", "پارکینگ"), 420_000),
         ("badminton", "سالن بدمینتون آفتاب", "بدمینتون", 4, ("رختکن",), 280_000),
     )),
    ("darya", "مجموعهٔ ورزشی دریا", "کرج", "گوهردشت", "بلوار مؤذن، خیابان نسترن",
     "فضای سرپوشیده برای مسابقه و تمرین تیمی.",
     Complex.Status.APPROVED, (
         ("futsal", "سالن فوتسال دریا", "فوتسال", 14, ("دوش", "رختکن"), 610_000),
     )),
    ("sarv", "مجموعهٔ ورزشی سرو", "تهران", "سعادت‌آباد", "خیابان سرو، خیابان آلاله",
     "سالن سرپوشیده با کف‌پوش ورزشی و جایگاه تماشا.",
     Complex.Status.APPROVED, (
         ("volleyball", "سالن والیبال سرو", "والیبال", 12, ("پارکینگ", "جایگاه تماشا"), 540_000),
     )),
    ("bahar", "مجموعهٔ ورزشی بهار", "تهران", "شهران", "بلوار کوهسار، خیابان بهار",
     "مجموعهٔ نمونه در انتظار بررسی.",
     Complex.Status.PENDING, (
         ("basketball", "سالن بسکتبال بهار", "بسکتبال", 12, ("رختکن",), 490_000),
     )),
)


def demo_uuid(kind, slug):
    return uuid5(NAMESPACE_URL, f"https://varzeshyar.example/demo/{kind}/{slug}")


class Command(BaseCommand):
    help = "Populate development-only sample catalog data and optionally enable sample accounts."

    def add_arguments(self, parser):
        parser.add_argument("--with-accounts", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo requires DJANGO_DEBUG=1.")

        password = None
        if options["with_accounts"]:
            password = os.getenv("VARZESHYAR_DEMO_PASSWORD")
            if not password:
                raise CommandError("Set VARZESHYAR_DEMO_PASSWORD when using --with-accounts.")
            try:
                validate_password(password)
            except ValidationError:
                raise CommandError("VARZESHYAR_DEMO_PASSWORD must pass Django password validation.") from None

        owner, created = User.objects.get_or_create(
            username=OWNER_USERNAME, defaults={"role": User.Role.MANAGER, "is_active": False},
        )
        owner = User.objects.select_for_update().get(pk=owner.pk)
        if created:
            owner.set_unusable_password()
            owner.save(update_fields=["password"])
        else:
            known_demo_ids = [demo_uuid("complex", item[0]) for item in DEMO_COMPLEXES]
            if owner.role != User.Role.MANAGER or not owner.complexes.filter(pk__in=known_demo_ids).exists():
                raise CommandError("The sample owner username is already used by a different account.")

        if password and not owner.has_usable_password():
            owner.is_active = True
            owner.set_password(password)
            owner.save(update_fields=["is_active", "password"])

        customer, created = User.objects.get_or_create(username=CUSTOMER_USERNAME, defaults={
            "first_name": "مشتری نمونه", "is_active": False,
        })
        if created:
            customer.set_unusable_password()
            customer.save(update_fields=["password"])
        if (password and not customer.has_usable_password() and customer.role == User.Role.CUSTOMER
                and not customer.is_staff and not customer.is_superuser and customer.first_name == "مشتری نمونه"):
            customer.set_password(password)
            customer.is_active = True
            customer.save(update_fields=["password", "is_active"])

        tomorrow = timezone.localdate() + timedelta(days=1)
        for slug, name, city, area, address, description, status, facilities in DEMO_COMPLEXES:
            complex_, _ = Complex.objects.get_or_create(
                pk=demo_uuid("complex", slug),
                defaults={
                    "owner": owner, "name": name, "city": city, "area": area,
                    "address": address, "description": description, "status": status,
                },
            )
            if complex_.owner_id != owner.pk:
                raise CommandError("A sample complex identifier is already in use.")
            if not complex_.images.exists():
                with open(finders.find(f"venues/{slug}.webp"), "rb") as source:
                    complex_.images.create(image=File(source, name=f"{slug}.webp"), alt_text=name)
            for facility_data in facilities:
                self.seed_facility(complex_, facility_data, tomorrow)
        if customer.role == User.Role.CUSTOMER and (created or customer.first_name in {"", "مشتری نمونه"}):
            self.seed_reservations(owner, customer, tomorrow - timedelta(days=1))
        self.stdout.write(self.style.SUCCESS("Demo catalog and sample reservations are ready."))

    def seed_reservations(self, owner, customer, today):
        facility = Facility.objects.select_for_update(of=("self",)).select_related("complex").get(pk=demo_uuid("facility", "tennis"))
        if facility.complex.status != Complex.Status.APPROVED or not facility.active:
            return
        samples = (
            (-2, 15, Reservation.State.COMPLETED, Reservation.PaymentMethod.AT_VENUE),
            (-2, 16, Reservation.State.COMPLETED, Reservation.PaymentMethod.DEMO),
            (-2, 17, Reservation.State.NO_SHOW, Reservation.PaymentMethod.AT_VENUE),
            (-1, 15, Reservation.State.CANCELLED, Reservation.PaymentMethod.AT_VENUE),
            (1, 16, Reservation.State.CONFIRMED, Reservation.PaymentMethod.AT_VENUE),
        )
        for offset, hour, state, method in samples:
            start = timezone.make_aware(datetime.combine(today + timedelta(days=offset), time(hour)))
            end = start + timedelta(hours=1)
            key = f"seed-stage-six-{start.isoformat()}"
            if customer.reservations.filter(idempotency_key=key).exists():
                continue
            overlap = {"starts_at__lt": end, "ends_at__gt": start}
            slot = facility.slots.select_for_update().filter(starts_at=start, ends_at=end, enabled=True).first()
            if facility.closures.filter(**overlap).exists() or (slot and hasattr(slot, "claim")):
                continue
            if slot is None:
                if facility.slots.filter(enabled=True, **overlap).exists():
                    continue
                slot = facility.slots.create(starts_at=start, ends_at=end, price=420_000)
            venue = facility.complex
            booking = Reservation.objects.create(
                customer=customer, slot=slot, state=state, payment_method=method, idempotency_key=key,
                checkout_fingerprint="0" * 64, complex_id_snapshot=venue.pk, complex_name=venue.name,
                facility_id_snapshot=facility.pk, facility_name=facility.name, address=venue.address,
                contact_name="مشتری نمونه", sport_name="تنیس", starts_at=start, ends_at=end, amount=slot.price,
                cancellation_cutoff_at=start - timedelta(hours=2),
            )
            if state != Reservation.State.CANCELLED:
                BookingClaim.objects.create(slot=slot, reservation=booking)
            ReservationTransition.objects.create(reservation=booking, actor=customer, to_state=Reservation.State.CONFIRMED,
                                                 reason="دادهٔ نمونهٔ ارائه")
            if state != Reservation.State.CONFIRMED:
                ReservationTransition.objects.create(reservation=booking, actor=owner, from_state=Reservation.State.CONFIRMED,
                                                     to_state=state, reason="دادهٔ نمونهٔ ارائه")
            if state == Reservation.State.COMPLETED:
                if method == Reservation.PaymentMethod.AT_VENUE:
                    VenueCollection.objects.create(reservation=booking, recorded_by=owner, amount=booking.amount)
                else:
                    PaymentAttempt.objects.create(reservation=booking, state=PaymentAttempt.State.SUCCEEDED,
                                                  amount=booking.amount, resolved_at=timezone.now())
                Review.objects.create(reservation=booking, rating=5 if method == Reservation.PaymentMethod.AT_VENUE else 4,
                                      comment="نظر نمونهٔ ارائه برای این رزرو انجام‌شده.", published=True)

    def seed_facility(self, complex_, data, tomorrow):
        slug, name, sport, capacity, amenities, price = data
        facility, created = Facility.objects.get_or_create(
            pk=demo_uuid("facility", slug),
            defaults={"complex": complex_, "name": name, "capacity": capacity},
        )
        facility = Facility.objects.select_for_update().get(pk=facility.pk)
        if facility.complex_id != complex_.pk:
            raise CommandError("A sample facility identifier is already in use.")
        if created:
            facility.sports.add(SportType.objects.get_or_create(name=sport)[0])
            facility.amenities.set([Amenity.objects.get_or_create(name=name)[0] for name in amenities])

        WeeklyAvailabilityRule.objects.get_or_create(
            facility=facility, weekday=tomorrow.weekday(), start_time=time(16), end_time=time(19),
            slot_minutes=60, gap_minutes=0, price=price,
        )
        for offset in (0, 2, 4):
            day = tomorrow + timedelta(days=offset)
            for hour in (16, 17, 18):
                start = timezone.make_aware(datetime.combine(day, time(hour)))
                end = start + timedelta(hours=1)
                slots = TimeSlot.objects.filter(facility=facility)
                if slots.filter(starts_at=start, ends_at=end).exists():
                    continue
                occupied_interval = {"starts_at__lt": end, "ends_at__gt": start}
                if slots.filter(enabled=True, **occupied_interval).exists():
                    continue
                if Closure.objects.filter(facility=facility, **occupied_interval).exists():
                    continue
                slots.create(facility=facility, starts_at=start, ends_at=end, price=price)
