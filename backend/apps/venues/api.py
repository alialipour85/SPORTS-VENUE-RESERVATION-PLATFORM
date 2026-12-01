from django.core.cache import caches
from rest_framework import serializers, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .catalog import discovery_filters, public_complexes, public_facilities
from .models import Complex, ComplexImage, Facility, FacilityImage


class ComplexImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplexImage
        fields = ("image", "alt_text")


class FacilityImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = FacilityImage
        fields = ("image", "alt_text")


class FacilitySerializer(serializers.ModelSerializer):
    complex_id = serializers.UUIDField(read_only=True)
    sports = serializers.SlugRelatedField(many=True, read_only=True, slug_field="name")
    amenities = serializers.SlugRelatedField(many=True, read_only=True, slug_field="name")
    starting_price = serializers.IntegerField(read_only=True, allow_null=True)
    rating_average = serializers.FloatField(read_only=True, allow_null=True)
    review_count = serializers.IntegerField(read_only=True)
    images = FacilityImageSerializer(many=True, read_only=True)

    class Meta:
        model = Facility
        fields = ("id", "complex_id", "name", "description", "capacity", "sports", "amenities", "images", "starting_price", "rating_average", "review_count")


class ComplexSerializer(serializers.ModelSerializer):
    starting_price = serializers.IntegerField(read_only=True, allow_null=True)
    rating_average = serializers.FloatField(read_only=True, allow_null=True)
    review_count = serializers.IntegerField(read_only=True)
    images = ComplexImageSerializer(many=True, read_only=True)

    class Meta:
        model = Complex
        fields = ("id", "name", "city", "area", "address", "phone", "description", "rules", "images", "starting_price", "rating_average", "review_count")


class ComplexDetailSerializer(ComplexSerializer):
    facilities = FacilitySerializer(many=True, read_only=True)

    class Meta(ComplexSerializer.Meta):
        fields = (*ComplexSerializer.Meta.fields, "facilities")


class PublicCatalogViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = (AllowAny,)
    lookup_value_regex = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"


class ComplexViewSet(PublicCatalogViewSet):
    serializer_class = ComplexSerializer

    def list(self, request, *args, **kwargs):
        list_complexes = super().list
        if request.query_params:
            return list_complexes(request, *args, **kwargs)
        key = f"api:complexes:{request.scheme}:{request.get_host()}"
        data = caches["catalog"].get_or_set(
            key, lambda: dict(list_complexes(request, *args, **kwargs).data), 20,
        )
        return Response(data)

    def get_queryset(self):
        if self.action == "list":
            params = self.request.query_params
            return public_complexes(facility_relations=None, **discovery_filters(params))
        return public_complexes()

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ComplexDetailSerializer
        return super().get_serializer_class()


class FacilityViewSet(PublicCatalogViewSet):
    serializer_class = FacilitySerializer
    def get_queryset(self):
        return public_facilities(**discovery_filters(self.request.query_params)) if self.action == "list" else public_facilities()
