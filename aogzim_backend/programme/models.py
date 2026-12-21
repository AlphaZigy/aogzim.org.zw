"""
The programme, the team's tasks, and the minutes of its meetings.

**Programme.** An event is a run of sessions — Saturday morning service,
the youth workshop — and each session is a run of slots: MC, welcome,
praise and worship, the speaker, Power 10, the choir. A slot names what
happens and who does it, and the region they come from, which is how the
church shares the platform out. The roles are words, not a fixed list: a
convention that adds a "Testimony" slot just types it.

**Tasks.** Who is doing what, by when. Assigned to someone on the team where
they have an account, so it shows on their own list and they can tick it
off; or to a name, for a helper without one.

**Minutes.** One record per meeting: who came, what was said and decided.
Action points become tasks that point back at the meeting they came from.
"""

from django.conf import settings
from django.db import models


class Session(models.Model):
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="sessions")
    day = models.DateField()
    starts_at = models.TimeField()
    ends_at = models.TimeField(null=True, blank=True)
    title = models.CharField(max_length=120, help_text="Morning service, Youth workshop, Prayer…")
    venue = models.CharField(max_length=120, blank=True, help_text="Main tent, Hall B…")
    leaders = models.CharField(
        max_length=200, blank=True, help_text="Who manages the programme for this session."
    )
    notes = models.CharField(max_length=300, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["day", "starts_at", "pk"]

    def __str__(self):
        return f"{self.title} — {self.day:%a %d %b} {self.starts_at:%H:%M}"


class Slot(models.Model):
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="slots")
    position = models.PositiveIntegerField(default=0)
    role = models.CharField(max_length=60, help_text="MC, Speaker, Choir, Power 10…")
    person = models.CharField(max_length=150, blank=True)
    region = models.ForeignKey(
        "org.Region", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    minutes = models.PositiveIntegerField(null=True, blank=True, help_text="How long it is given.")
    notes = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["position", "pk"]

    def __str__(self):
        return f"{self.role}: {self.person or 'to be confirmed'}"


class Meeting(models.Model):
    event = models.ForeignKey("events.Event", on_delete=models.PROTECT, related_name="meetings")
    title = models.CharField(max_length=150)
    held_on = models.DateField()
    venue = models.CharField(max_length=150, blank=True)
    chaired_by = models.CharField(max_length=150, blank=True)
    present = models.TextField(blank=True, help_text="Who attended.")
    apologies = models.TextField(blank=True)
    minutes = models.TextField(blank=True, help_text="What was discussed and decided.")

    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        ordering = ["-held_on", "-created_at"]

    def __str__(self):
        return f"{self.title} ({self.held_on:%d %b %Y})"


class Task(models.Model):
    class Category(models.TextChoices):
        LOGISTICS = "logistics", "Logistics"
        FINANCE = "finance", "Finance"
        PROGRAMME = "programme", "Programme"
        CATERING = "catering", "Catering"
        TECHNICAL = "technical", "Sound and technical"
        ADMIN = "admin", "Administration"
        SECURITY = "security", "Security"
        OTHER = "other", "Other"

    event = models.ForeignKey("events.Event", on_delete=models.PROTECT, related_name="tasks")
    title = models.CharField(max_length=200)
    details = models.CharField(max_length=500, blank=True)
    category = models.CharField(max_length=12, choices=Category, default=Category.OTHER)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tasks",
    )
    assignee_name = models.CharField(
        max_length=150, blank=True, help_text="For someone without an account."
    )
    due_on = models.DateField(null=True, blank=True)
    meeting = models.ForeignKey(
        Meeting, on_delete=models.SET_NULL, null=True, blank=True, related_name="actions"
    )

    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["done_at", "due_on", "created_at"]
        indexes = [models.Index(fields=["event", "done_at"])]

    def __str__(self):
        return self.title

    @property
    def who(self):
        return self.assignee.get_full_name() if self.assignee_id else self.assignee_name
