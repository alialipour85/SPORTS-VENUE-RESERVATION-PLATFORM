from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeOperators
from django.db import models


class WeeklyAvailabilityRule(models.Model):
    facility = models.ForeignKey("venues.Facility", on_delete=models.PROTECT, related_name="weekly_rules", verbose_name="فضای ورزشی")
    weekday = models.PositiveSmallIntegerField("روز هفته", help_text="دوشنبه ۰ و یکشنبه ۶ است.")
    start_time = models.TimeField("ساعت شروع")
    end_time = models.TimeField("ساعت پایان")
    gap_minutes = models.PositiveSmallIntegerField("فاصلهٔ بین بازه‌ها", default=0)
    slot_minutes = models.PositiveSmallIntegerField("مدت بازه به دقیقه")
    price = models.PositiveBigIntegerField("قیمت به تومان")
    enabled = models.BooleanField("فعال", default=True)

    class Meta:
        verbose_name = "برنامهٔ هفتگی"
        verbose_name_plural = "برنامه‌های هفتگی"
        constraints = [
            models.CheckConstraint(condition=models.Q(weekday__lte=6), name="rule_valid_weekday"),
            models.CheckConstraint(condition=models.Q(end_time__gt=models.F("start_time")), name="rule_positive_interval"),
            models.CheckConstraint(condition=models.Q(slot_minutes__gt=0), name="rule_positive_slot_minutes"),
        ]


class Closure(models.Model):
    facility = models.ForeignKey("venues.Facility", on_delete=models.PROTECT, related_name="closures", verbose_name="فضای ورزشی")
    starts_at = models.DateTimeField("زمان شروع")
    ends_at = models.DateTimeField("زمان پایان")
    reason = models.CharField("دلیل", max_length=250)

    class Meta:
        verbose_name = "تعطیلی"
        verbose_name_plural = "تعطیلی‌ها"
        constraints = [
            models.CheckConstraint(condition=models.Q(ends_at__gt=models.F("starts_at")), name="closure_positive_interval"),
        ]


class TimeSlot(models.Model):
    facility = models.ForeignKey("venues.Facility", on_delete=models.PROTECT, related_name="slots", verbose_name="فضای ورزشی")
    starts_at = models.DateTimeField("زمان شروع")
    ends_at = models.DateTimeField("زمان پایان")
    price = models.PositiveBigIntegerField("قیمت به تومان")
    enabled = models.BooleanField("فعال", default=True)

    class Meta:
        verbose_name = "بازهٔ زمانی"
        verbose_name_plural = "بازه‌های زمانی"
        ordering = ("starts_at", "pk")
        indexes = [models.Index(fields=("facility", "starts_at"), name="slot_facility_start_idx")]
        constraints = [
            models.CheckConstraint(condition=models.Q(ends_at__gt=models.F("starts_at")), name="slot_positive_interval"),
            ExclusionConstraint(
                name="slot_no_enabled_overlap",
                expressions=[
                    ("facility", RangeOperators.EQUAL),
                    (
                        models.Func("starts_at", "ends_at", models.Value("[)"),
                                    function="TSTZRANGE", output_field=DateTimeRangeField()),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=models.Q(enabled=True),
            ),
        ]

    def __str__(self):
        return f"{self.facility} · {self.starts_at:%Y-%m-%d %H:%M}"
