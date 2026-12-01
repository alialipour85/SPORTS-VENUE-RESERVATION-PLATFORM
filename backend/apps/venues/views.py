from datetime import timedelta

from django.core.cache import caches
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render

from django.utils import timezone

from apps.bookings.cancellation import current_policy
from apps.reviews.services import published_reviews
from apps.schedules.availability import slot_cards
from apps.core.persian_dates import persian_date
from apps.schedules.forms import RangeForm

from .catalog import discovery_filters, public_complexes, public_facilities
from .models import Complex


def home(request):
    complexes = caches["catalog"].get_or_set(
        "home", lambda: list(public_complexes(facility_relations=("sports",))[:3]), 20,
    )
    return render(request, "home.html", {"complexes": complexes})


def directory(request):
    query = request.GET.get("q", "").strip()
    city = request.GET.get("city", "").strip()
    def directory_data():
        complexes = public_complexes(facility_relations=("sports",), **discovery_filters(request.GET))
        page = Paginator(complexes, 9).get_page(request.GET.get("page"))
        page.object_list = list(page.object_list)
        page.paginator.object_list = ()  # Page links use the materialized count and current page.
        cities = list(Complex.objects.public().order_by("city").values_list("city", flat=True).distinct())
        return page, cities

    page, cities = (directory_data() if request.GET else
                    caches["catalog"].get_or_set("directory:first", directory_data, 20))
    return render(request, "venues/directory.html", {
        "page": page, "query": query, "city": city, "cities": cities,
    })


def complex_detail(request, pk):
    complex_ = get_object_or_404(public_complexes(), pk=pk)
    return render(request, "venues/complex.html", {
        "complex": complex_,
        "reviews": Paginator(published_reviews(reservation__complex_id_snapshot=pk).order_by("-created_at", "-pk"), 10)
        .get_page(request.GET.get("reviews_page")),
    })


def facility_detail(request, pk):
    facility = get_object_or_404(public_facilities(), pk=pk)
    now = timezone.now()
    today = timezone.localdate(now)
    requested = request.GET.get("date", today.isoformat())
    form = RangeForm({"first": requested, "last": requested})
    day = form.cleaned_data["first"] if form.is_valid() else today
    return render(request, "venues/facility.html", {
        "facility": facility,
        "cancellation_policy": current_policy(),
        "slots": list(slot_cards(facility, day, day, now)),
        "day": day, "date_errors": form.errors,
        "date_input": requested if form.errors else persian_date(day, "input"),
        "previous_day": day - timedelta(days=1) if day > today else None,
        "next_day": day + timedelta(days=1) if day < today + timedelta(days=180) else None,
    })
