from rest_framework import serializers

from common.phone import InvalidPhone, normalise_phone
from common.serializers import HoneypotMixin

from .models import GOOGLE_DOMAINS, Correction, Hymn, TesterSignup, Verse


class TesterSignupSerializer(HoneypotMixin, serializers.ModelSerializer):
    class Meta:
        model = TesterSignup
        fields = ["full_name", "email", "phone", "website"]

    def validate_email(self, value):
        return value.strip().lower()

    def validate_phone(self, value):
        if not value.strip():
            return ""
        try:
            return normalise_phone(value)
        except InvalidPhone as error:
            raise serializers.ValidationError(str(error)) from error

    def create(self, validated_data):
        validated_data.pop("website", None)
        email = validated_data["email"]
        # Signing up twice is a person wondering whether the first one worked,
        # not a new tester. Update rather than 400 at them.
        signup, _ = TesterSignup.objects.update_or_create(
            email=email,
            defaults={
                "full_name": validated_data["full_name"],
                "phone": validated_data.get("phone", ""),
            },
        )
        return signup

    def to_representation(self, instance):
        return {
            "full_name": instance.full_name,
            "email": instance.email,
            "is_gmail": instance.is_gmail,
            "warning": (
                None
                if instance.is_gmail
                else (
                    "Google Play closed testing only works with a Google account. "
                    f"Send us a {' or '.join(sorted(GOOGLE_DOMAINS))} address and we will use that instead."
                )
            ),
        }


class VerseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Verse
        fields = ["ordinal", "kind", "label", "body"]


class HymnListSerializer(serializers.ModelSerializer):
    """The browse index — small enough that the whole list ships at once."""

    id = serializers.CharField(source="song_id")
    verse_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Hymn
        fields = ["id", "collection", "number", "number_sort", "title", "language", "verse_count"]


class HymnDetailSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="song_id")
    verses = VerseSerializer(many=True, read_only=True)

    class Meta:
        model = Hymn
        fields = ["id", "collection", "number", "title", "language", "verses"]


class CorrectionSerializer(HoneypotMixin, serializers.ModelSerializer):
    hymn = serializers.PrimaryKeyRelatedField(queryset=Hymn.objects.all())
    verse_ordinal = serializers.IntegerField(required=False, allow_null=True, write_only=True)

    class Meta:
        model = Correction
        fields = [
            "hymn",
            "verse_ordinal",
            "kind",
            "proposed_body",
            "note",
            "submitter_name",
            "submitter_email",
            "website",
        ]

    def validate(self, attrs):
        hymn = attrs["hymn"]
        ordinal = attrs.pop("verse_ordinal", None)

        verse = None
        if ordinal is not None:
            verse = hymn.verses.filter(ordinal=ordinal).first()
            if verse is None:
                raise serializers.ValidationError(
                    {"verse_ordinal": f"Hymn {hymn.number} has no verse {ordinal}."}
                )

        proposed = (attrs.get("proposed_body") or "").strip()
        note = (attrs.get("note") or "").strip()

        if not proposed and not note:
            raise serializers.ValidationError(
                {"proposed_body": "Give us either the corrected words or a note describing the problem."}
            )

        if verse is not None and proposed and proposed == verse.body.strip():
            raise serializers.ValidationError(
                {"proposed_body": "This is the same as the current wording — nothing to change."}
            )

        attrs["verse"] = verse
        attrs["original_body"] = verse.body if verse else ""
        return attrs

    def to_representation(self, instance):
        return {
            "id": instance.pk,
            "hymn": instance.hymn.number,
            "verse": instance.verse.ordinal if instance.verse else None,
            "status": instance.status,
        }
