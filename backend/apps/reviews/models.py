from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Review(models.Model):
    reservation = models.OneToOneField("bookings.Reservation", on_delete=models.PROTECT, related_name="review", verbose_name="رزرو")
    rating = models.PositiveSmallIntegerField("امتیاز", validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField("متن نظر", blank=True)
    published = models.BooleanField("منتشرشده", default=False)
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True)

    class Meta:
        verbose_name = "نظر"
        verbose_name_plural = "نظرها"
        constraints = [
            models.CheckConstraint(condition=models.Q(rating__range=(1, 5)), name="review_rating_one_to_five"),
        ]
