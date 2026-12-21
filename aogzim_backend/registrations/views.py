"""
Registering, and looking a registration up.

    POST /events/public/<slug>/register/   member self-registration
    POST /registrations/status/            public lookup by phone
    GET  /events/<id>/registrations/       the organiser's list
    POST /events/<id>/registrations/       an organiser registering someone
    POST /registrations/<ref>/cancel/      cancelling one

The two public endpoints are unauthenticated by design — section 4.1: members
need no account — so both carry a honeypot, an IP rate limit, and a record of
the caller's address for after-the-fact triage.
"""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.access import has_permission, region_limit
from accounts.api import EventPermission, method_permissions
from audit.record import record
from events.models import Event

from .models import Registration
from .serializers import (
    ContactSerializer,
    OrganiserRegistrationSerializer,
    RegisterSerializer,
    RegistrationSerializer,
    StatusLookupSerializer,
)
from .services import DuplicateWarning, RegistrationRefused, register


def _confirmation(contact, registrations, event):
    """The body both doors return after a successful registration."""
    total = sum(registration.amount for registration in registrations)
    return {
        "contact": ContactSerializer(contact).data,
        "registrations": RegistrationSerializer(registrations, many=True).data,
        "total": str(total),
        "currency": event.currency,
        "payment_required": event.payment_required,
        "detail": (
            "Registered. Payment is not required for this event."
            if not event.payment_required
            else "Registered. Payment is still outstanding."
        ),
    }


def _refusal(error):
    return Response(
        {"detail": error.message, "code": error.code, **error.extra},
        status=status.HTTP_409_CONFLICT,
    )


def _duplicate_response(error):
    """
    Section 8.4 — a warning, not a rejection.

    409 with the matches and a `code` the client keys on, so the form can show
    "this attendee may already be registered" and offer to continue. Sending
    the same payload back with `acknowledge_duplicates` goes through.
    """
    return Response(
        {
            "detail": str(error),
            "code": "duplicate",
            "duplicates": error.matches,
        },
        status=status.HTTP_409_CONFLICT,
    )


class PublicRegister(APIView):
    """Member self-registration. No account, so: honeypot and a rate limit."""

    authentication_classes = []
    permission_classes = []
    throttle_scope = "submit"

    def post(self, request, slug):
        event = get_object_or_404(Event.objects.filter(is_active=True), slug=slug)

        form = RegisterSerializer(data=request.data)
        form.is_valid(raise_exception=True)

        try:
            contact, registrations = register(
                event=event,
                contact_data=form.validated_data["contact"],
                attendees_data=form.validated_data["attendees"],
                acknowledge_duplicates=form.validated_data["acknowledge_duplicates"],
                source=Registration.Source.SELF,
                request=request,
            )
        except DuplicateWarning as error:
            return _duplicate_response(error)
        except RegistrationRefused as error:
            return _refusal(error)

        record(
            "registrations.create",
            f"{contact.full_name} registered {len(registrations)} attendee(s) "
            f"for {event.name}.",
            request=request,
            event=event,
        )
        return Response(_confirmation(contact, registrations, event), status=status.HTTP_201_CREATED)


class StatusLookup(APIView):
    """
    Section 8.6 — one number returns every attendee behind it.

    A phone number is not a secret, so this is deliberately narrow: it answers
    "what did I register for?" and returns nothing that would not already be
    on the confirmation the same person received.
    """

    authentication_classes = []
    permission_classes = []
    throttle_scope = "lookup"

    def post(self, request):
        form = StatusLookupSerializer(data=request.data)
        form.is_valid(raise_exception=True)

        registrations = (
            Registration.objects.for_phone(form.validated_data["phone"])
            .select_related("attendee", "contact", "event", "category", "region", "assembly")
            .prefetch_related("field_values")
            .order_by("-created_at")
        )

        return Response(
            {
                "count": registrations.count(),
                "registrations": RegistrationSerializer(registrations, many=True).data,
            }
        )


# -------------------------------------------------------------- organiser --


