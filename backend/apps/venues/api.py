from rest_framework import serializers, viewsets
from rest_framework.permissions import AllowAny

from .catalog import public_complexes, public_facilities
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
    images = FacilityImageSerializer(many=True, read_only=True)

    class Meta:
        model = Facility
        fields = ("id", "complex_id", "name", "description", "capacity", "sports", "amenities", "images")


class ComplexSerializer(serializers.ModelSerializer):
    images = ComplexImageSerializer(many=True, read_only=True)

    class Meta:
        model = Complex
        fields = ("id", "name", "city", "area", "address", "phone", "description", "images")


class ComplexDetailSerializer(ComplexSerializer):
    facilities = FacilitySerializer(many=True, read_only=True)

    class Meta(ComplexSerializer.Meta):
        fields = (*ComplexSerializer.Meta.fields, "facilities")


class PublicCatalogViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = (AllowAny,)
    lookup_value_regex = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"


class ComplexViewSet(PublicCatalogViewSet):
    serializer_class = ComplexSerializer

    def get_queryset(self):
        if self.action == "list":
            params = self.request.query_params
            return public_complexes(params.get("q", "").strip(), params.get("city", "").strip())
        return public_complexes()

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ComplexDetailSerializer
        return super().get_serializer_class()


class FacilityViewSet(PublicCatalogViewSet):
    serializer_class = FacilitySerializer
    queryset = public_facilities()
