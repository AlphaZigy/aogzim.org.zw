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

from django.db.models import Count, Q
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
    CorrectionInSerializer,
    CorrectionSerializer,
    OrganiserRegistrationSerializer,
    RegisterSerializer,
    RegistrationSerializer,
    StatusLookupSerializer,
)
from .services import DuplicateWarning, RegistrationRefused, register


def filter_registrations(registrations, params):
    """The list's filters, shared by the screen and its downloads."""
    if value := params.get("status"):
        registrations = registrations.filter(status=value)
    if value := params.get("payment_status"):
        registrations = registrations.filter(payment_status=value)
    if value := params.get("category"):
        registrations = registrations.filter(category_id=value)
    if value := params.get("region"):
        registrations = registrations.filter(region_id=value)

    if search := (params.get("q") or "").strip():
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
    return registrations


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

        registrations = filter_registrations(registrations, request.query_params)
        registrations = registrations.annotate(correction_count=Count("corrections"))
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


class RegistrationCorrections(APIView):
    """
    A registration's correction history, and correcting it.

        GET  /registrations/<ref>/corrections/   every change, newest first
        POST /registrations/<ref>/corrections/   {field: value, ..., reason}
    """

    permission_classes = [
        method_permissions(GET="registrations.view", POST="registrations.update")
    ]

    def get_registration(self):
        if not hasattr(self, "_registration"):
            self._registration = get_object_or_404(
                Registration.objects.select_related(
                    "event", "attendee", "contact", "region", "assembly"
                ),
                reference=self.kwargs["reference"],
            )
        return self._registration

    def get_event(self):
        return self.get_registration().event

    def _outside(self, request):
        region = region_limit(request.user, self.get_event())
        return region is not None and self.get_registration().region_id != region, region

    def get(self, request, reference):
        outside, _region = self._outside(request)
        if outside:
            return Response(status=status.HTTP_404_NOT_FOUND)
        rows = self.get_registration().corrections.select_related("made_by")
        return Response(CorrectionSerializer(rows, many=True).data)

    def post(self, request, reference):
        from .corrections import CorrectionRefused, correct

        outside, region = self._outside(request)
        if outside:
            return Response(status=status.HTTP_404_NOT_FOUND)
        registration = self.get_registration()

        form = CorrectionInSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        changes = {k: v for k, v in form.validated_data.items() if k != "reason"}
        try:
            rows = correct(
                registration,
                changes,
                user=request.user,
                reason=form.validated_data["reason"],
                region_locked=region is not None,
            )
        except CorrectionRefused as error:
            body = {"detail": error.message}
            if error.field:
                body[error.field] = [error.message]
            return Response(body, status=status.HTTP_400_BAD_REQUEST)

        if rows:
            record(
                "registrations.correct",
                f"{request.user.get_full_name()} corrected {registration.reference}: "
                + "; ".join(f"{r.label} {r.before or '(empty)'} → {r.after or '(empty)'}"
                            for r in rows)
                + f". Reason: {rows[0].reason}",
                request=request,
                event=registration.event,
                target=registration,
                changes={r.field: [r.before, r.after] for r in rows} | {"reason": rows[0].reason},
            )

        registration = (
            Registration.objects.select_related(
                "attendee", "contact", "category", "region", "assembly", "created_by", "event"
            )
            .prefetch_related("field_values")
            .get(pk=registration.pk)
        )
        return Response(
            {
                "registration": OrganiserRegistrationSerializer(registration).data,
                "changed": len(rows),
                "detail": "Nothing was different, so nothing changed." if not rows
                else f"Corrected {len(rows)} detail(s). The change is on record.",
            }
        )


class RegistrationsExport(APIView):
    """
    The registrations list to take away: a spreadsheet, or a printable PDF on
    the letterhead. The same filters and the same region limit as the screen.
    """

    permission_classes = [EventPermission]
    required_permission = "reports.export"

    def get_event(self):
        if not hasattr(self, "_event"):
            self._event = get_object_or_404(Event, pk=self.kwargs["event_id"])
        return self._event

    def get(self, request, event_id):
        from common import documents

        from .exports import registrations_pdf, registrations_spreadsheet

        event = self.get_event()
        fmt = request.query_params.get("as", "xlsx")
        if fmt not in {"xlsx", "pdf"}:
            return Response({"detail": "Choose xlsx or pdf."}, status=status.HTTP_400_BAD_REQUEST)

        registrations = Registration.objects.filter(event=event).select_related(
            "attendee", "contact", "category", "region", "assembly", "created_by"
        ).prefetch_related("field_values")
        region = region_limit(request.user, event)
        if region is not None:
            registrations = registrations.filter(region_id=region)
        registrations = filter_registrations(registrations, request.query_params)
        registrations = list(
            registrations.annotate(correction_count=Count("corrections")).order_by(
                "region__name", "attendee__full_name"
            )
        )

        filters = {k: v for k, v in request.query_params.items() if v and k != "as"}
        try:
            entry = documents.record_download(
                action="reports.export",
                summary=(
                    f"{request.user.get_full_name()} downloaded the registrations list for "
                    f"{event.name} as {fmt.upper()} — {len(registrations)} people"
                    + (" from their region" if region is not None else "")
                    + "."
                ),
                request=request,
                event=event,
                changes={"document": f"registrations.{fmt}", "rows": len(registrations),
                         "filters": filters, "region": region},
            )
        except documents.NotRecorded:
            return documents.refused_unrecorded()

        reference = documents.reference_for(event, "REG", entry)
        build = registrations_pdf if fmt == "pdf" else registrations_spreadsheet
        content = build(
            registrations, event=event, entry=entry, user=request.user, reference=reference,
            filters=filters,
        )
        return documents.respond(
            content, f"{event.code or 'event'}-registrations-{entry.seq}.{fmt}", fmt
        )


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
