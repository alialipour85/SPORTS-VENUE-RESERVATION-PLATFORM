from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from apps.accounts.permissions import is_customer, managed_reservations, visible_reservations

from .forms import ReplyForm, ReviewForm
from .models import Review
from .services import eligible, published_reviews, reply_to_review, save_customer_review


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def customer_review(request, pk):
    if not is_customer(request.user):
        raise PermissionDenied
    booking = get_object_or_404(visible_reservations(request.user), pk=pk)
    review = Review.objects.filter(reservation=booking).first()
    if not eligible(booking) or (review and not review.published):
        raise PermissionDenied
    initial = {"rating": review.rating, "comment": review.comment} if review else None
    form = ReviewForm(request.POST if request.method == "POST" else None, initial=initial)
    if form.is_valid():
        try:
            save_customer_review(request.user, booking, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            return redirect("booking-detail", pk=pk)
    return render(request, "venues/form.html", {"form": form, "title": "نظر دربارهٔ این رزرو"})


@login_required
@never_cache
@require_POST
def withdraw_review(request, pk):
    if not is_customer(request.user):
        raise PermissionDenied
    booking = get_object_or_404(visible_reservations(request.user), pk=pk)
    try:
        save_customer_review(request.user, booking, withdraw=True)
    except ValidationError as error:
        return render(request, "reviews/error.html", {"message": error.messages[0]}, status=409)
    return redirect("booking-detail", pk=pk)


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def reply(request, pk):
    booking = get_object_or_404(managed_reservations(request.user), pk=pk)
    review = get_object_or_404(published_reviews(reservation=booking))
    form = ReplyForm(request.POST if request.method == "POST" else None, initial={"reply": review.reply})
    if form.is_valid():
        try:
            reply_to_review(request.user, review, form.cleaned_data["reply"])
        except ValidationError as error:
            form.add_error(None, error)
        else:
            return redirect("manager-reservation", pk=pk)
    return render(request, "venues/form.html", {"form": form, "title": "پاسخ مجموعه به نظر"})
