"""
Django's JSON serialisation, without losing time.

The stock encoder cuts datetimes to milliseconds ("12:00:00.123+00:00"). That
is harmless for most data, but the audit log's hashes cover each entry's
`created_at` to the microsecond: a backup made with the stock encoder
restores a chain that no longer adds up. This one writes the full value. The
output is ordinary JSON, so the stock loader reads it back (`loaddata`).

Registered as the "fulljson" format in settings.SERIALIZATION_MODULES.
"""

import datetime

from django.core.serializers.json import Deserializer as Deserializer  # noqa: F401 - the format's reader
from django.core.serializers.json import DjangoJSONEncoder
from django.core.serializers.json import Serializer as JSONSerializer


class FullPrecisionEncoder(DjangoJSONEncoder):
    def default(self, o):
        if isinstance(o, datetime.datetime):
            text = o.isoformat()
            return text[:-6] + "Z" if text.endswith("+00:00") else text
        if isinstance(o, datetime.time):
            return o.isoformat()
        return super().default(o)


class Serializer(JSONSerializer):
    def _init_options(self):
        super()._init_options()
        self.json_kwargs["cls"] = FullPrecisionEncoder
