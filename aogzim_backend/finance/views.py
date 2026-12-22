"""
The event's books over HTTP.

Each handler checks the input, calls one function in `services`, writes the
audit line and shapes the reply. Rules live in `services`, so a refusal reads
the same whichever screen asked.

    GET  finance/meta/                         finance.view
    GET  finance/collections/                  finance.view
    POST finance/collections/                  finance.record
    POST finance/collections/<pk>/verify/      finance.approve
    POST finance/collections/<pk>/void/        finance.approve
    GET  finance/donations/                    finance.view
    POST finance/donations/                    finance.record
    POST finance/donations/<pk>/void/          finance.approve
    GET  finance/budget/                       finance.view
    POST finance/budget/                       finance.budget
    PATCH finance/budget/<pk>/                 finance.budget
    POST finance/budget/<pk>/decide/           finance.approve
    POST finance/budget/<pk>/void/             finance.budget (own, undecided) or finance.approve
    POST finance/budget/<pk>/payouts/          finance.pay
    POST finance/payouts/<pk>/void/            finance.pay
    GET  finance/summary/                      reports.financial
    GET  finance/targets/                      finance.view     (with variance)
    PUT  finance/targets/                      finance.budget   {tender, income, spend}
"""

from django.conf import settings
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response

from accounts.access import has_permission
from accounts.api import EventPermission, method_permissions
from audit.record import record
from events.views import EventScopedView

from . import services
from .models import BudgetLine, Collection, Donation, Payout, tenders
from .services import Refused

MONEY = {"max_digits": 12, "decimal_places": 2}


def refused(error):
    return Response(
        {"detail": error.message, "code": error.code}, status=status.HTTP_400_BAD_REQUEST
    )


def name(user):
    return user.get_full_name() if user else ""


def stamp(value):
    return value.isoformat() if value else None


def void_fields(record_):
    return {
        "voided": record_.is_void,
        "voided_at": stamp(record_.voided_at),
        "voided_by": name(record_.voided_by),
        "void_reason": record_.void_reason,
    }


class VoidInput(serializers.Serializer):
    reason = serializers.CharField(max_length=300)


# ---------------------------------------------------------------------- meta --


class Meta(EventScopedView):
    """The choices the forms offer, so the portal hard-codes none of them."""

    permission_classes = [EventPermission]
    required_permission = "finance.view"

    def get(self, request, event_id):
        def pairs(choices):
            return [{"value": value, "label": label} for value, label in choices]

        return Response(
            {
                "tenders": [{"value": code, "label": label} for code, label in tenders()],
                "sessions": pairs(Collection.Session.choices),
                "collection_kinds": pairs(Collection.Kind.choices),
                "donation_kinds": pairs(Donation.Kind.choices),
                "categories": pairs(BudgetLine.Category.choices),
                "payout_methods": pairs(Payout.Method.choices),
                "two_person": getattr(settings, "FINANCE_TWO_PERSON", True),
            }
        )


# --------------------------------------------------------------- collections --


def collection_out(collection):
    return {
        "id": collection.pk,
        "day": collection.day.isoformat(),
        "session": collection.session,
        "session_label": collection.get_session_display(),
        "kind": collection.kind,
        "kind_label": collection.get_kind_display(),
        "note": collection.note,
        "counted_by": collection.counted_by,
        "amounts": [
            {"tender": line.tender, "amount": str(line.amount)} for line in collection.amounts.all()
        ],
        "recorded_by": name(collection.recorded_by),
        "recorded_by_id": collection.recorded_by_id,
        "recorded_at": stamp(collection.recorded_at),
        "verified": collection.verified_at is not None,
        "verified_by": name(collection.verified_by),
        "verified_at": stamp(collection.verified_at),
        **void_fields(collection),
    }


class CollectionInput(serializers.Serializer):
    day = serializers.DateField()
    session = serializers.ChoiceField(choices=Collection.Session.choices)
    kind = serializers.ChoiceField(choices=Collection.Kind.choices)
    amounts = serializers.DictField(
        child=serializers.DecimalField(min_value=0, allow_null=True, **MONEY)
    )
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    counted_by = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    client_id = serializers.UUIDField(required=False, allow_null=True)


