from django.utils import timezone
from rest_framework import generics, serializers
from rest_framework.exceptions import PermissionDenied

from apps.bookings.models import Reservation, ReservationTransition
from apps.bookings.services import expire_due, permitted_actions
from apps.payments.models import PaymentAttempt, Refund, VenueCollection
from apps.venues.models import Complex, Facility

from .api import TokenAccountMixin
from .permissions import (
    customer_reservation_details, is_complex_manager, is_customer, managed_complexes,
    managed_facilities, managed_reservations, visible_reservations,
)


class TransitionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReservationTransition
        fields = ("from_state", "to_state", "reason", "created_at")


class ReservationSerializer(serializers.ModelSerializer):
    server_time = serializers.DateTimeField(default=timezone.now)
    actions = serializers.SerializerMethodField()
    collection_state = serializers.SerializerMethodField()

    def get_actions(self, obj):
        return permitted_actions(obj, manager=self.context.get("manager", False))

    def get_collection_state(self, obj):
        if obj.payment_method == Reservation.PaymentMethod.AT_VENUE:
            if hasattr(obj, "collection"):
                return "collected"
            return "void" if obj.state == Reservation.State.CANCELLED else "due"
        return None

    class Meta:
        model = Reservation
        fields = (
            "id", "complex_id_snapshot", "complex_name", "facility_id_snapshot", "facility_name",
            "address", "sport_name", "starts_at", "ends_at", "state", "payment_method", "amount",
            "currency", "cancellation_policy", "cancellation_cutoff_at", "hold_expires_at", "created_at", "notes",
            "server_time", "actions", "collection_state",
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
    timeline = TransitionSerializer(source="transitions", many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True, source="visible_payments")
    collection = CollectionSerializer(read_only=True, source="visible_collection", allow_null=True)

    class Meta(ReservationSerializer.Meta):
        fields = (*ReservationSerializer.Meta.fields, "payments", "collection", "timeline")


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
        queryset = visible_reservations(self.request.user).select_related("collection")
        expire_due(queryset)
        return queryset.order_by("-created_at", "pk")


class CustomerReservationList(CustomerScope, generics.ListAPIView):
    serializer_class = ReservationSerializer


class CustomerReservationDetail(CustomerScope, generics.RetrieveAPIView):
    serializer_class = CustomerReservationSerializer

    def get_queryset(self):
        queryset = customer_reservation_details(self.request.user).filter(pk=self.kwargs["pk"])
        expire_due(queryset)
        return queryset


class ManagerScope(TokenAccountMixin):
    def get_serializer_context(self):
        return {**super().get_serializer_context(), "manager": True}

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
        queryset = managed_reservations(self.request.user).select_related("collection")
        expire_due(queryset)
        return queryset.order_by("-created_at", "pk")


class ManagedReservationSerializer(ReservationSerializer):
    payment_status = serializers.SerializerMethodField()

    def get_payment_status(self, obj):
        if obj.payment_method == Reservation.PaymentMethod.AT_VENUE:
            return self.get_collection_state(obj)
        if obj.payment_method == Reservation.PaymentMethod.WALLET:
            return "wallet_paid"
        attempt = obj.payment_attempts.order_by("-created_at", "-pk").first()
        return attempt.state if attempt else None

    timeline = TransitionSerializer(source="transitions", many=True, read_only=True)
    collection = CollectionSerializer(read_only=True, allow_null=True)

    class Meta(ReservationSerializer.Meta):
        fields = (*ReservationSerializer.Meta.fields, "timeline", "collection", "payment_status", "contact_name", "contact_phone")


class ManagedReservationDetail(ManagerScope, generics.RetrieveAPIView):
    serializer_class = ManagedReservationSerializer

    def get_queryset(self):
        queryset = managed_reservations(self.request.user).filter(pk=self.kwargs["pk"])
        expire_due(queryset)
        return queryset
