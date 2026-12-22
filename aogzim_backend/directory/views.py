"""
The contacts directory over HTTP.

    GET    directory/                 directory.view    (?q=, ?kind=, ?archived=1)
    POST   directory/                 directory.manage
    PATCH  directory/<pk>/            directory.manage  (is_active=false archives)
"""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.api import method_permissions
from audit.record import record
from org.models import Region

from .models import Entry

FIELDS = ["name", "organisation", "kind", "phone", "whatsapp", "email", "town", "region",
          "services", "notes", "is_active"]


def entry_out(entry):
    return {
        "id": entry.pk,
        "name": entry.name,
        "organisation": entry.organisation,
        "kind": entry.kind,
        "kind_label": entry.get_kind_display(),
        "phone": entry.phone,
        "whatsapp": entry.whatsapp,
        "email": entry.email,
        "town": entry.town,
        "region": entry.region_id,
        "region_name": entry.region.name if entry.region_id else "",
        "services": entry.services,
        "notes": entry.notes,
        "is_active": entry.is_active,
        "updated_by": entry.updated_by.get_full_name() if entry.updated_by_id else "",
        "updated_at": entry.updated_at.isoformat(),
    }


class EntryInput(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    organisation = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    kind = serializers.ChoiceField(choices=Entry.Kind.choices, default=Entry.Kind.SUPPLIER)
    phone = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    whatsapp = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    town = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    region = serializers.IntegerField(required=False, allow_null=True, default=None)
    services = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    is_active = serializers.BooleanField(required=False, default=True)

    def validate_region(self, value):
        if value is None:
            return None
        region = Region.objects.filter(pk=value).first()
        if region is None:
            raise serializers.ValidationError("No such region.")
        return region

    def validate(self, data):
        if not self.partial and not any(data.get(k) for k in ("phone", "whatsapp", "email")):
            raise serializers.ValidationError({"phone": "Give at least one way to reach them."})
        return data


def _text(value):
    """How a value reads in the audit log: booleans as words, nothing as blank."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return "" if value is None else str(value)


def entries():
    return Entry.objects.select_related("region", "updated_by")


class Entries(APIView):
    permission_classes = [method_permissions(GET="directory.view", POST="directory.manage")]

    def get(self, request):
        rows = entries()
        params = request.query_params
        rows = rows.filter(is_active=not params.get("archived"))
        if params.get("kind"):
            rows = rows.filter(kind=params["kind"])
        q = params.get("q", "").strip()
        if q:
            rows = rows.filter(
                Q(name__icontains=q) | Q(organisation__icontains=q) | Q(services__icontains=q)
                | Q(town__icontains=q) | Q(phone__icontains=q) | Q(notes__icontains=q)
            )
        return Response({
            "kinds": [{"value": v, "label": l} for v, l in Entry.Kind.choices],
            "regions": [{"id": r.pk, "name": r.name} for r in Region.objects.filter(is_active=True)],
            "results": [entry_out(e) for e in rows[:500]],
        })

    def post(self, request):
        data = EntryInput(data=request.data)
        data.is_valid(raise_exception=True)
        entry = Entry.objects.create(created_by=request.user, updated_by=request.user, **data.validated_data)
        record("directory.add", f"{request.user.get_full_name()} added {entry} to the contacts directory.",
               request=request, target=entry)
        return Response(entry_out(entry), status=status.HTTP_201_CREATED)


class EntryDetail(APIView):
    permission_classes = [method_permissions(PATCH="directory.manage")]

    def patch(self, request, pk):
        entry = get_object_or_404(Entry, pk=pk)
        data = EntryInput(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        changes = {}
        for field, value in data.validated_data.items():
            if field in FIELDS and getattr(entry, field) != value:
                changes[field] = [_text(getattr(entry, field)), _text(value)]
                setattr(entry, field, value)
        if changes:
            entry.updated_by = request.user
            entry.save()
            archived = "is_active" in changes and not entry.is_active
            action = "directory.archive" if archived else "directory.update"
            record(action, f"{request.user.get_full_name()} changed {entry} in the contacts directory.",
                   request=request, target=entry, changes=changes)
        return Response(entry_out(entries().get(pk=entry.pk)))
