"""Regions and assemblies, as the registration form needs them."""

from rest_framework import serializers

from .models import Assembly, Region


class AssemblySerializer(serializers.ModelSerializer):
    class Meta:
        model = Assembly
        fields = ["id", "name", "town"]


class RegionSerializer(serializers.ModelSerializer):
    """
    A region with its assemblies nested.

    One request rather than a lookup per region: the whole structure is a few
    hundred rows at most, and a member choosing their assembly on a phone at a
    venue should not wait for a second round trip after picking the region.
    """

    assemblies = serializers.SerializerMethodField()

    class Meta:
        model = Region
        fields = ["id", "name", "code", "assemblies"]

    def get_assemblies(self, region):
        return AssemblySerializer(
            [assembly for assembly in region.assemblies.all() if assembly.is_active],
            many=True,
        ).data
