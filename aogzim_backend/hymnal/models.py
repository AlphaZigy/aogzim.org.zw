from django.db import models
from django.db.models.functions import Lower

from common.models import Submission
from common.phone import try_normalise

GOOGLE_DOMAINS = {"gmail.com", "googlemail.com"}


class TesterSignup(Submission):
    """Someone volunteering for the hymnal app's Google Play closed test."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        INVITED = "invited", "Invited"
        JOINED = "joined", "Joined"
        DECLINED = "declined", "Declined"

    full_name = models.CharField(max_length=120)
    email = models.EmailField(max_length=254)
    phone = models.CharField(max_length=40, blank=True)
    is_gmail = models.BooleanField(
        default=True,
        help_text="Closed testing needs a Google account. Anything else cannot be invited.",
    )
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING, db_index=True)
    notes = models.TextField(blank=True)

    # When the Play invitation actually went out. Separate from `status` so a
    # status set by hand can never be mistaken for "the email was sent", and so
    # a re-send can be recognised as one.
    invited_at = models.DateTimeField(null=True, blank=True)

    # Tracked separately from the email: the two go out independently, and
    # "we emailed them" and "we messaged them" are different facts.
    whatsapp_invited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # Case-insensitive: Play treats Gmail addresses that way, and a
            # duplicate here is a wasted invite slot.
            models.UniqueConstraint(Lower("email"), name="tester_unique_email_ci"),
        ]

    def __str__(self):
        return f"{self.full_name} <{self.email}>"

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        self.is_gmail = self.email.rsplit("@", 1)[-1] in GOOGLE_DOMAINS
        # Normalised here rather than only in the serializer: a number typed
        # into the admin has to end up in the same shape as one from the form,
        # or WhatsApp gets a number with no country code and an incoming reply
        # cannot be matched back to the person who sent it.
        self.phone = try_normalise(self.phone) if self.phone else ""
        super().save(*args, **kwargs)


class Hymn(models.Model):
    """
    A hymn, mirrored from the app's built `hymnal.db`.

    Read-only here: the hymns app owns this text. `import_hymns` refreshes it
    after every `npm run content:build`.
    """

    song_id = models.CharField(max_length=100, primary_key=True)
    collection = models.CharField(max_length=40, db_index=True)
    number = models.CharField(max_length=10)
    number_sort = models.IntegerField(db_index=True)
    title = models.CharField(max_length=300)
    language = models.CharField(max_length=8)
    imported_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["collection", "number_sort"]
        unique_together = [("collection", "number")]

    def __str__(self):
        return f"{self.number}. {self.title}"


class Verse(models.Model):
    """One verse or chorus, exactly as the app's parser produced it."""

    hymn = models.ForeignKey(Hymn, on_delete=models.CASCADE, related_name="verses")
    ordinal = models.PositiveIntegerField()
    kind = models.CharField(max_length=10)  # "verse" | "chorus"
    label = models.CharField(max_length=20, blank=True)
    body = models.TextField()

    class Meta:
        ordering = ["ordinal"]
        unique_together = [("hymn", "ordinal")]

    def __str__(self):
        return f"{self.hymn.number} · {self.label or self.ordinal}"


class Correction(Submission):
    """
    A proposed fix to one verse, from someone reading the app.

    `original_body` is copied in at submission time rather than read back from
    `Verse` at review time: if the hymns are re-imported while this is pending,
    the reviewer must still see the text the submitter was actually looking at.
    """

    class Kind(models.TextChoices):
        TYPO = "typo", "Spelling or typo"
        WRONG_WORD = "wrong_word", "Wrong word"
        MISSING_LINE = "missing_line", "Missing line"
        MISSING_VERSE = "missing_verse", "Missing verse"
        OTHER = "other", "Something else"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved — not yet applied"
        APPLIED = "applied", "Applied to the hymnal"
        REJECTED = "rejected", "Rejected"

    hymn = models.ForeignKey(Hymn, on_delete=models.CASCADE, related_name="corrections")
    verse = models.ForeignKey(
        Verse,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="corrections",
        help_text="Empty when the report is about the hymn as a whole.",
    )
    kind = models.CharField(max_length=15, choices=Kind, default=Kind.TYPO)
    original_body = models.TextField(blank=True, help_text="The verse as it read when this was sent.")
    proposed_body = models.TextField(blank=True)
    note = models.TextField(blank=True)

    submitter_name = models.CharField(max_length=120)
    submitter_email = models.EmailField(max_length=254, blank=True)

    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING, db_index=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewer_note = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        where = f"verse {self.verse.label or self.verse.ordinal}" if self.verse else "whole hymn"
        return f"{self.hymn.number} · {where} · {self.get_kind_display()}"

    @property
    def changes_text(self):
        """False for a pure report — nothing to apply, only something to read."""
        return bool(self.proposed_body.strip()) and self.proposed_body.strip() != self.original_body.strip()