class Collections(EventScopedView):
    permission_classes = [method_permissions(GET="finance.view", POST="finance.record")]

    def get(self, request, event_id):
        rows = (
            Collection.objects.filter(event=self.get_event())
            .select_related("recorded_by", "verified_by", "voided_by")
            .prefetch_related("amounts")
        )
        if day := request.query_params.get("day"):
            rows = rows.filter(day=day)
        return Response([collection_out(c) for c in rows])

    def post(self, request, event_id):
        event = self.get_event()
        data = CollectionInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            collection, created = services.record_collection(event=event, user=request.user, **data.validated_data)
        except Refused as error:
            return refused(error)
        if created:
            totals = ", ".join(f"{a.tender} {a.amount}" for a in collection.amounts.all())
            record(
                "finance.collection",
                f"{name(request.user)} recorded {collection} at {event.name}: {totals}.",
                request=request,
                event=event,
                target=collection,
            )
        return Response(
            collection_out(collection),
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class CollectionAction(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "finance.approve"

    def post(self, request, event_id, pk, action):
        event = self.get_event()
        collection = get_object_or_404(Collection, pk=pk, event=event)
        try:
            if action == "verify":
                collection = services.verify_collection(collection, request.user)
                summary = f"{name(request.user)} verified {collection} at {event.name}."
            else:
                reason = VoidInput(data=request.data)
                reason.is_valid(raise_exception=True)
                collection = services.void_collection(collection, request.user, reason.validated_data["reason"])
                summary = f"{name(request.user)} voided {collection} at {event.name}: {collection.void_reason}"
        except Refused as error:
            return refused(error)
        record(f"finance.collection.{action}", summary, request=request, event=event, target=collection)
        return Response(collection_out(collection))


# ----------------------------------------------------------------- donations --


def donation_out(donation):
    return {
        "id": donation.pk,
        "receipt_no": donation.receipt_no,
        "kind": donation.kind,
        "kind_label": donation.get_kind_display(),
        "donor_name": donation.donor_name,
        "donor_phone": donation.donor_phone,
        "description": donation.description,
        "instructions": donation.instructions,
        "amount": str(donation.amount) if donation.amount is not None else None,
        "tender": donation.tender,
        "recorded_by": name(donation.recorded_by),
        "recorded_at": stamp(donation.recorded_at),
        **void_fields(donation),
    }


class DonationInput(serializers.Serializer):
    kind = serializers.ChoiceField(choices=Donation.Kind.choices)
    donor_name = serializers.CharField(max_length=150)
    donor_phone = serializers.CharField(max_length=30, required=False, allow_blank=True, default="")
    description = serializers.CharField(max_length=300)
    instructions = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    amount = serializers.DecimalField(required=False, allow_null=True, default=None, **MONEY)
    tender = serializers.CharField(max_length=8, required=False, allow_blank=True, default="")
    client_id = serializers.UUIDField(required=False, allow_null=True)


class Donations(EventScopedView):
    permission_classes = [method_permissions(GET="finance.view", POST="finance.record")]

    def get(self, request, event_id):
        rows = Donation.objects.filter(event=self.get_event()).select_related(
            "recorded_by", "voided_by"
        )
        if kind := request.query_params.get("kind"):
            rows = rows.filter(kind=kind)
        return Response([donation_out(d) for d in rows])

    def post(self, request, event_id):
        event = self.get_event()
        data = DonationInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            donation, created = services.record_donation(event=event, user=request.user, **data.validated_data)
        except Refused as error:
            return refused(error)
        if created:
            what = f"{donation.tender} {donation.amount}" if donation.amount is not None else donation.description
            record(
                "finance.donation",
                f"{name(request.user)} recorded donation {donation.receipt_no} from "
                f"{donation.donor_name} at {event.name}: {what}.",
                request=request,
                event=event,
                target=donation,
            )
        return Response(
            donation_out(donation), status=status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )


class DonationVoid(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "finance.approve"

    def post(self, request, event_id, pk):
        event = self.get_event()
        donation = get_object_or_404(Donation, pk=pk, event=event)
        reason = VoidInput(data=request.data)
        reason.is_valid(raise_exception=True)
        try:
            services.void_donation(donation, request.user, reason.validated_data["reason"])
        except Refused as error:
            return refused(error)
        record(
            "finance.donation.void",
            f"{name(request.user)} voided donation {donation.receipt_no}: {donation.void_reason}",
            request=request,
            event=event,
            target=donation,
        )
        return Response(donation_out(donation))


# -------------------------------------------------------------------- budget --


def payout_out(payout):
    return {
        "id": payout.pk,
        "amount": str(payout.amount),
        "method": payout.method,
        "method_label": payout.get_method_display(),
        "paid_to": payout.paid_to,
        "reference": payout.reference,
        "paid_on": payout.paid_on.isoformat(),
        "paid_by": name(payout.paid_by),
        "recorded_at": stamp(payout.recorded_at),
        **void_fields(payout),
    }


def line_out(line):
    payouts = list(line.payouts.all())
    paid = sum((p.amount for p in payouts if not p.is_void), start=0)
    return {
        "id": line.pk,
        "category": line.category,
        "category_label": line.get_category_display(),
        "description": line.description,
        "supplier": line.supplier,
        "quantity": str(line.quantity),
        "unit": line.unit,
        "unit_cost": str(line.unit_cost),
        "tender": line.tender,
        "amount": str(line.amount),
        "note": line.note,
        "status": line.status,
        "proposed_by": name(line.proposed_by),
        "proposed_by_id": line.proposed_by_id,
        "proposed_at": stamp(line.proposed_at),
        "decided_by": name(line.decided_by),
        "decided_at": stamp(line.decided_at),
        "decision_note": line.decision_note,
        "paid": str(paid),
        "remaining": str(line.amount - paid) if line.status == BudgetLine.Status.APPROVED else None,
        "payouts": [payout_out(p) for p in payouts],
        **void_fields(line),
    }


def lines():
    return BudgetLine.objects.select_related(
        "proposed_by", "decided_by", "voided_by"
    ).prefetch_related(
        Prefetch("payouts", queryset=Payout.objects.select_related("paid_by", "voided_by"))
    )


class LineInput(serializers.Serializer):
    category = serializers.ChoiceField(choices=BudgetLine.Category.choices)
    description = serializers.CharField(max_length=200)
    supplier = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, default=1)
    unit = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    unit_cost = serializers.DecimalField(min_value=0, **MONEY)
    tender = serializers.CharField(max_length=8)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class Budget(EventScopedView):
    permission_classes = [method_permissions(GET="finance.view", POST="finance.budget")]

    def get(self, request, event_id):
        rows = lines().filter(event=self.get_event())
        if value := request.query_params.get("status"):
            rows = rows.filter(status=value)
        if value := request.query_params.get("category"):
            rows = rows.filter(category=value)
        return Response([line_out(line) for line in rows])

    def post(self, request, event_id):
        event = self.get_event()
        data = LineInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            line = services.propose_line(event=event, user=request.user, **data.validated_data)
        except Refused as error:
            return refused(error)
        record(
            "finance.budget.propose",
            f"{name(request.user)} proposed {line} for {event.name}.",
            request=request,
            event=event,
            target=line,
        )
        return Response(line_out(lines().get(pk=line.pk)), status=status.HTTP_201_CREATED)


class BudgetLineDetail(EventScopedView):
    permission_classes = [method_permissions(PATCH="finance.budget")]

    def patch(self, request, event_id, pk):
        event = self.get_event()
        line = get_object_or_404(BudgetLine, pk=pk, event=event)
        data = LineInput(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        try:
            line, changes = services.update_line(line, data.validated_data)
        except Refused as error:
            return refused(error)
        if changes:
            record(
                "finance.budget.update",
                f"{name(request.user)} changed budget line {line.description}.",
                request=request,
                event=event,
                target=line,
                changes=changes,
            )
        return Response(line_out(lines().get(pk=line.pk)))


class DecideInput(serializers.Serializer):
    approve = serializers.BooleanField()
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class BudgetDecide(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "finance.approve"

    def post(self, request, event_id, pk):
        event = self.get_event()
        line = get_object_or_404(BudgetLine, pk=pk, event=event)
        data = DecideInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            line = services.decide_line(line, request.user, **data.validated_data)
        except Refused as error:
            return refused(error)
        verb = "approved" if line.status == BudgetLine.Status.APPROVED else "rejected"
        record(
            f"finance.budget.{verb[:-1]}",
            f"{name(request.user)} {verb} {line}"
            + (f": {line.decision_note}" if line.decision_note else "."),
            request=request,
            event=event,
            target=line,
        )
        return Response(line_out(lines().get(pk=line.pk)))


class BudgetVoid(EventScopedView):
    """
    Withdrawn by whoever proposed it while it waits, or voided by an approver
    at any time it has nothing paid against it.
    """

    permission_classes = [EventPermission]
    required_permission = "finance.budget"

    def post(self, request, event_id, pk):
        event = self.get_event()
        line = get_object_or_404(BudgetLine, pk=pk, event=event)
        own_waiting = line.proposed_by_id == request.user.pk and line.status == BudgetLine.Status.PROPOSED
        if not own_waiting and not has_permission(request.user, "finance.approve", event=event):
            return Response(
                {"detail": "Only an approver can void a line someone else proposed, or one already decided."},
                status=status.HTTP_403_FORBIDDEN,
            )
        reason = VoidInput(data=request.data)
        reason.is_valid(raise_exception=True)
        try:
            line = services.void_line(line, request.user, reason.validated_data["reason"])
        except Refused as error:
            return refused(error)
        record(
            "finance.budget.void",
            f"{name(request.user)} voided budget line {line.description}: {line.void_reason}",
            request=request,
            event=event,
            target=line,
        )
        return Response(line_out(lines().get(pk=line.pk)))


class PayoutInput(serializers.Serializer):
    amount = serializers.DecimalField(min_value=0, **MONEY)
    method = serializers.ChoiceField(choices=Payout.Method.choices)
    paid_to = serializers.CharField(max_length=150)
    paid_on = serializers.DateField()
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    client_id = serializers.UUIDField(required=False, allow_null=True)


class Payouts(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "finance.pay"

    def post(self, request, event_id, pk):
        event = self.get_event()
        line = get_object_or_404(BudgetLine, pk=pk, event=event)
        data = PayoutInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            payout, created = services.pay(line=line, user=request.user, **data.validated_data)
        except Refused as error:
            return refused(error)
        if created:
            record(
                "finance.payout",
                f"{name(request.user)} paid {payout} for {line.description} ({payout.get_method_display()}).",
                request=request,
                event=event,
                target=payout,
            )
        return Response(
            line_out(lines().get(pk=line.pk)),
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class PayoutVoid(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "finance.pay"

    def post(self, request, event_id, pk):
        event = self.get_event()
        payout = get_object_or_404(Payout.objects.select_related("line"), pk=pk, line__event=event)
        reason = VoidInput(data=request.data)
        reason.is_valid(raise_exception=True)
        try:
            services.void_payout(payout, request.user, reason.validated_data["reason"])
        except Refused as error:
            return refused(error)
        record(
            "finance.payout.void",
            f"{name(request.user)} voided the payment of {payout}: {payout.void_reason}",
            request=request,
            event=event,
            target=payout,
        )
        return Response(line_out(lines().get(pk=payout.line_id)))


# ------------------------------------------------------------------- summary --


class Summary(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "reports.financial"

    def get(self, request, event_id):
        event = self.get_event()
        return Response(
            {"event": {"id": event.pk, "name": event.name, "code": event.code}, **services.summary(event)}
        )


# ------------------------------------------------------------------- targets --


class TargetInput(serializers.Serializer):
    tender = serializers.CharField(max_length=8)
    income = serializers.DecimalField(min_value=0, **MONEY)
    spend = serializers.DecimalField(min_value=0, **MONEY)


class Targets(EventScopedView):
    """Target, projected and actual per tender; setting a tender's targets."""

    permission_classes = [method_permissions(GET="finance.view", PUT="finance.budget")]

    def get(self, request, event_id):
        return Response({"tenders": services.variance(self.get_event())})

    def put(self, request, event_id):
        event = self.get_event()
        data = TargetInput(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        try:
            target, before = services.set_target(event=event, user=request.user, **values)
        except Refused as error:
            return refused(error)
        now = (services.money(target.income), services.money(target.spend))
        if before != now:
            record(
                "finance.target",
                f"{name(request.user)} set the {target.tender} targets of {event.name}: "
                f"income {now[0]}, spending {now[1]}.",
                request=request,
                event=event,
                target=target,
                changes={"income, spending": [list(before) if before else None, list(now)]},
            )
        return Response({"tenders": services.variance(event)})

