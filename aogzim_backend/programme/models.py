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

**Plan.** Tasks with start dates, milestones, progress and "waits for" make
the planning timeline; templates give a new event its plan in one step.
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

    # The planning timeline. A task with a start and a due date is a bar; a
    # milestone is a single day that marks something reached ("venue
    # confirmed"). `depends_on` is "cannot start until these are done", which is
    # what the critical path is worked out from (programme/planning.py).
    starts_on = models.DateField(null=True, blank=True)
    is_milestone = models.BooleanField(default=False)
    progress = models.PositiveSmallIntegerField(
        default=0, help_text="How far along, 0–100. A finished task counts as 100."
    )
    depends_on = models.ManyToManyField(
        "self", symmetrical=False, blank=True, related_name="needed_by"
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


class PlanTemplate(models.Model):
    """
    A plan to start an event from: the tasks every camp or convention needs,
    each timed in days before the event starts. Applying one to an event
    turns the offsets into dates, so the team edits a plan rather than
    remembering one.
    """

    name = models.CharField(max_length=120, unique=True)
    description = models.CharField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class PlanTemplateItem(models.Model):
    template = models.ForeignKey(PlanTemplate, on_delete=models.CASCADE, related_name="items")
    position = models.PositiveIntegerField(default=0)
    title = models.CharField(max_length=200)
    details = models.CharField(max_length=500, blank=True)
    category = models.CharField(max_length=12, choices=Task.Category, default=Task.Category.OTHER)
    # Days before the event's first day. Negative is after it starts (things
    # done during or after the event, such as the close-out).
    starts_before = models.IntegerField(null=True, blank=True)
    due_before = models.IntegerField()
    is_milestone = models.BooleanField(default=False)
    # Positions of the items this one waits for, within the same template.
    depends_on = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["template", "position"]

    def __str__(self):
        return self.title
