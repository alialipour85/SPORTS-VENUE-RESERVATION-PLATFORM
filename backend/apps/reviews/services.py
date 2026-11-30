from django.contrib.admin.models import CHANGE, LogEntry
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Avg, Count, IntegerField, OuterRef, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.accounts.permissions import is_customer, is_platform_administrator, managed_reservations
from apps.bookings.models import Reservation

from .models import Review


def eligible(booking):
    return booking.state == Reservation.State.COMPLETED and booking.ends_at <= timezone.now()


def published_reviews(**scope):
    return Review.objects.filter(published=True, reservation__state=Reservation.State.COMPLETED,
                                 reservation__ends_at__lte=timezone.now(), **scope)


def with_ratings(queryset, snapshot_field):
    key = f"reservation__{snapshot_field}"
    scores = published_reviews(**{key: OuterRef("pk")}).order_by().values(key).annotate(
        average=Avg("rating"), count=Count("pk"),
    )
    return queryset.annotate(
        rating_average=Subquery(scores.values("average")[:1]),
        review_count=Coalesce(Subquery(scores.values("count")[:1], output_field=IntegerField()), Value(0)),
    )


@transaction.atomic
def save_customer_review(user, booking, *, rating=None, comment="", withdraw=False):
    booking = Reservation.objects.select_for_update().get(pk=booking.pk)
    if not is_customer(user) or booking.customer_id != user.pk:
        raise PermissionDenied
    if not eligible(booking):
        raise ValidationError("ثبت نظر فقط برای رزرو انجام‌شده پس از پایان نوبت مجاز است.")
    review = Review.objects.filter(reservation=booking).first()
    if review and not review.published:
        raise ValidationError("این نظر از نمایش خارج شده است.")
    if withdraw:
        if review is None:
            raise ValidationError("نظری برای حذف وجود ندارد.")
        review.published = False
        review.save(update_fields=["published"])
        return review
    comment = comment.strip()
    if rating not in range(1, 6) or not 1 <= len(comment) <= 1500:
        raise ValidationError("امتیاز ۱ تا ۵ و متن نظر تا ۱۵۰۰ نویسه الزامی است.")
    if review is None:
        return Review.objects.create(reservation=booking, rating=rating, comment=comment, published=True)
    review.rating = rating
    review.comment = comment
    review.save(update_fields=["rating", "comment"])
    return review


@transaction.atomic
def reply_to_review(user, review, text):
    review = Review.objects.select_for_update().get(pk=review.pk)
    if not managed_reservations(user).filter(pk=review.reservation_id).exists():
        raise PermissionDenied
    text = text.strip()
    if not review.published or not 1 <= len(text) <= 1000:
        raise ValidationError("برای نظر منتشرشده پاسخی تا ۱۰۰۰ نویسه ثبت کنید.")
    review.reply = text
    review.replied_by = user
    review.replied_at = timezone.now()
    review.save(update_fields=["reply", "replied_by", "replied_at"])
    return review


def can_moderate(user):
    return (is_platform_administrator(user)
            and user.has_perm("reviews.moderate_review") and user.has_perm("reviews.view_review"))


@transaction.atomic
def hide_review(user, review, reason):
    if not can_moderate(user):
        raise PermissionDenied
    review = Review.objects.select_for_update().get(pk=review.pk)
    reason = reason.strip()
    if not review.published or not 1 <= len(reason) <= 250:
        raise ValidationError("برای پنهان‌سازی نظر منتشرشده، دلیل را وارد کنید.")
    review.published = False
    review.moderation_reason = reason
    review.save(update_fields=["published", "moderation_reason"])
    LogEntry.objects.log_actions(user_id=user.pk, queryset=[review], action_flag=CHANGE,
                                 change_message=f"پنهان‌سازی نظر: {reason}")
    return review
