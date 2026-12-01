from datetime import datetime, timedelta, timezone as utc_timezone
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.venues.models import Facility

from .models import Closure, TimeSlot
from .services import active_claims

TEHRAN = ZoneInfo("Asia/Tehran")


def local_instant(day, clock):
    naive = datetime.combine(day, clock)
    value = naive.replace(tzinfo=TEHRAN)
    if (value.astimezone(utc_timezone.utc).astimezone(TEHRAN).replace(tzinfo=None) != naive
            or value.utcoffset() != value.replace(fold=1).utcoffset()):
        raise ValidationError("این ساعت محلی وجود ندارد یا مبهم است.")
    return value


def candidates(data):
    first, last = data["first"], data["last"]
    gap = data["gap"]
    length = timedelta(minutes=data["duration"])
    intervals = []
    for offset in range((last - first).days + 1):
        day = first + timedelta(days=offset)
        if day.weekday() != data["weekday"]:
            continue
        start = local_instant(day, data["opens"])
        end = local_instant(day, data["closes"])
        while start + length <= end:
            intervals.append((start, start + length))
            start += length + timedelta(minutes=gap)
    return intervals


def plan(facility, intervals):
    if not intervals:
        return []
    starts, ends = zip(*intervals)
    window = {"starts_at__lt": max(ends), "ends_at__gt": min(starts)}
    slots = list(facility.slots.filter(enabled=True, **window))
    closures = list(facility.closures.filter(**window))
    snapshot_now = timezone.now()
    rows = []
    for start, end in intervals:
        overlaps = [slot for slot in slots if slot.starts_at < end and slot.ends_at > start]
        if start <= snapshot_now:
            state = "گذشته"
        elif any(block.starts_at < end and block.ends_at > start for block in closures):
            state = "تعطیل"
        elif any(slot.starts_at == start and slot.ends_at == end for slot in overlaps):
            state = "از قبل ثبت شده"
        elif overlaps:
            state = "هم‌پوشانی"
        else:
            state = "قابل ثبت"
        rows.append((start, end, state))
    return rows


@transaction.atomic
def apply_plan(facility, intervals, price, preview):
    Facility.objects.select_for_update().get(pk=facility.pk)
    rows = plan(facility, intervals)
    if rows != preview:
        raise ValidationError("زمان‌بندی تغییر کرده است. پیش‌نمایش را دوباره بررسی کنید.")
    try:
        with transaction.atomic():
            return TimeSlot.objects.bulk_create([
                TimeSlot(facility=facility, starts_at=start, ends_at=end, price=price)
                for start, end, state in rows if state == "قابل ثبت"
            ])
    except IntegrityError as error:
        raise ValidationError("بازه‌ها تداخل دارند. پیش‌نمایش را دوباره بررسی کنید.") from error


class ClosureConflict(ValidationError):
    def __init__(self, reservation_ids):
        self.reservation_ids = reservation_ids
        super().__init__("تعطیلی ثبت نشد. ابتدا وضعیت رزروهای درگیر را جداگانه تعیین کنید.")


@transaction.atomic
def close(facility, start, end, reason):
    Facility.objects.select_for_update().get(pk=facility.pk)
    slots = list(facility.slots.select_for_update().filter(
        starts_at__lt=end, ends_at__gt=start,
    ).order_by("pk").values_list("pk", flat=True))
    conflicts = list(active_claims().filter(slot_id__in=slots).order_by("slot_id").values_list("reservation_id", flat=True))
    if conflicts:
        raise ClosureConflict(conflicts)
    closure = Closure.objects.create(facility=facility, starts_at=start, ends_at=end, reason=reason)
    facility.slots.filter(pk__in=slots).update(enabled=False)
    return closure


@transaction.atomic
def update_slot(facility, pk, price, disable):
    Facility.objects.select_for_update().get(pk=facility.pk)
    slot = facility.slots.select_for_update().get(pk=pk)
    if slot.starts_at <= timezone.now():
        raise ValidationError("تغییر بازهٔ گذشته مجاز نیست.")
    if disable and active_claims().filter(slot=slot).exists():
        raise ValidationError("بازه دارای رزرو فعال است.")
    slot.price = price
    if disable:
        slot.enabled = False
    slot.save(update_fields=["price", "enabled"])
