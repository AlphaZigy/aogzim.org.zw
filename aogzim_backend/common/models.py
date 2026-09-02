from django.db import models


class Submission(models.Model):
    """
    Fields every public form submission carries.

    Abstract, so it needs no app of its own. The request metadata is not for
    display — it is what lets someone tell a burst of spam apart from a youth
    group filling in the form together on one church wifi connection.
    """

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    submitted_ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=400, blank=True)

    class Meta:
        abstract = True

    def record_request(self, request):
        """Stamps the row with where it came from. Call before saving."""
        self.submitted_ip = client_ip(request)
        self.user_agent = request.META.get("HTTP_USER_AGENT", "")[:400]


def client_ip(request):
    """
    The caller's address, trusting X-Forwarded-For only for its first entry.

    Behind Passenger/Apache the direct REMOTE_ADDR is the proxy, so the
    forwarded header is the only useful value; the first entry is the one the
    edge server appended and everything after it is client-supplied.
    """
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None
