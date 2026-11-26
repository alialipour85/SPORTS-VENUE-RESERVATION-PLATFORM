from django.db.models import Prefetch, Q

from .models import Complex, Facility


def public_facilities():
    return Facility.objects.public().select_related("complex").prefetch_related("sports", "amenities", "images")


def public_complexes(query="", city=""):
    complexes = Complex.objects.public().prefetch_related(
        "images", Prefetch("facilities", queryset=public_facilities()),
    )
    if query:
        public_facilities_matching = Facility.objects.public().filter(
            Q(name__icontains=query) | Q(sports__name__icontains=query)
        ).values("complex_id")
        complexes = complexes.filter(
            Q(name__icontains=query) | Q(city__icontains=query) |
            Q(area__icontains=query) | Q(pk__in=public_facilities_matching)
        )
    if city:
        complexes = complexes.filter(city__iexact=city)
    return complexes
