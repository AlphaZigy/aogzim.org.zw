"""
The church structure.

The region list is public: the registration form needs it and members have no
account, so it is unauthenticated, and throttled, because an unauthenticated
list endpoint is something to scrape otherwise. It carries nothing that is not
already on the church website.

Ministries are read by anyone signed in (to label events and people) and
managed under `org.manage`. They are never deleted, only retired: events and
organisers point at them, and a delete would take a year of reporting with it.
"""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.api import IsAuthenticated, method_permissions
from audit.record import record

from .models import Ministry, Region
from .serializers import MinistrySerializer, RegionSerializer


class RegionList(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_scope = "lookup"

    def get(self, request):
        regions = (
            Region.objects.filter(is_active=True)
            .prefetch_related("assemblies")
            .order_by("name")
        )
        return Response(RegionSerializer(regions, many=True).data)


class _Unscoped:
    """Ministries are organisation-wide, so there is never an event to check."""

    def get_event(self):
        return None


class MinistryList(_Unscoped, APIView):
    """
    GET: the ministries. Active ones only, unless `?all=true` is passed by
    somebody who manages them and so needs to see the retired ones too.
    POST: add one (`org.manage`).
    """

    def get_permissions(self):
        if self.request.method == "GET":
            return [IsAuthenticated()]
        return [method_permissions(POST="org.manage")()]

    def get(self, request):
        from accounts.access import has_permission

        ministries = Ministry.objects.all()
        show_all = request.query_params.get("all") == "true" and has_permission(
            request.user, "org.manage"
        )
        if not show_all:
            ministries = ministries.filter(is_active=True)
        return Response(MinistrySerializer(ministries, many=True).data)

    def post(self, request):
        form = MinistrySerializer(data=request.data)
        form.is_valid(raise_exception=True)
        ministry = form.save()
        record(
            "org.manage",
            f"{request.user.get_full_name()} added the {ministry.name} ministry.",
            request=request,
            target=ministry,
        )
        return Response(MinistrySerializer(ministry).data, status=status.HTTP_201_CREATED)


class MinistryDetail(_Unscoped, APIView):
    """PATCH a ministry: rename it, describe it, retire or restore it."""

    permission_classes = [method_permissions(PATCH="org.manage")]

    def patch(self, request, pk):
        ministry = get_object_or_404(Ministry, pk=pk)
        before = MinistrySerializer(ministry).data
        form = MinistrySerializer(ministry, data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        ministry = form.save()
        after = MinistrySerializer(ministry).data

        changes = {
            key: [before[key], after[key]]
            for key in ("name", "description", "is_active")
            if before[key] != after[key]
        }
        if changes:
            record(
                "org.manage",
                f"{request.user.get_full_name()} updated the {ministry.name} ministry.",
                request=request,
                target=ministry,
                changes=changes,
            )
        return Response(after)
