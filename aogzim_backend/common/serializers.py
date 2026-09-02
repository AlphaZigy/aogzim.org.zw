from rest_framework import serializers


class HoneypotMixin(serializers.Serializer):
    """
    A field a person never sees and a bot happily fills in.

    Named `website` because that is what naive form-fillers look for. The form
    hides it from sight *and* from assistive technology, so a real submission
    always arrives empty; anything else is rejected as if it were a normal
    validation failure, giving the sender nothing to learn from.
    """

    website = serializers.CharField(
        required=False, allow_blank=True, write_only=True, default=""
    )

    def validate_website(self, value):
        if value:
            raise serializers.ValidationError("This field must be left empty.")
        return value

    def create(self, validated_data):
        validated_data.pop("website", None)
        return super().create(validated_data)
