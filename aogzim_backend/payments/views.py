"""
Paying, and recording that a payment happened.

    POST /payments/initiate/          member starts an online payment
    POST /payments/status/            member checks one, and it polls the gateway
    POST /payments/webhook/paynow/    Paynow's verified callback
    GET  /events/<id>/payments/       the organiser's list
    POST /events/<id>/payments/cash/  an organiser records cash
    POST /payments/<ref>/refund/      reverse one

Two rules run through the whole module, both from section 9.2.

**The frontend never says a payment succeeded.** Nothing here takes a status
from the browser. A payment settles from a hash-verified callback, from a
server-side poll of the gateway, or from an organiser recording cash under
their own name — and that organiser is in the audit log.

**The member endpoints are scoped by phone number.** They are unauthenticated,
because members have no account. The number is what makes "show me my payment"
mean something narrower than "show me any payment".
"""

import logging

from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from rest_framework import status as http
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.access import region_limit
from accounts.api import EventPermission, method_permissions
from common.money import as_amount
from audit.record import record
from events.models import Event
from registrations.models import Registration

from . import paynow
from .models import Payment
from .serializers import (
    CashSerializer,
    PaymentSerializer,
    ReferencesSerializer,
    TransactionSerializer,
)
from .services import (
    PaymentRefused,
    record_callback,
    record_cash,
    refresh,
    start_online_payment,
)

logger = logging.getLogger(__name__)


def _registrations_for(references, phone):
    """
    The registrations behind these references, if that number owns them.

    Every reference must belong to the same contact and that contact's number
    must be the one supplied — otherwise a caller could bundle someone else's
    registration into their own payment, or read it back in the response.
    """
    found = list(
        Registration.objects.filter(reference__in=references)
        .select_related("event", "contact", "attendee", "category")
    )
    if len(found) != len(set(references)):
        return None, "Some of those references do not exist."

    contacts = {registration.contact_id for registration in found}
    if len(contacts) != 1:
        return None, "Those registrations were made by different people."
    if found[0].contact.phone != phone:
        return None, "That phone number does not match those registrations."

    events = {registration.event_id for registration in found}
    if len(events) != 1:
        return None, "One payment cannot cover two events."

    return found, ""


