from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from common.notify import notify_staff
from common.phone import InvalidPhone, normalise_phone

from .models import Event, Registration
from .serializers import (
    EventDetailSerializer,
    EventListSerializer,
    RegistrationSerializer,
    RegistrationStatusSerializer,
)


def public_events():
    """Drafts are invisible to the website until an organiser opens them."""
    return Event.objects.exclude(status=Event.Status.DRAFT)


class EventList(generics.ListAPIView):
    serializer_class = EventListSerializer
    pagination_class = None
    queryset = public_events()


class EventDetail(generics.RetrieveAPIView):
    serializer_class = EventDetailSerializer
    lookup_field = "slug"
    queryset = public_events()


class RegistrationCreate(generics.CreateAPIView):
    serializer_class = RegistrationSerializer
    throttle_scope = "submit"

    def get_event(self):
        return get_object_or_404(public_events(), slug=self.kwargs["slug"])

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "event": self.get_event()}

    def perform_create(self, serializer):
        registration = serializer.save()
        registration.record_request(self.request)
        registration.save(update_fields=["submitted_ip", "user_agent"])

        notify_staff(
            f"Registration: {registration.event.title}",
            f"{registration.full_name} ({registration.phone})\n"
            f"Reference: {registration.reference}\n"
            f"Assembly: {registration.assembly or '—'}  Region: {registration.region or '—'}",
        )


class RegistrationStatus(APIView):
    """
    Look up a registration by the phone number used to make it.

    Unauthenticated by design — a delegate arriving at the gate has their phone
    and nothing else. Throttled, and the response carries no contact details
    beyond the name the person themselves entered.
    """

    throttle_scope = "lookup"

    def post(self, request):
        try:
            phone = normalise_phone(request.data.get("phone"))
        except InvalidPhone as error:
            return Response({"phone": [str(error)]}, status=status.HTTP_400_BAD_REQUEST)

        # Numbers are stored canonically, so this is an indexed lookup however
        # the caller happened to type theirs.
        matches = (
            Registration.objects.select_related("event")
            .filter(phone=phone)
            .exclude(status=Registration.Status.CANCELLED)
            .order_by("-created_at")
        )

        if not matches:
            return Response(
                {"found": False, "detail": "No registration found for that number."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            {"found": True, "registrations": RegistrationStatusSerializer(matches, many=True).data}
        )
