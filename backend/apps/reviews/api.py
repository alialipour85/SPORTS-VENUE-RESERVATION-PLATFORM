from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.api import TokenAccountMixin
from apps.accounts.permissions import is_customer, visible_reservations
from apps.venues.models import Complex

from .models import Review
from .services import published_reviews, save_customer_review


class PublicReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = Review
        fields = ("id", "rating", "comment", "created_at", "reply", "replied_at")


class PrivateReviewSerializer(PublicReviewSerializer):
    class Meta(PublicReviewSerializer.Meta):
        fields = (*PublicReviewSerializer.Meta.fields, "published", "moderation_reason")


class ReviewInput(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=1500)


class PublicReviewList(generics.ListAPIView):
    permission_classes = (AllowAny,)
    serializer_class = PublicReviewSerializer

    def get_queryset(self):
        venue = get_object_or_404(Complex.objects.public(), pk=self.kwargs["pk"])
        return published_reviews(reservation__complex_id_snapshot=venue.pk).order_by("-created_at", "-pk")


class CustomerReviewView(TokenAccountMixin, APIView):
    def booking(self, request, pk):
        if not is_customer(request.user):
            raise PermissionDenied
        return get_object_or_404(visible_reservations(request.user), pk=pk)

    def get(self, request, pk):
        review = get_object_or_404(Review, reservation=self.booking(request, pk))
        return Response(PrivateReviewSerializer(review).data)

    def put(self, request, pk):
        booking = self.booking(request, pk)
        form = ReviewInput(data=request.data)
        form.is_valid(raise_exception=True)
        try:
            review = save_customer_review(request.user, booking, **form.validated_data)
        except DjangoValidationError as error:
            raise ValidationError({"review": error.messages}) from error
        return Response(PrivateReviewSerializer(review).data)

    def delete(self, request, pk):
        booking = self.booking(request, pk)
        try:
            save_customer_review(request.user, booking, withdraw=True)
        except DjangoValidationError as error:
            raise ValidationError({"review": error.messages}) from error
        return Response(status=204)
