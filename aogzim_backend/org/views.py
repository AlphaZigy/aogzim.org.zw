"""
The church structure, read-only and public.

The registration form needs it and members have no account, so it is
unauthenticated — and throttled, because an unauthenticated list endpoint is
something to scrape otherwise. It carries nothing that is not already on the
church website.
"""

from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Region
from .serializers import RegionSerializer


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
