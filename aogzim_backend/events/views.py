"""
Event management (Phase 2) and the public event listing.

Every organiser endpoint declares the permission it needs and, where the
resource belongs to one event, resolves that event through `get_event()` — the
DRF classes in `accounts/api.py` refuse a view that does neither. That is the
mechanism behind `Access = Role Permission AND Event Assignment`: it is not
something each handler has to remember.

Every mutation writes an audit entry. Section 11.3 wants entries a treasurer
can read, so they are written as sentences with the values in them, not as
"Event 7 updated".
"""

from django.db.models import ProtectedError, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.access import visible_events
from accounts.api import EventPermission, HasPermission, method_permissions
from audit.record import diff, record

from .models import CustomField, Event, EventCategory, EventUserAssignment, PricingPeriod
from .serializers import (
    CustomFieldSerializer,
    EventCategorySerializer,
    EventListSerializer,
    EventSerializer,
    PriceGridSerializer,
    PricingPeriodSerializer,
    PublicEventDetailSerializer,
    PublicEventSerializer,
)

# The event fields worth recording a before-and-after for. Not every field:
# a diff of the description is noise, and the audit log is read by people.
AUDITED = [
    "name",
    "code",
    "venue",
    "starts_on",
    "ends_on",
    "capacity",
    "payment_required",
    "currency",
    "registration_opens_at",
    "registration_closes_at",
    "ignore_registration_window",
]


class EventScopedView(APIView):
    """
    Base for anything that belongs to one event.

    `get_event()` is called by the permission class before the handler runs,
    so by the time `post` or `patch` executes the caller is known to be
    allowed on this event specifically.
    """

    def get_event(self):
        if not hasattr(self, "_event"):
            self._event = get_object_or_404(Event, pk=self.kwargs["event_id"])
        return self._event


# ----------------------------------------------------------------- public ----


class PublicEventList(APIView):
    """
    Events a member may see: active, in date order, soonest first.

    Unauthenticated, so it is throttled and carries only the public
    serializer's fields.
    """

    authentication_classes = []
    permission_classes = []
    throttle_scope = "lookup"

    def get(self, request):
        events = (
            Event.objects.filter(is_active=True).select_related("ministry")
            .prefetch_related("pricing_periods__prices")
            .order_by("starts_on", "name")
        )
        return Response(PublicEventSerializer(events, many=True).data)