class InitiatePayment(APIView):
    """Starts an online payment and hands back where to send the member."""

    authentication_classes = []
    permission_classes = []
    throttle_scope = "submit"

    def post(self, request):
        form = ReferencesSerializer(data=request.data)
        form.is_valid(raise_exception=True)

        registrations, problem = _registrations_for(
            form.validated_data["references"], form.validated_data["phone"]
        )
        if problem:
            return Response({"detail": problem}, status=http.HTTP_400_BAD_REQUEST)

        event = registrations[0].event
        contact = registrations[0].contact

        if not event.payment_required:
            return Response(
                {"detail": "This event is free — there is nothing to pay.", "code": "free"},
                status=http.HTTP_409_CONFLICT,
            )
        if not paynow.is_configured():
            return Response(
                {
                    "detail": (
                        "Online payment is not set up yet. Contact the organisers to "
                        "arrange payment."
                    ),
                    "code": "gateway_unavailable",
                },
                status=http.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            payment, redirect_to = start_online_payment(
                event=event, contact=contact, registrations=registrations
            )
        except PaymentRefused as error:
            return Response(
                {"detail": error.message, "code": error.code}, status=http.HTTP_409_CONFLICT
            )
        except paynow.PaynowError as error:
            logger.exception("Paynow refused to start a payment")
            return Response(
                {"detail": str(error), "code": "gateway_error"},
                status=http.HTTP_502_BAD_GATEWAY,
            )

        record(
            "payments.view",
            f"{contact.full_name} started an online payment of "
            f"{payment.currency} {payment.amount} for {event.name} ({payment.reference}).",
            request=request,
            event=event,
            target=payment,
        )
        return Response(
            {
                "payment": PaymentSerializer(payment).data,
                "redirect_url": redirect_to,
            },
            status=http.HTTP_201_CREATED,
        )


class PaymentStatus(APIView):
    """
    What became of a payment.

    Polls the gateway before answering when the payment is still pending —
    this is the endpoint the return page calls, and the member arriving back
    from Paynow is usually ahead of the callback.
    """

    authentication_classes = []
    permission_classes = []
    throttle_scope = "lookup"

    def post(self, request):
        reference = (request.data.get("reference") or "").strip()
        phone = (request.data.get("phone") or "").strip()

        from common.phone import try_normalise

        payment = get_object_or_404(
            Payment.objects.select_related("contact", "event").prefetch_related(
                "items__registration__attendee", "items__registration__category"
            ),
            reference=reference,
        )
        if payment.contact.phone != try_normalise(phone):
            # Deliberately the same 404 as an unknown reference: distinguishing
            # them would confirm that a reference exists to anyone guessing.
            return Response({"detail": "Not found."}, status=http.HTTP_404_NOT_FOUND)

        if payment.status == Payment.Status.PENDING:
            refresh(payment)
            payment.refresh_from_db()

        return Response(PaymentSerializer(payment).data)


class PaynowWebhook(APIView):
    """
    Paynow's result URL.

    Public by necessity and verified by hash. An unverified callback is stored
    and ignored rather than acted on — section 9.2: the backend confirms only
    after independently verifying.

    Always answers 200. A gateway that gets an error retries, and a retry of a
    message we have deliberately rejected is noise; the transaction log is
    where a rejected callback is looked at.
    """

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        data = {name.lower(): value for name, value in request.data.items()}
        valid = paynow.verify(data)

        payment, applied = record_callback(data, signature_valid=valid)

        if payment and applied:
            record(
                "payments.verify",
                f"Paynow reported {data.get('status')} for {payment.reference} "
                f"({payment.currency} {payment.amount}).",
                request=request,
                event=payment.event,
                target=payment,
            )
        return Response({"received": True})


# -------------------------------------------------------------- organiser --


class EventPayments(APIView):
    """The payments for one event, and recording cash against registrations."""

    permission_classes = [
        method_permissions(GET="payments.view", POST="payments.record_cash")
    ]

    def get_event(self):
        if not hasattr(self, "_event"):
            self._event = get_object_or_404(Event, pk=self.kwargs["event_id"])
        return self._event

    def get(self, request, event_id):
        event = self.get_event()
        payments = (
            Payment.objects.filter(event=event)
            .select_related("contact", "recorded_by")
            .prefetch_related("items__registration__attendee", "items__registration__category")
        )
        region = region_limit(request.user, event)
        if region is not None:
            payments = payments.filter(items__registration__region_id=region).distinct()

        if value := request.query_params.get("status"):
            payments = payments.filter(status=value)
        if value := request.query_params.get("method"):
            payments = payments.filter(method=value)
        if search := (request.query_params.get("q") or "").strip():
            from common.phone import try_normalise

            payments = payments.filter(
                Q(reference__icontains=search)
                | Q(contact__full_name__icontains=search)
                | Q(contact__phone=try_normalise(search))
            )

        payments = payments.order_by("-created_at")

        try:
            limit = min(int(request.query_params.get("limit", 50)), 200)
            offset = max(int(request.query_params.get("offset", 0)), 0)
        except ValueError:
            limit, offset = 50, 0

        total = payments.count()
        settled = (
            payments.filter(status=Payment.Status.PAID).aggregate(total=Sum("amount"))["total"]
            or 0
        )
        collected = as_amount(settled)

        return Response(
            {
                "count": total,
                "limit": limit,
                "offset": offset,
                "collected": collected,
                "currency": event.currency,
                "results": PaymentSerializer(payments[offset : offset + limit], many=True).data,
            }
        )

    def post(self, request, event_id):
        """Section 9.3 — the organiser who takes the cash is the one recorded."""
        event = self.get_event()

        form = CashSerializer(data=request.data)
        form.is_valid(raise_exception=True)

        registrations = list(
            Registration.objects.filter(
                reference__in=form.validated_data["references"], event=event
            ).select_related("contact", "attendee", "category")
        )
        region = region_limit(request.user, event)
        if region is not None:
            # Somebody limited to a region takes cash from their own people
            # only. One reference from elsewhere refuses the whole payment —
            # recording the rest would take a different amount from the one
            # the organiser is holding — and the message is the same as for a
            # reference that does not exist, so it confirms nothing.
            if any(r.region_id != region for r in registrations):
                registrations = []
        if not registrations:
            return Response(
                {"detail": "None of those references belong to this event."},
                status=http.HTTP_400_BAD_REQUEST,
            )

        contacts = {registration.contact_id for registration in registrations}
        if len(contacts) != 1:
            return Response(
                {
                    "detail": (
                        "Those registrations belong to different people. Record one "
                        "payment per person, so the receipts reconcile."
                    )
                },
                status=http.HTTP_400_BAD_REQUEST,
            )

        try:
            payment = record_cash(
                event=event,
                contact=registrations[0].contact,
                registrations=registrations,
                organiser=request.user,
                note=form.validated_data["note"],
                request=request,
            )
        except PaymentRefused as error:
            return Response(
                {"detail": error.message, "code": error.code}, status=http.HTTP_409_CONFLICT
            )

        record(
            "payments.record_cash",
            f"{request.user.get_full_name()} received {payment.currency} {payment.amount} "
            f"in cash from {payment.contact.full_name} ({payment.contact.phone}) for "
            f"{event.name} — {payment.items.count()} registration(s), {payment.reference}.",
            request=request,
            event=event,
            target=payment,
        )
        return Response(PaymentSerializer(payment).data, status=http.HTTP_201_CREATED)


class PaymentDetail(APIView):
    """One payment and every gateway message about it."""

    permission_classes = [EventPermission]
    required_permission = "payments.view"

    def get_payment(self):
        if not hasattr(self, "_payment"):
            self._payment = get_object_or_404(
                Payment.objects.select_related("event", "contact"),
                reference=self.kwargs["reference"],
            )
        return self._payment

    def get_event(self):
        return self.get_payment().event

    def get(self, request, reference):
        payment = self.get_payment()
        return Response(
            {
                **PaymentSerializer(payment).data,
                "transactions": TransactionSerializer(
                    payment.transactions.all(), many=True
                ).data,
            }
        )


class RefreshPayment(PaymentDetail):
    """Asks the gateway again, for a payment nobody is sure about."""

    required_permission = "payments.verify"

    def post(self, request, reference):
        payment = self.get_payment()
        before = payment.status
        refresh(payment)
        payment.refresh_from_db()

        if payment.status != before:
            record(
                "payments.verify",
                f"{request.user.get_full_name()} re-checked {payment.reference} with the "
                f"gateway: {before} -> {payment.status}.",
                request=request,
                event=payment.event,
                target=payment,
            )
        return Response(PaymentSerializer(payment).data)


class RefundPayment(PaymentDetail):
    """
    Marks a payment refunded.

    It records that money went back; it does not send it. Reversing a Paynow
    transaction is done in Paynow, and a button here that appeared to do it
    would be worse than no button.
    """

    required_permission = "payments.refund"

    def post(self, request, reference):
        payment = self.get_payment()
        reason = (request.data.get("reason") or "").strip()

        if not payment.refund(reason):
            return Response(
                {"detail": "Only a paid payment can be refunded."},
                status=http.HTTP_409_CONFLICT,
            )

        record(
            "payments.refund",
            f"{request.user.get_full_name()} recorded a refund of {payment.currency} "
            f"{payment.amount} to {payment.contact.full_name} ({payment.reference})"
            + (f": {reason}" if reason else "."),
            request=request,
            event=payment.event,
            target=payment,
        )
        return Response(PaymentSerializer(payment).data)
