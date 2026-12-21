"""Request and response shapes for sign-in."""

from rest_framework import serializers

from .access import grants, permission_map
from .models import Role, User


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False, write_only=True)

    # The token this browser was given the last time it passed the second
    # factor. Optional, and worthless without the right password: it only
    # decides whether a code is also needed.
    device = serializers.CharField(
        max_length=64, required=False, allow_blank=True, write_only=True
    )

    def validate_email(self, value):
        return value.strip().lower()


class VerifySerializer(serializers.Serializer):
    challenge = serializers.CharField(max_length=64)
    code = serializers.CharField(max_length=10)

    # Off would be right for a shared machine in a church office, so it is
    # asked rather than assumed — but on by default, because the whole point
    # is that the common case stops being asked for a code every morning.
    remember_device = serializers.BooleanField(required=False, default=True)

    def validate_code(self, value):
        digits = "".join(character for character in value if character.isdigit())
        if len(digits) != 6:
            raise serializers.ValidationError("The code is six digits.")
        return digits


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["slug", "name", "description", "all_events"]


class UserSerializer(serializers.ModelSerializer):
    """
    The signed-in user, as the portal needs them.

    `permissions` is sent so React can hide controls the person cannot use.
    It is a courtesy to the interface and carries no authority — every
    endpoint re-checks, because a map sent to the browser is a map the browser
    can edit.
    """

    roles = serializers.SerializerMethodField()
    event_roles = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()
    all_events = serializers.SerializerMethodField()
    region = serializers.SerializerMethodField()
    ministry = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "phone",
            "is_staff",
            "is_superuser",
            "roles",
            "event_roles",
            "all_events",
            "permissions",
            "region",
            "ministry",
        ]
        read_only_fields = fields

    def get_roles(self, user):
        return RoleSerializer(
            [user_role.role for user_role in user.user_roles.select_related("role")], many=True
        ).data

    def get_event_roles(self, user):
        """What they do on each event's team — the interface labels by it."""
        return [
            {
                "event": assignment.event_id,
                "event_name": assignment.event.name,
                "role": assignment.role.slug,
                "role_name": assignment.role.name,
                "region_scoped": assignment.role.region_scoped,
            }
            for assignment in user.event_assignments.select_related("event", "role").filter(
                role__isnull=False
            )
        ]

    def get_region(self, user):
        return {"id": user.region_id, "name": user.region.name} if user.region else None

    def get_ministry(self, user):
        return {"id": user.ministry_id, "name": user.ministry.name} if user.ministry else None

    def get_permissions(self, user):
        return sorted(code for code, allowed in permission_map(user).items() if allowed)

    def get_all_events(self, user):
        if user.is_superuser:
            return True
        return grants(user)[1]