class PublicEventDetail(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_scope = "lookup"

    def get(self, request, slug):
        event = get_object_or_404(
            Event.objects.filter(is_active=True).prefetch_related(
                "categories", "pricing_periods__prices", "custom_fields__options"
            ),
            slug=slug,
        )
        return Response(PublicEventDetailSerializer(event).data)


# -------------------------------------------------------------- organiser ----


class EventList(APIView):
    """
    The events this organiser may work on, and creating a new one.

    The list is narrowed by `visible_events` rather than refused one event at
    a time: an officer assigned to two events should simply not see the third,
    not be told "forbidden" when they click it.
    """

    permission_classes = [method_permissions(GET="events.view", POST="events.create")]

    # `method_permissions` is event-scoped, and these two are not about one
    # event, so there is no event to resolve.
    def get_event(self):
        return None

    def get(self, request):
        events = visible_events(request.user, Event.objects.select_related("ministry"))

        if request.query_params.get("active") == "true":
            events = events.filter(is_active=True)
        search = (request.query_params.get("q") or "").strip()
        if search:
            events = events.filter(
                Q(name__icontains=search) | Q(code__icontains=search)
            )

        return Response(EventListSerializer(events, many=True).data)

    def post(self, request):
        form = EventSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        event = form.save(created_by=request.user)

        record(
            "events.create",
            f"{request.user.get_full_name()} created {event.name} ({event.code}).",
            request=request,
            event=event,
            target=event,
        )
        return Response(EventSerializer(event).data, status=status.HTTP_201_CREATED)


class EventDetail(EventScopedView):
    permission_classes = [
        method_permissions(
            GET="events.view", PATCH="events.update", DELETE="events.delete"
        )
    ]

    def get(self, request, event_id):
        return Response(EventSerializer(self.get_event()).data)

    def patch(self, request, event_id):
        event = self.get_event()
        before = {field: getattr(event, field) for field in AUDITED}

        form = EventSerializer(event, data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        event = form.save()

        after = {field: getattr(event, field) for field in AUDITED}
        changes = diff(before, after, AUDITED)
        if changes:
            record(
                "events.update",
                f"{request.user.get_full_name()} edited {event.name}: "
                + ", ".join(f"{name} {old} -> {new}" for name, (old, new) in changes.items()),
                request=request,
                event=event,
                target=event,
                changes=changes,
            )
        return Response(EventSerializer(event).data)

    def delete(self, request, event_id):
        event = self.get_event()
        name, code = event.name, event.code
        try:
            event.delete()
        except ProtectedError:
            # Registrations point at the event with PROTECT, so this is the
            # database refusing to orphan people's records. Archiving is what
            # the administrator actually wants.
            return Response(
                {
                    "detail": (
                        f"{name} has registrations and cannot be deleted. Archive it "
                        "instead — it stays in the reports and disappears from the site."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

        record(
            "events.delete",
            f"{request.user.get_full_name()} deleted {name} ({code}).",
            request=request,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class EventState(EventScopedView):
    """
    The two switches, section 5.2.

    They carry different permissions as well as different meanings: opening
    registration is a day-to-day act a Registration Officer's supervisor might
    hold, archiving an event is not. So the class-level gate is only "may reach
    this event", and each switch is checked against its own permission below.
    """

    permission_classes = [EventPermission]
    required_permission = "events.view"

    NEEDED = {
        "is_active": ("events.activate", "archiving and reactivating events"),
        "registration_open": (
            "events.manage_registration",
            "opening and closing registration",
        ),
    }

    def post(self, request, event_id):
        from accounts.access import has_permission

        event = self.get_event()
        changed = []

        for field, (permission, description) in self.NEEDED.items():
            if field not in request.data:
                continue
            if not has_permission(request.user, permission, event):
                return Response(
                    {"detail": f"Your role does not include {description}."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            wanted = bool(request.data[field])
            if wanted == getattr(event, field):
                continue
            setattr(event, field, wanted)

            if field == "is_active":
                changed.append("made active" if wanted else "archived")
            else:
                changed.append("registration opened" if wanted else "registration closed")

        if not changed:
            return Response(EventSerializer(event).data)

        event.save(update_fields=["is_active", "registration_open", "updated_at"])
        record(
            "events.activate",
            f"{request.user.get_full_name()} {' and '.join(changed)} for {event.name}.",
            request=request,
            event=event,
            target=event,
        )
        return Response(EventSerializer(event).data)


# --------------------------------------------------------------- my work ----


class Books(EventScopedView):
    """
    GET   books/          whether the books are closed, and if not, what still
                          stands in the way                      finance.view
    POST  books/close/    {note}                                 finance.close
    POST  books/reopen/   {reason}         the system administrator only
    """

    permission_classes = [EventPermission]
    required_permission = "finance.view"

    def get(self, request, event_id):
        from .books import state

        return Response(state(self.get_event()))


class BooksAction(EventScopedView):
    permission_classes = [EventPermission]

    def get_permissions(self):
        # Reopening is checked inside (superuser only); closing is the treasurer's.
        self.required_permission = "finance.close" if self.kwargs.get("action") == "close" else "finance.view"
        return super().get_permissions()

    def post(self, request, event_id, action):
        from .books import BooksRefused, close, reopen, state

        if action not in {"close", "reopen"}:
            return Response(status=status.HTTP_404_NOT_FOUND)
        event = self.get_event()
        try:
            if action == "close":
                event = close(event, request.user, str(request.data.get("note", ""))[:300], request=request)
            else:
                event = reopen(event, request.user, str(request.data.get("reason", ""))[:300], request=request)
        except BooksRefused as error:
            code = status.HTTP_403_FORBIDDEN if error.code == "forbidden" else status.HTTP_409_CONFLICT
            return Response({"detail": error.message, "code": error.code}, status=code)
        return Response(state(event))


class EventReview(EventScopedView):
    """
    The words beside the numbers in the close-out report. The money notes are
    the treasurer's and the budget planners' (finance.budget); what went well,
    the lessons and the recommendations are the events team's (events.update).
    """

    permission_classes = [method_permissions(GET="events.view", PATCH="events.view")]

    def get(self, request, event_id):
        from .models import Review

        review = Review.objects.filter(event=self.get_event()).select_related("updated_by").first()
        return Response(review_out(review, request.user, self.get_event()))

    def patch(self, request, event_id):
        from accounts.access import has_permission

        from .models import Review

        event = self.get_event()
        allowed = []
        if has_permission(request.user, "finance.budget", event):
            allowed += Review.MONEY_NOTES
        if has_permission(request.user, "events.update", event):
            allowed += Review.TEAM_NOTES
        asked = [key for key in request.data if key in Review.MONEY_NOTES + Review.TEAM_NOTES]
        refused = [key for key in asked if key not in allowed]
        if refused:
            return Response(
                {"detail": "Your role does not include writing those notes.", "fields": refused},
                status=status.HTTP_403_FORBIDDEN,
            )
        review, _ = Review.objects.get_or_create(event=event)
        changes = {}
        for key in asked:
            value = str(request.data.get(key) or "").strip()[:5000]
            if getattr(review, key) != value:
                changes[key] = [getattr(review, key), value]
                setattr(review, key, value)
        if changes:
            review.updated_by = request.user
            review.save()
            record(
                "events.review",
                f"{request.user.get_full_name()} wrote the review notes of {event.name}.",
                request=request,
                event=event,
                changes=changes,
            )
        return Response(review_out(review, request.user, event))


def review_out(review, user, event):
    from accounts.access import has_permission

    from .models import Review

    data = {key: getattr(review, key) if review else "" for key in Review.MONEY_NOTES + Review.TEAM_NOTES}
    data["updated_by"] = review.updated_by.get_full_name() if review and review.updated_by_id else ""
    data["updated_at"] = review.updated_at.isoformat() if review else None
    data["can_money"] = has_permission(user, "finance.budget", event)
    data["can_team"] = has_permission(user, "events.update", event)
    return data


class Closeout(EventScopedView):
    """The close-out report on the letterhead: ?as=pdf."""

    permission_classes = [EventPermission]
    required_permission = "reports.financial"

    def get(self, request, event_id):
        from common import documents

        from .closeout import closeout_report

        event = self.get_event()
        try:
            entry = documents.record_download(
                action="reports.closeout",
                summary=f"{request.user.get_full_name()} produced the close-out report for {event.name}.",
                request=request,
                event=event,
                changes={"document": "closeout.pdf", "books_closed": bool(event.books_closed_at)},
            )
        except documents.NotRecorded:
            return documents.refused_unrecorded()
        reference = documents.reference_for(event, "CO", entry)
        content = closeout_report(event, entry=entry, user=request.user, reference=reference)
        return documents.respond(content, f"{event.code or 'event'}-close-out-{entry.seq}.pdf", "pdf")


class MyWork(APIView):
    """
    The home screen: for each current event this person works on, what is
    waiting for them. Capped, because a home screen is not a report.
    """

    def get_permissions(self):
        from rest_framework.permissions import IsAuthenticated

        return [IsAuthenticated()]

    def get(self, request):
        from .work import current_events, work_for

        events = current_events(request.user, Event.objects.all())[:12]
        return Response({"events": [work_for(request.user, event) for event in events]})


class EventWork(EventScopedView):
    """One event's home page: its state, and this person's part in it."""

    permission_classes = [EventPermission]
    required_permission = "events.view"

    def get(self, request, event_id):
        from .work import work_for

        return Response(work_for(request.user, self.get_event()))


# ------------------------------------------------------------- categories ----


class CategoryList(EventScopedView):
    permission_classes = [method_permissions(GET="events.view", POST="events.update")]

    def get(self, request, event_id):
        categories = self.get_event().categories.all()
        return Response(EventCategorySerializer(categories, many=True).data)

    def post(self, request, event_id):
        event = self.get_event()
        form = EventCategorySerializer(data=request.data, context={"event": event})
        form.is_valid(raise_exception=True)
        category = form.save(event=event)

        record(
            "events.update",
            f"{request.user.get_full_name()} added the {category.name} category to {event.name}.",
            request=request,
            event=event,
            target=category,
        )
        return Response(EventCategorySerializer(category).data, status=status.HTTP_201_CREATED)


class CategoryDetail(EventScopedView):
    permission_classes = [method_permissions(PATCH="events.update", DELETE="events.update")]

    def get_object(self):
        return get_object_or_404(
            EventCategory, pk=self.kwargs["pk"], event=self.get_event()
        )

    def patch(self, request, event_id, pk):
        category = self.get_object()
        form = EventCategorySerializer(
            category, data=request.data, partial=True, context={"event": category.event}
        )
        form.is_valid(raise_exception=True)
        category = form.save()

        record(
            "events.update",
            f"{request.user.get_full_name()} edited the {category.name} category "
            f"on {category.event.name}.",
            request=request,
            event=category.event,
            target=category,
        )
        return Response(EventCategorySerializer(category).data)

    def delete(self, request, event_id, pk):
        category = self.get_object()
        name, event = category.name, category.event
        try:
            category.delete()
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        f"People are registered as {name}, so it cannot be deleted. "
                        "Switch it off instead — it disappears from the form and their "
                        "registrations keep their category."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

        record(
            "events.update",
            f"{request.user.get_full_name()} removed the {name} category from {event.name}.",
            request=request,
            event=event,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- pricing ----


class PricingPeriodList(EventScopedView):
    permission_classes = [method_permissions(GET="pricing.view", POST="pricing.manage")]

    def get(self, request, event_id):
        periods = self.get_event().pricing_periods.prefetch_related("prices__category")
        return Response(PricingPeriodSerializer(periods, many=True).data)

    def post(self, request, event_id):
        event = self.get_event()
        form = PricingPeriodSerializer(data=request.data, context={"event": event})
        form.is_valid(raise_exception=True)
        period = form.save(event=event)

        record(
            "pricing.manage",
            f"{request.user.get_full_name()} added the {period.name} pricing period "
            f"to {event.name} ({period.starts_on:%d %b} to {period.ends_on:%d %b %Y}).",
            request=request,
            event=event,
            target=period,
        )
        return Response(PricingPeriodSerializer(period).data, status=status.HTTP_201_CREATED)


class PricingPeriodDetail(EventScopedView):
    permission_classes = [method_permissions(PATCH="pricing.manage", DELETE="pricing.manage")]

    def get_object(self):
        return get_object_or_404(
            PricingPeriod, pk=self.kwargs["pk"], event=self.get_event()
        )

    def patch(self, request, event_id, pk):
        period = self.get_object()
        form = PricingPeriodSerializer(
            period, data=request.data, partial=True, context={"event": period.event}
        )
        form.is_valid(raise_exception=True)
        period = form.save()

        record(
            "pricing.manage",
            f"{request.user.get_full_name()} changed the {period.name} pricing period "
            f"on {period.event.name}.",
            request=request,
            event=period.event,
            target=period,
        )
        return Response(PricingPeriodSerializer(period).data)

    def delete(self, request, event_id, pk):
        period = self.get_object()
        name, event = period.name, period.event

        # Registrations record which period priced them, with SET_NULL — so
        # deleting a period loses that link for reconciliation. Worth saying.
        priced = period.registrations.count()
        period.delete()

        note = f" {priced} registration(s) lose their pricing-period link." if priced else ""
        record(
            "pricing.manage",
            f"{request.user.get_full_name()} deleted the {name} pricing period "
            f"from {event.name}.{note}",
            request=request,
            event=event,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PriceGrid(EventScopedView):
    """
    The whole categories-by-periods matrix, read and written in one request.

    Saving cell by cell would leave a half-priced event whenever a connection
    drops, and a half-priced event is one that refuses registrations for the
    categories that did not save.
    """

    permission_classes = [method_permissions(GET="pricing.view", PUT="pricing.manage")]

    def get(self, request, event_id):
        event = self.get_event()
        return Response(
            {
                "currency": event.currency,
                "payment_required": event.payment_required,
                "categories": EventCategorySerializer(
                    event.categories.filter(is_active=True), many=True
                ).data,
                "periods": PricingPeriodSerializer(
                    event.pricing_periods.prefetch_related("prices"), many=True
                ).data,
            }
        )

    def put(self, request, event_id):
        event = self.get_event()
        form = PriceGridSerializer(data=request.data, context={"event": event})
        form.is_valid(raise_exception=True)
        changes = form.save()

        if changes:
            record(
                "pricing.manage",
                f"{request.user.get_full_name()} changed {event.name} pricing: "
                + ", ".join(
                    f"{label} {old if old is not None else 'none'} -> "
                    f"{new if new is not None else 'none'}"
                    for label, (old, new) in changes.items()
                ),
                request=request,
                event=event,
                target=event,
                changes=changes,
            )
        return self.get(request, event_id)


# ----------------------------------------------------------- custom fields ----


class CustomFieldList(EventScopedView):
    permission_classes = [method_permissions(GET="fields.view", POST="fields.manage")]

    def get(self, request, event_id):
        fields = self.get_event().custom_fields.prefetch_related("options")
        return Response(CustomFieldSerializer(fields, many=True).data)

    def post(self, request, event_id):
        event = self.get_event()
        form = CustomFieldSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        field = form.save(event=event)

        record(
            "fields.manage",
            f"{request.user.get_full_name()} added the “{field.label}” question "
            f"to {event.name}.",
            request=request,
            event=event,
            target=field,
        )
        return Response(CustomFieldSerializer(field).data, status=status.HTTP_201_CREATED)


class CustomFieldDetail(EventScopedView):
    permission_classes = [method_permissions(PATCH="fields.manage", DELETE="fields.manage")]

    def get_object(self):
        return get_object_or_404(CustomField, pk=self.kwargs["pk"], event=self.get_event())

    def patch(self, request, event_id, pk):
        field = self.get_object()
        form = CustomFieldSerializer(field, data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        field = form.save()

        record(
            "fields.manage",
            f"{request.user.get_full_name()} edited the “{field.label}” question "
            f"on {field.event.name}.",
            request=request,
            event=field.event,
            target=field,
        )
        return Response(CustomFieldSerializer(field).data)

    def delete(self, request, event_id, pk):
        field = self.get_object()
        label, event = field.label, field.event
        answers = field.values.count()

        if answers:
            # The answers would survive — they carry their own key and label —
            # but the question would be gone from the form builder with no way
            # back. Switching it off is what "stop asking this" means.
            return Response(
                {
                    "detail": (
                        f"“{label}” has {answers} answer(s). Switch it off instead of "
                        "deleting it — it disappears from the form and the answers "
                        "already collected stay in the reports."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

        field.delete()
        record(
            "fields.manage",
            f"{request.user.get_full_name()} removed the “{label}” question from {event.name}.",
            request=request,
            event=event,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ audit ----


class EventAuditLog(EventScopedView):
    """The last hundred things that happened to this event."""

    permission_classes = [EventPermission]
    required_permission = "audit.view"

    def get(self, request, event_id):
        from audit.models import AuditLog

        entries = AuditLog.objects.filter(event=self.get_event())[:100]
        return Response(
            [
                {
                    "at": entry.created_at,
                    "actor": entry.actor_label,
                    "action": entry.action,
                    "summary": entry.summary,
                }
                for entry in entries
            ]
        )


class Overview(APIView):
    """
    The whole year, across every event this person may see.

    Not event-scoped: it is the screen somebody lands on, and it answers "what
    is happening" before they have chosen an event. The events it counts are
    narrowed by `visible_events`, so an officer assigned to two of them sees a
    dashboard about those two.
    """

    permission_classes = [HasPermission]
    required_permission = "reports.view"

    def get_event(self):
        return None

    def get(self, request):
        from accounts.access import has_permission, region_limit

        from .overview import compile_for

        try:
            year = int(request.query_params.get("year", timezone.localdate().year))
        except ValueError:
            year = timezone.localdate().year

        visible = list(visible_events(request.user, Event.objects.all()))

        # National totals only. An event this person sees through one region
        # is left out here — its regional figures are on that event's own
        # dashboard — so the overview never shows them a national number.
        whole = [event for event in visible if region_limit(request.user, event) is None]

        events = Event.objects.filter(pk__in=[e.pk for e in whole]).prefetch_related(
            "categories", "pricing_periods__prices"
        )

        return Response(
            compile_for(
                events,
                year=year,
                # Money only for somebody who may see it on *every* event
                # counted. A treasurer of one event who is on the desk at
                # another would otherwise get the other's income in the total.
                include_finance=bool(whole)
                and all(
                    has_permission(request.user, "reports.financial", event) for event in whole
                ),
            )
        )


class EventStatistics(EventScopedView):
    """
    Everything the event dashboard draws.

    One request rather than eight, because a dashboard that fires eight
    requests over a venue's connection paints in eight stages, and because
    two endpoints computing the same total is how two screens end up
    disagreeing about it.

    The financial block is included only for a caller who holds
    `reports.financial`. Section 16.1 asks what happens when an organiser may
    register but not see finances; the answer has to be that the numbers are
    never sent, not that React hides them.
    """

    permission_classes = [EventPermission]
    required_permission = "reports.view"

    def get(self, request, event_id):
        from accounts.access import has_permission, region_limit

        from .statistics import compile_for

        event = self.get_event()
        try:
            days = min(max(int(request.query_params.get("days", 30)), 7), 180)
        except ValueError:
            days = 30

        return Response(
            compile_for(
                event,
                include_finance=has_permission(request.user, "reports.financial", event),
                days=days,
                region=region_limit(request.user, event),
            )
        )


class EventOrganisers(EventScopedView):
    """
    Who staffs this event.

    Assigning somebody is an event-administration act — the other half of
    "Access = Role Permission AND Event Assignment" — so it is gated on
    `events.update` rather than on user management. An Event Administrator
    runs their own event, including who works on it.
    """

    permission_classes = [
        method_permissions(GET="events.view", POST="events.update", DELETE="events.update")
    ]

    def get(self, request, event_id):
        event = self.get_event()
        return Response(
            [
                {
                    "id": assignment.user_id,
                    "full_name": assignment.user.full_name,
                    "email": assignment.user.email,
                    "is_active": assignment.user.is_active,
                    "roles": [
                        entry.role.name
                        for entry in assignment.user.user_roles.select_related("role")
                    ],
                    "event_role": (
                        {
                            "id": assignment.role_id,
                            "slug": assignment.role.slug,
                            "name": assignment.role.name,
                            "region_scoped": assignment.role.region_scoped,
                        }
                        if assignment.role
                        else None
                    ),
                    "region": assignment.user.region.name if assignment.user.region else "",
                    "ministry": (
                        assignment.user.ministry.name if assignment.user.ministry else ""
                    ),
                    "assigned_by": (
                        assignment.assigned_by.full_name if assignment.assigned_by else ""
                    ),
                    "assigned_at": assignment.created_at,
                }
                for assignment in event.assignments.select_related(
                    "user", "user__region", "user__ministry", "assigned_by", "role"
                )
                .prefetch_related("user__user_roles__role")
                .order_by("user__full_name")
            ]
        )

    def post(self, request, event_id):
        from accounts.access import forget
        from accounts.models import User

        event = self.get_event()
        person = get_object_or_404(User, pk=request.data.get("user"))

        if not person.is_active:
            return Response(
                {"detail": f"{person.full_name}'s account is disabled."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        role, problem = self.resolve_role(request, event, person)
        if problem:
            return Response({"detail": problem}, status=status.HTTP_400_BAD_REQUEST)

        assignment, created = EventUserAssignment.objects.get_or_create(
            event=event, user=person, defaults={"assigned_by": request.user, "role": role}
        )
        previous = None if created else assignment.role
        if not created and assignment.role_id != getattr(role, "pk", None):
            assignment.role = role
            assignment.save(update_fields=["role"])
        forget(person)

        role_name = role.name if role else "their own roles"
        if created:
            record(
                "events.update",
                f"{request.user.get_full_name()} assigned {person.full_name} to "
                f"{event.name} as {role_name}.",
                request=request,
                event=event,
                target=person,
            )
        elif previous != role:
            record(
                "events.update",
                f"{request.user.get_full_name()} changed {person.full_name}'s role on "
                f"{event.name} to {role_name}.",
                request=request,
                event=event,
                target=person,
                changes={"role": [previous.name if previous else None, role_name]},
            )
        return Response(self.get(request, event_id).data, status=status.HTTP_201_CREATED)

    @staticmethod
    def resolve_role(request, event, person):
        """The event role to give `person`, or a reason to refuse."""
        from accounts.access import cannot_grant
        from accounts.models import Role

        role_id = request.data.get("role")
        if not role_id:
            if person.user_roles.exists() or person.is_superuser:
                return None, None
            # Assigning somebody with no role gives them nothing, and reads as
            # a system that did not work rather than a step that was missed.
            return None, (
                f"{person.full_name} holds no role of their own. Choose what they will "
                "do on this event — without a role the assignment grants nothing."
            )

        role = Role.objects.filter(pk=role_id).prefetch_related("permissions").first()
        problem = cannot_grant(request.user, role, event)
        if problem:
            return None, problem
        if role.region_scoped and not person.region_id:
            return None, (
                f"{role.name} works with one region's people, and {person.full_name} "
                "has no region yet. Set their region on People first."
            )
        return role, None

    def delete(self, request, event_id):
        from accounts.access import forget
        from accounts.models import User

        event = self.get_event()
        person = get_object_or_404(User, pk=request.query_params.get("user"))

        removed, _ = EventUserAssignment.objects.filter(event=event, user=person).delete()
        forget(person)

        if removed:
            record(
                "events.update",
                f"{request.user.get_full_name()} removed {person.full_name} "
                f"from {event.name}.",
                request=request,
                event=event,
                target=person,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class TeamRoles(EventScopedView):
    """
    The event roles the caller may give on this event.

    Only the ones they could actually grant — so the Team tab never offers a
    choice the server would then refuse. The rule itself is
    `access.cannot_grant`, the same one the assignment checks.
    """

    permission_classes = [EventPermission]
    required_permission = "events.update"

    def get(self, request, event_id):
        from accounts.access import cannot_grant
        from accounts.models import Role

        event = self.get_event()
        roles = Role.objects.filter(kind=Role.EVENT).prefetch_related("permissions")
        return Response(
            [
                {
                    "id": role.pk,
                    "slug": role.slug,
                    "name": role.name,
                    "description": role.description,
                    "region_scoped": role.region_scoped,
                }
                for role in roles
                if cannot_grant(request.user, role, event) is None
            ]
        )


class MyPermissions(EventScopedView):
    """
    What the signed-in user may do on this one event.

    The portal asks once when an event screen opens, so the buttons it draws
    match what the server will accept. It is a convenience for the interface
    and carries no authority — every endpoint re-checks.
    """

    permission_classes = [EventPermission]
    required_permission = "events.view"

    def get(self, request, event_id):
        from accounts.access import permission_map

        return Response(permission_map(request.user, self.get_event()))
