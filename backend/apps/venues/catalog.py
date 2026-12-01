from django.db.models import OuterRef, Prefetch, Q, Subquery

from apps.reviews.services import with_ratings
from apps.schedules.services import available_slots

from .models import Complex, Facility


def discovery_filters(params):
    return {key: params.get(key, "").strip() for key in
            ("q", "city", "area", "sport", "amenity", "min_price", "max_price")}


def public_facilities(q="", city="", area="", sport="", amenity="", min_price="", max_price=""):
    slots = available_slots().filter(facility_id=OuterRef("pk"))
    for value, lookup in ((min_price, "price__gte"), (max_price, "price__lte")):
        if value:
            if not value.isdecimal() or len(value) > 18:
                slots = slots.none()
                continue
            slots = slots.filter(**{lookup: int(value)})

    facilities = Facility.objects.public().select_related("complex").prefetch_related("sports", "amenities", "images").annotate(
        starting_price=Subquery(slots.order_by("price").values("price")[:1])
    )
    if min_price or max_price:
        facilities = facilities.filter(starting_price__isnull=False)
    if q:
        facilities = facilities.filter(Q(name__icontains=q) | Q(sports__name__icontains=q) |
                                      Q(complex__name__icontains=q) | Q(complex__city__icontains=q) |
                                      Q(complex__area__icontains=q))
    for value, key in ((city, "complex__city__iexact"), (area, "complex__area__iexact"),
                       (sport, "sports__name__iexact"), (amenity, "amenities__name__iexact")):
        if value:
            facilities = facilities.filter(**{key: value})
    return with_ratings(facilities.distinct(), "facility_id_snapshot")


def public_complexes(q="", city="", area="", *, facility_relations=("sports", "amenities", "images"), **filters):
    facilities = public_facilities(**filters)
    complexes = Complex.objects.public().prefetch_related("images")
    if facility_relations is not None:
        complexes = complexes.prefetch_related(Prefetch(
            "facilities", queryset=facilities.prefetch_related(None).prefetch_related(*facility_relations),
        ))
    complexes = complexes.annotate(starting_price=Subquery(
        facilities.filter(complex_id=OuterRef("pk"), starting_price__isnull=False)
        .order_by("starting_price").values("starting_price")[:1]
    ))
    if any(filters.values()):
        complexes = complexes.filter(pk__in=facilities.values("complex_id"))
    if q:
        complexes = complexes.filter(Q(name__icontains=q) | Q(city__icontains=q) |
                                     Q(area__icontains=q) | Q(pk__in=facilities.filter(
                                         Q(name__icontains=q) | Q(sports__name__icontains=q)).values("complex_id")))
    if city:
        complexes = complexes.filter(city__iexact=city)
    if area:
        complexes = complexes.filter(area__iexact=area)
    return with_ratings(complexes, "complex_id_snapshot")