class EventRegistrations(APIView):
    """The registrations for one event, and adding one from the desk."""

    permission_classes = [
        method_permissions(GET="registrations.view", POST="registrations.create")
    ]

    def get_event(self):
        if not hasattr(self, "_event"):
            self._event = get_object_or_404(Event, pk=self.kwargs["event_id"])
        return self._event

    def get(self, request, event_id):
        event = self.get_event()
        registrations = (
            Registration.objects.filter(event=event)
            .select_related("attendee", "contact", "category", "region", "assembly", "created_by")
            .prefetch_related("field_values")
        )
        # A Ministry Organiser sees their own region's people and nobody else.
        # Applied before every filter, so no query parameter can widen it.
        region = region_limit(request.user, event)
        if region is not None:
            registrations = registrations.filter(region_id=region)

        if value := request.query_params.get("status"):
            registrations = registrations.filter(status=value)
        if value := request.query_params.get("payment_status"):
            registrations = registrations.filter(payment_status=value)
        if value := request.query_params.get("category"):
            registrations = registrations.filter(category_id=value)
        if value := request.query_params.get("region"):
            registrations = registrations.filter(region_id=value)

        if search := (request.query_params.get("q") or "").strip():
            # Reference, attendee, contact, and either phone — the four things
            # someone at a desk actually has to hand.
            from common.phone import try_normalise

            number = try_normalise(search)
            registrations = registrations.filter(
                Q(reference__icontains=search)
                | Q(attendee__full_name__icontains=search)
                | Q(contact__full_name__icontains=search)
                | Q(contact__phone=number)
                | Q(attendee__phone=number)
            )

        registrations = registrations.order_by("-created_at")

        # Paginated, because section 11.5 expects tens of thousands of these.
        try:
            limit = min(int(request.query_params.get("limit", 50)), 200)
            offset = max(int(request.query_params.get("offset", 0)), 0)
        except ValueError:
            limit, offset = 50, 0

        total = registrations.count()
        page = registrations[offset : offset + limit]

        return Response(
            {
                "count": total,
                "limit": limit,
                "offset": offset,
                "results": OrganiserRegistrationSerializer(page, many=True).data,
            }
        )

    def post(self, request, event_id):
        event = self.get_event()

        form = RegisterSerializer(data=request.data)
        form.is_valid(raise_exception=True)

        region = region_limit(request.user, event)
        if region is not None:
            outside = [
                attendee.get("full_name", "")
                for attendee in form.validated_data["attendees"]
                if getattr(attendee.get("region"), "pk", None) != region
            ]
            if outside:
                return Response(
                    {
                        "detail": (
                            "You register people from your own region only. Choose your "
                            "region for: " + ", ".join(name for name in outside if name)
                        ),
                        "code": "outside_region",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

        # An organiser may take a registration after the window closed; the
        # permission for that is the one that opens and closes registration.
        override = has_permission(request.user, "events.manage_registration", event)

        try:
            contact, registrations = register(
                event=event,
                contact_data=form.validated_data["contact"],
                attendees_data=form.validated_data["attendees"],
                acknowledge_duplicates=form.validated_data["acknowledge_duplicates"],
                source=Registration.Source.ORGANISER,
                created_by=request.user,
                request=request,
                override_window=override,
            )
        except DuplicateWarning as error:
            return _duplicate_response(error)
        except RegistrationRefused as error:
            return _refusal(error)

        record(
            "registrations.create",
            f"{request.user.get_full_name()} registered {len(registrations)} attendee(s) "
            f"for {event.name} under {contact.full_name} ({contact.phone}).",
            request=request,
            event=event,
        )
        return Response(_confirmation(contact, registrations, event), status=status.HTTP_201_CREATED)


class RegistrationCancel(APIView):
    """Cancelling one registration, by reference."""

    permission_classes = [EventPermission]
    required_permission = "registrations.cancel"

    def get_registration(self):
        if not hasattr(self, "_registration"):
            self._registration = get_object_or_404(
                Registration.objects.select_related("event", "attendee"),
                reference=self.kwargs["reference"],
            )
        return self._registration

    def get_event(self):
        return self.get_registration().event

    def post(self, request, reference):
        registration = self.get_registration()
        region = region_limit(request.user, registration.event)
        if region is not None and registration.region_id != region:
            # Not "forbidden": somebody limited to a region should not be able
            # to learn that a reference from another region exists.
            return Response(status=status.HTTP_404_NOT_FOUND)
        reason = (request.data.get("reason") or "").strip()

        if not registration.cancel(reason):
            return Response(
                {"detail": "That registration is already cancelled."},
                status=status.HTTP_409_CONFLICT,
            )

        record(
            "registrations.cancel",
            f"{request.user.get_full_name()} cancelled {registration.reference} "
            f"({registration.attendee.full_name})"
            + (f": {reason}" if reason else "."),
            request=request,
            event=registration.event,
            target=registration,
        )
        return Response(OrganiserRegistrationSerializer(registration).data)
