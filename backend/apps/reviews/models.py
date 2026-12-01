from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Review(models.Model):
    reservation = models.OneToOneField("bookings.Reservation", on_delete=models.PROTECT, related_name="review", verbose_name="رزرو")
    rating = models.PositiveSmallIntegerField("امتیاز", validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField("متن نظر", blank=True)
    published = models.BooleanField("منتشرشده", default=False)
    reply = models.TextField("پاسخ مجموعه", blank=True)
    replied_at = models.DateTimeField("زمان پاسخ", null=True, blank=True)
    replied_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    moderation_reason = models.CharField("دلیل پنهان‌سازی", max_length=250, blank=True)
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True)

    class Meta:
        verbose_name = "نظر"
        verbose_name_plural = "نظرها"
        permissions = [("moderate_review", "Can hide published reviews")]
        constraints = [
            models.CheckConstraint(condition=models.Q(rating__range=(1, 5)), name="review_rating_one_to_five"),
        ]

    def __str__(self):
        return f"نظر {self.pk}"
