from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from apps.accounts.permissions import is_platform_administrator, managed_complexes
from apps.accounts.roles import ROLE_SESSION_KEY, switchable_roles
from apps.accounts.models import User

from .forms import ApplicationForm, FacilityForm
from .models import Complex, Facility


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def apply(request):
    form = ApplicationForm(request.POST if request.method == "POST" else None, request.FILES or None)
    if form.is_valid():
        venue = form.save(commit=False)
        venue.owner = request.user
        venue.save()
        for photo in form.cleaned_data["photos"]:
            venue.images.create(image=photo)
        request.user._owns_complex = True
        if User.Role.MANAGER in switchable_roles(request.user):
            request.session[ROLE_SESSION_KEY] = User.Role.MANAGER
        return redirect("manager-complex", pk=venue.pk)
    return render(request, "venues/form.html", {"form": form, "title": "درخواست ثبت مجموعه", "show_field_requirements": True})


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def edit_complex(request, pk):
    complexes = managed_complexes(request.user)
    if request.method == "POST":
        complexes = complexes.select_for_update()
    venue = get_object_or_404(complexes, pk=pk)
    form = ApplicationForm(request.POST if request.method == "POST" else None, request.FILES or None, instance=venue)
    if form.is_valid():
        form.save()
        for photo in form.cleaned_data["photos"]:
            venue.images.create(image=photo)
        return redirect("manager-complex", pk=venue.pk)
    return render(request, "venues/form.html", {"form": form, "title": "ویرایش مجموعهٔ ورزشی"})


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def facility_form(request, complex_pk, pk=None):
    complexes = managed_complexes(request.user)
    if request.method == "POST":
        complexes = complexes.select_for_update()
    venue = get_object_or_404(complexes, pk=complex_pk)
    facility = get_object_or_404(venue.facilities, pk=pk) if pk else Facility(complex=venue)
    form = FacilityForm(request.POST if request.method == "POST" else None, request.FILES or None, instance=facility)
    if form.is_valid():
        form.save()
        for photo in form.cleaned_data["photos"]:
            facility.images.create(image=photo)
        return redirect("manager-complex", pk=venue.pk)
    return render(request, "venues/form.html", {"form": form, "title": "ویرایش فضای ورزشی" if pk else "افزودن فضای ورزشی"})


@transaction.atomic
def moderate(actor, venue_id, status, reason):
    if not (is_platform_administrator(actor) and actor.has_perm("venues.change_complex")):
        raise PermissionDenied
    venue = Complex.objects.select_for_update().get(pk=venue_id)
    if actor.pk == venue.owner_id and not actor.is_superuser:
        raise PermissionDenied
    transitions = {"pending": {"approved", "rejected"}, "rejected": {"approved"},
                   "approved": {"suspended"}, "suspended": {"approved"}}
    if status not in transitions[venue.status] or (status in {"rejected", "suspended"} and not reason.strip()):
        raise ValueError("تغییر وضعیت مجاز نیست یا دلیل تصمیم ثبت نشده است.")
    previous = venue.status
    venue.status = status
    venue.moderation_reason = reason.strip()
    venue.save(update_fields=["status", "moderation_reason"])
    LogEntry.objects.log_actions(user_id=actor.pk, queryset=[venue], action_flag=CHANGE,
                                 change_message=f"{previous} → {status}: {venue.moderation_reason}")
