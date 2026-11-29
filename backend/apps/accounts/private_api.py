from rest_framework import generics, serializers
from rest_framework.exceptions import PermissionDenied

from apps.bookings.models import Reservation
from apps.payments.models import PaymentAttempt, Refund, VenueCollection
from apps.venues.models import Complex, Facility

from .api import TokenAccountMixin
from .permissions import (
    customer_reservation_details, is_complex_manager, is_customer, managed_complexes,
    managed_facilities, managed_reservations, visible_reservations,
)


class ReservationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reservation
        fields = (
            "id", "complex_id_snapshot", "complex_name", "facility_id_snapshot", "facility_name",
            "address", "sport_name", "starts_at", "ends_at", "state", "payment_method", "amount",
            "currency", "cancellation_cutoff_at", "hold_expires_at", "created_at",
        )


class RefundSerializer(serializers.ModelSerializer):
    class Meta:
        model = Refund
        fields = ("amount", "simulated", "created_at")


class PaymentSerializer(serializers.ModelSerializer):
    refund = RefundSerializer(read_only=True, source="visible_refund", allow_null=True)

    class Meta:
        model = PaymentAttempt
        fields = ("id", "state", "amount", "created_at", "resolved_at", "refund")


class CollectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = VenueCollection
        fields = ("amount", "collected_at")


class CustomerReservationSerializer(ReservationSerializer):
    payments = PaymentSerializer(many=True, read_only=True, source="visible_payments")
    collection = CollectionSerializer(read_only=True, source="visible_collection", allow_null=True)

    class Meta(ReservationSerializer.Meta):
        fields = (*ReservationSerializer.Meta.fields, "payments", "collection")


class ManagedFacilitySerializer(serializers.ModelSerializer):
    class Meta:
        model = Facility
        fields = ("id", "complex_id", "name", "active", "capacity")


class ManagedComplexSerializer(serializers.ModelSerializer):
    class Meta:
        model = Complex
        fields = ("id", "name", "city", "area", "status", "moderation_reason", "active")


class CustomerScope(TokenAccountMixin):
    def check_permissions(self, request):
        super().check_permissions(request)
        if not is_customer(request.user):
            raise PermissionDenied

    def get_queryset(self):
        return visible_reservations(self.request.user).order_by("-created_at", "pk")


class CustomerReservationList(CustomerScope, generics.ListAPIView):
    serializer_class = ReservationSerializer


class CustomerReservationDetail(CustomerScope, generics.RetrieveAPIView):
    serializer_class = CustomerReservationSerializer

    def get_queryset(self):
        return customer_reservation_details(self.request.user)


class ManagerScope(TokenAccountMixin):
    def check_permissions(self, request):
        super().check_permissions(request)
        if not is_complex_manager(request.user):
            raise PermissionDenied


class ManagedComplexList(ManagerScope, generics.ListAPIView):
    serializer_class = ManagedComplexSerializer

    def get_queryset(self):
        return managed_complexes(self.request.user)


class ManagedComplexDetail(ManagerScope, generics.RetrieveAPIView):
    serializer_class = ManagedComplexSerializer

    def get_queryset(self):
        return managed_complexes(self.request.user)


class ManagedFacilityDetail(ManagerScope, generics.RetrieveAPIView):
    serializer_class = ManagedFacilitySerializer

    def get_queryset(self):
        return managed_facilities(self.request.user).filter(complex_id=self.kwargs["complex_pk"])


class ManagedReservationList(ManagerScope, generics.ListAPIView):
    serializer_class = ReservationSerializer

    def get_queryset(self):
        return managed_reservations(self.request.user).order_by("-created_at", "pk")


class ManagedReservationDetail(ManagerScope, generics.RetrieveAPIView):
    serializer_class = ReservationSerializer

    def get_queryset(self):
        return managed_reservations(self.request.user)
