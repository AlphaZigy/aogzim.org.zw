from django.conf import settings
from django.db.models import Count
from rest_framework import generics

from common.background import defer
from common.notify import notify_staff

from .invites import invite
from .models import Correction, Hymn, TesterSignup
from .serializers import (
    CorrectionSerializer,
    HymnDetailSerializer,
    HymnListSerializer,
    TesterSignupSerializer,
)


class TesterSignupCreate(generics.CreateAPIView):
    queryset = TesterSignup.objects.all()
    serializer_class = TesterSignupSerializer
    throttle_scope = "submit"

    def perform_create(self, serializer):
        signup = serializer.save()
        signup.record_request(self.request)
        signup.save(update_fields=["submitted_ip", "user_agent"])
        notify_staff(
            "New hymnal tester",
            f"{signup.full_name} <{signup.email}>\n"
            f"Phone: {signup.phone or '—'}\n"
            f"Google account: {'yes' if signup.is_gmail else 'NO — cannot be invited as-is'}",
        )

        # The invitation goes out now, not when somebody next opens the admin.
        # Off the request thread: an SMTP handshake and a Twilio call are three
        # or four seconds this form has no business making anybody wait for,
        # and a failure in either must not turn a signup that worked into a
        # 500. What did not go out stays unstamped for the sweeper.
        if settings.AUTO_INVITE_TESTERS:
            defer(lambda: invite(signup), name=f"invite:{signup.pk}")


class HymnList(generics.ListAPIView):
    """
    The whole index in one response.

    170 rows of number and title is a few tens of kilobytes, so paginating it
    would only add round trips to a search box that filters instantly offline.
    """

    serializer_class = HymnListSerializer
    pagination_class = None

    def get_queryset(self):
        queryset = Hymn.objects.annotate(verse_count=Count("verses"))
        collection = self.request.query_params.get("collection")
        if collection:
            queryset = queryset.filter(collection=collection)
        return queryset


class HymnDetail(generics.RetrieveAPIView):
    """
    Addressed by collection and number, not by the internal id.

    The app's ids look like `aog-hymnal:60`, and a colon in a path makes for
    URLs that need escaping and cannot be read out loud. `/aog-hymnal/60/` is
    stable, guessable, and unique — number alone is not, because the mission
    songs start again at 1.
    """

    serializer_class = HymnDetailSerializer

    def get_object(self):
        return generics.get_object_or_404(
            Hymn.objects.prefetch_related("verses"),
            collection=self.kwargs["collection"],
            number=self.kwargs["number"],
        )


class CorrectionCreate(generics.CreateAPIView):
    queryset = Correction.objects.all()
    serializer_class = CorrectionSerializer
    throttle_scope = "submit"

    def perform_create(self, serializer):
        correction = serializer.save()
        correction.record_request(self.request)
        correction.save(update_fields=["submitted_ip", "user_agent"])

        where = (
            f"verse {correction.verse.label or correction.verse.ordinal}"
            if correction.verse
            else "the hymn as a whole"
        )
        notify_staff(
            f"Hymn correction: {correction.hymn.number}. {correction.hymn.title}",
            f"{correction.submitter_name} <{correction.submitter_email or 'no email'}> "
            f"reported {correction.get_kind_display().lower()} in {where}.\n\n"
            f"Review it in the admin under Hymnal → Corrections.",
        )
