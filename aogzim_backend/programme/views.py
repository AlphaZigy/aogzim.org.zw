"""
Programme, tasks and minutes over HTTP.

    GET    programme/meta/                    programme.view
    GET    programme/sessions/                programme.view
    POST   programme/sessions/                programme.manage
    PATCH  programme/sessions/<pk>/           programme.manage
    DELETE programme/sessions/<pk>/           programme.manage
    POST   programme/publish/                 programme.manage
    GET    programme/tasks/                   programme.view   (?mine=1)
    POST   programme/tasks/                   tasks.manage
    PATCH  programme/tasks/<pk>/              tasks.manage
    DELETE programme/tasks/<pk>/              tasks.manage
    POST   programme/tasks/<pk>/done/         the assignee, or tasks.manage
    GET    programme/timeline/                programme.view   (with the templates)
    POST   programme/plan/apply/              tasks.manage     {template}
    POST   programme/plan/save/               tasks.manage     {name, description}
    GET    programme/meetings/                programme.view
    POST   programme/meetings/                programme.manage
    GET    programme/meetings/<pk>/           programme.view
    PATCH  programme/meetings/<pk>/           programme.manage

    GET    public/<slug>/programme/           anyone, once published
"""

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.access import has_permission
from accounts.api import EventPermission, method_permissions
from accounts.models import User
from audit.record import record
from events.models import Event, EventUserAssignment
from events.views import EventScopedView
from org.models import Region

from .models import Meeting, PlanTemplate, Session, Slot, Task

# Offered as suggestions; any other role can be typed.
ROLES = [
    "MC", "Opening prayer", "Welcome", "Praise and worship", "Speaker",
    "Power 10", "Double Impact", "Choir", "Item", "Activity", "Testimony",
    "Offering", "Announcements", "Closing prayer",
]


def name(user):
    return user.get_full_name() if user else ""


def stamp(value):
    return value.isoformat() if value else None


def clock(value):
    return value.strftime("%H:%M") if value else None


def changed(instance, data, fields):
    changes = {}
    for field in fields:
        if field in data and getattr(instance, field) != data[field]:
            changes[field] = [str(getattr(instance, field)), str(data[field])]
            setattr(instance, field, data[field])
    return changes


def team(event):
    """Everyone who works on this event: assigned to it, or on every event."""
    assigned = EventUserAssignment.objects.filter(event=event).values("user_id")
    everywhere = Q(user_roles__role__all_events=True)
    return (
        User.objects.filter(is_active=True)
        .filter(Q(pk__in=assigned) | everywhere | Q(is_superuser=True))
        .distinct()
        .order_by("full_name")
    )


class Meta(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "programme.view"

    def get(self, request, event_id):
        event = self.get_event()
        used = Slot.objects.filter(session__event=event).values_list("role", flat=True)
        return Response(
            {
                "roles": sorted(set(ROLES) | set(used), key=lambda r: (r not in ROLES, ROLES.index(r) if r in ROLES else 0, r)),
                "task_categories": [{"value": v, "label": l} for v, l in Task.Category.choices],
                "regions": [{"id": r.pk, "name": r.name} for r in Region.objects.filter(is_active=True)],
                "team": [{"id": u.pk, "name": u.get_full_name()} for u in team(event)],
                "published": event.programme_published,
                "public_slug": event.slug,
                "starts_on": stamp(event.starts_on),
                "ends_on": stamp(event.ends_on),
            }
        )


# ---------------------------------------------------------------- programme --


def slot_out(slot):
    return {
        "id": slot.pk,
        "role": slot.role,
        "person": slot.person,
        "region": slot.region_id,
        "region_name": slot.region.name if slot.region_id else "",
        "minutes": slot.minutes,
        "notes": slot.notes,
    }


def session_out(session):
    return {
        "id": session.pk,
        "day": stamp(session.day),
        "starts_at": clock(session.starts_at),
        "ends_at": clock(session.ends_at),
        "title": session.title,
        "venue": session.venue,
        "leaders": session.leaders,
        "notes": session.notes,
        "slots": [slot_out(s) for s in session.slots.all()],
    }


def sessions(event):
    return Session.objects.filter(event=event).prefetch_related("slots__region")


class SlotInput(serializers.Serializer):
    role = serializers.CharField(max_length=60)
    person = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    region = serializers.IntegerField(required=False, allow_null=True, default=None)
    minutes = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)
    notes = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class SessionInput(serializers.Serializer):
    day = serializers.DateField()
    starts_at = serializers.TimeField()
    ends_at = serializers.TimeField(required=False, allow_null=True)
    title = serializers.CharField(max_length=120)
    venue = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    leaders = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    # The whole running order, replaced as one: reordering is then just
    # sending the list in its new order.
    slots = SlotInput(many=True, required=False)


def write_slots(session, slots):
    regions = {r.pk: r for r in Region.objects.filter(pk__in=[s["region"] for s in slots if s.get("region")])}
    session.slots.all().delete()
    Slot.objects.bulk_create(
        Slot(
            session=session,
            position=index,
            role=s["role"].strip(),
            person=s.get("person", "").strip(),
            region=regions.get(s.get("region")),
            minutes=s.get("minutes"),
            notes=s.get("notes", "").strip(),
        )
        for index, s in enumerate(slots)
        if s["role"].strip()
    )


class Sessions(EventScopedView):
    permission_classes = [method_permissions(GET="programme.view", POST="programme.manage")]

    def get(self, request, event_id):
        return Response([session_out(s) for s in sessions(self.get_event())])

    def post(self, request, event_id):
        event = self.get_event()
        data = SessionInput(data=request.data)
        data.is_valid(raise_exception=True)
        values = dict(data.validated_data)
        slots = values.pop("slots", [])
        with transaction.atomic():
            session = Session.objects.create(event=event, **values)
            write_slots(session, slots)
        record("programme.session", f"{name(request.user)} added {session} to the programme of {event.name}.", request=request, event=event, target=session)
        return Response(session_out(sessions(event).get(pk=session.pk)), status=status.HTTP_201_CREATED)


class SessionDetail(EventScopedView):
    permission_classes = [method_permissions(PATCH="programme.manage", DELETE="programme.manage")]

    def patch(self, request, event_id, pk):
        event = self.get_event()
        session = get_object_or_404(Session, pk=pk, event=event)
        data = SessionInput(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        values = dict(data.validated_data)
        slots = values.pop("slots", None)
        with transaction.atomic():
            changes = changed(session, values, ["day", "starts_at", "ends_at", "title", "venue", "leaders", "notes"])
            if changes:
                session.save()
            if slots is not None:
                before = [str(s) for s in session.slots.all()]
                write_slots(session, slots)
                after = [str(s) for s in session.slots.all()]
                if before != after:
                    changes["slots"] = [before, after]
        if changes:
            record("programme.session.update", f"{name(request.user)} changed {session}.", request=request, event=event, target=session, changes=changes)
        return Response(session_out(sessions(event).get(pk=session.pk)))

    def delete(self, request, event_id, pk):
        event = self.get_event()
        session = get_object_or_404(Session, pk=pk, event=event)
        record("programme.session.remove", f"{name(request.user)} removed {session} from the programme.", request=request, event=event, target=session)
        session.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class Publish(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "programme.manage"

    def post(self, request, event_id):
        event = self.get_event()
        published = bool(request.data.get("published"))
        if event.programme_published != published:
            event.programme_published = published
            event.save(update_fields=["programme_published", "updated_at"])
            record(
                "programme.publish",
                f"{name(request.user)} {'published' if published else 'unpublished'} the programme of {event.name}.",
                request=request,
                event=event,
            )
        return Response({"published": event.programme_published})


class PublicProgramme(APIView):
    """The programme on the event's public page, once the team publishes it."""

    authentication_classes = []
    permission_classes = []
    throttle_scope = "lookup"

    def get(self, request, slug):
        event = get_object_or_404(Event, slug=slug, is_active=True, programme_published=True)
        rows = []
        for session in sessions(event):
            data = session_out(session)
            data.pop("notes")
            for slot in data["slots"]:
                slot.pop("notes")
            rows.append(data)
        return Response({"event": event.name, "sessions": rows})


# -------------------------------------------------------------------- tasks --


def task_out(task, user=None):
    return {
        "id": task.pk,
        "title": task.title,
        "details": task.details,
        "category": task.category,
        "category_label": task.get_category_display(),
        "assignee": task.assignee_id,
        "assignee_name": task.assignee_name,
        "who": task.who,
        "mine": user is not None and task.assignee_id == user.pk,
        "due_on": stamp(task.due_on),
        "starts_on": stamp(task.starts_on),
        "is_milestone": task.is_milestone,
        "progress": 100 if task.done_at else task.progress,
        "depends_on": [d.pk for d in task.depends_on.all()],
        "meeting": task.meeting_id,
        "meeting_title": str(task.meeting) if task.meeting_id else "",
        "done": task.done_at is not None,
        "done_at": stamp(task.done_at),
        "done_by": name(task.done_by),
        "created_by": name(task.created_by),
        "created_at": stamp(task.created_at),
    }


def tasks(event):
    return (
        Task.objects.filter(event=event)
        .select_related("assignee", "done_by", "created_by", "meeting")
        .prefetch_related("depends_on")
    )


class TaskInput(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    details = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    category = serializers.ChoiceField(choices=Task.Category.choices, default=Task.Category.OTHER)
    assignee = serializers.IntegerField(required=False, allow_null=True, default=None)
    assignee_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    due_on = serializers.DateField(required=False, allow_null=True, default=None)
    starts_on = serializers.DateField(required=False, allow_null=True, default=None)
    is_milestone = serializers.BooleanField(required=False, default=False)
    progress = serializers.IntegerField(min_value=0, max_value=100, required=False, default=0)
    depends_on = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)
    meeting = serializers.IntegerField(required=False, allow_null=True, default=None)

    def validate(self, data):
        start, due = data.get("starts_on"), data.get("due_on")
        if start and due and start > due:
            raise serializers.ValidationError({"starts_on": "The start is after the due date."})
        if data.get("is_milestone") and not due and "due_on" in data:
            raise serializers.ValidationError({"due_on": "A milestone needs its date."})
        return data


def split_waits(event, values):
    """Pulls "waits for" out of the values, as this event's tasks."""
    if "depends_on" not in values:
        return values, None
    ids = values.pop("depends_on")
    found = list(Task.objects.filter(event=event, pk__in=ids))
    if len(found) != len(set(ids)):
        raise serializers.ValidationError({"depends_on": "Some of those tasks are not on this event."})
    return values, found


def set_waits(task, waits):
    from .planning import PlanRefused, check_no_circle

    try:
        check_no_circle(task, waits)
    except PlanRefused as error:
        raise serializers.ValidationError({"depends_on": str(error)}) from error
    before = sorted(d.title for d in task.depends_on.all())
    task.depends_on.set(waits)
    after = sorted(w.title for w in waits)
    return {"waits for": [before, after]} if before != after else {}


def resolve_task(event, values):
    """Turns ids into rows, holding both to this event."""
    if "assignee" in values:
        assignee_id = values["assignee"]
        if assignee_id:
            assignee = team(event).filter(pk=assignee_id).first()
            if assignee is None:
                raise serializers.ValidationError({"assignee": "That person is not on this event's team."})
            values["assignee"] = assignee
            values["assignee_name"] = ""
        else:
            values["assignee"] = None
    if "meeting" in values:
        meeting_id = values["meeting"]
        values["meeting"] = get_object_or_404(Meeting, pk=meeting_id, event=event) if meeting_id else None
    return values


class Tasks(EventScopedView):
    permission_classes = [method_permissions(GET="programme.view", POST="tasks.manage")]

    def get(self, request, event_id):
        rows = tasks(self.get_event())
        if request.query_params.get("mine"):
            rows = rows.filter(assignee=request.user)
        return Response([task_out(t, request.user) for t in rows])

    def post(self, request, event_id):
        event = self.get_event()
        data = TaskInput(data=request.data)
        data.is_valid(raise_exception=True)
        values, waits = split_waits(event, resolve_task(event, dict(data.validated_data)))
        if not values.get("assignee") and not values.get("assignee_name", "").strip():
            raise serializers.ValidationError({"assignee": "Say who is doing it."})
        with transaction.atomic():
            task = Task.objects.create(event=event, created_by=request.user, **values)
            if waits:
                set_waits(task, waits)
        record("programme.task", f"{name(request.user)} gave {task.who} the task “{task.title}”.", request=request, event=event, target=task)
        return Response(task_out(tasks(event).get(pk=task.pk), request.user), status=status.HTTP_201_CREATED)


class TaskDetail(EventScopedView):
    permission_classes = [method_permissions(PATCH="tasks.manage", DELETE="tasks.manage")]

    def patch(self, request, event_id, pk):
        event = self.get_event()
        task = get_object_or_404(Task, pk=pk, event=event)
        data = TaskInput(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        values, waits = split_waits(event, resolve_task(event, dict(data.validated_data)))
        start = values.get("starts_on", task.starts_on)
        due = values.get("due_on", task.due_on)
        if start and due and start > due:
            raise serializers.ValidationError({"starts_on": "The start is after the due date."})
        with transaction.atomic():
            changes = changed(
                task,
                values,
                ["title", "details", "category", "assignee", "assignee_name", "due_on",
                 "starts_on", "is_milestone", "progress", "meeting"],
            )
            if changes:
                task.save()
            if waits is not None:
                changes.update(set_waits(task, waits))
        if changes:
            record("programme.task.update", f"{name(request.user)} changed the task “{task.title}”.", request=request, event=event, target=task, changes=changes)
        return Response(task_out(tasks(event).get(pk=task.pk), request.user))

    def delete(self, request, event_id, pk):
        event = self.get_event()
        task = get_object_or_404(Task, pk=pk, event=event)
        record("programme.task.remove", f"{name(request.user)} removed the task “{task.title}” ({task.who}).", request=request, event=event, target=task)
        task.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TaskDone(EventScopedView):
    """Ticked off by whoever it is assigned to, or by whoever runs the tasks."""

    permission_classes = [EventPermission]
    required_permission = "programme.view"

    def post(self, request, event_id, pk):
        event = self.get_event()
        task = get_object_or_404(Task, pk=pk, event=event)
        if task.assignee_id != request.user.pk and not has_permission(request.user, "tasks.manage", event=event):
            return Response(
                {"detail": "Only the person it is assigned to, or whoever runs the tasks, can tick it off."},
                status=status.HTTP_403_FORBIDDEN,
            )
        done = bool(request.data.get("done", True))
        if done != (task.done_at is not None):
            task.done_at = timezone.now() if done else None
            task.done_by = request.user if done else None
            task.save(update_fields=["done_at", "done_by", "updated_at"])
            record(
                "programme.task.done" if done else "programme.task.reopen",
                f"{name(request.user)} {'finished' if done else 'reopened'} “{task.title}”.",
                request=request,
                event=event,
                target=task,
            )
        return Response(task_out(tasks(event).get(pk=task.pk), request.user))


# ----------------------------------------------------------------- timeline --


class Timeline(EventScopedView):
    """The plan as bars: dates, what waits for what, slack and the critical path."""

    permission_classes = [EventPermission]
    required_permission = "programme.view"

    def get(self, request, event_id):
        from .planning import PlanRefused, timeline

        event = self.get_event()
        try:
            data = timeline(event)
        except PlanRefused as error:
            return Response({"detail": str(error)}, status=status.HTTP_409_CONFLICT)
        mine = set(Task.objects.filter(event=event, assignee=request.user).values_list("pk", flat=True))
        for row in data["tasks"]:
            row["mine"] = row["id"] in mine
        data["templates"] = [
            {"id": t.pk, "name": t.name, "description": t.description, "tasks": t.items.count()}
            for t in PlanTemplate.objects.filter(is_active=True)
        ]
        return Response(data)


class ApplyTemplate(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "tasks.manage"

    def post(self, request, event_id):
        from .planning import PlanRefused, apply_template

        event = self.get_event()
        template = get_object_or_404(PlanTemplate, pk=request.data.get("template"), is_active=True)
        try:
            made = apply_template(event=event, template=template, user=request.user)
        except PlanRefused as error:
            return Response({"detail": str(error)}, status=status.HTTP_409_CONFLICT)
        record(
            "programme.plan.apply",
            f"{name(request.user)} started the plan of {event.name} from the template “{template.name}” "
            f"({len(made)} tasks).",
            request=request,
            event=event,
        )
        return Response({"added": len(made)}, status=status.HTTP_201_CREATED)


class SaveTemplateInput(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    description = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class SaveTemplate(EventScopedView):
    permission_classes = [EventPermission]
    required_permission = "tasks.manage"

    def post(self, request, event_id):
        from .planning import PlanRefused, save_as_template

        event = self.get_event()
        data = SaveTemplateInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            template = save_as_template(event=event, user=request.user, **data.validated_data)
        except PlanRefused as error:
            return Response({"detail": str(error)}, status=status.HTTP_409_CONFLICT)
        record(
            "programme.plan.template",
            f"{name(request.user)} kept the plan of {event.name} as the template “{template.name}”.",
            request=request,
            event=event,
        )
        return Response({"id": template.pk, "name": template.name}, status=status.HTTP_201_CREATED)


# ------------------------------------------------------------------ minutes --


def meeting_out(meeting, full=True):
    data = {
        "id": meeting.pk,
        "title": meeting.title,
        "held_on": stamp(meeting.held_on),
        "venue": meeting.venue,
        "chaired_by": meeting.chaired_by,
        "recorded_by": name(meeting.recorded_by),
        "updated_by": name(meeting.updated_by),
        "updated_at": stamp(meeting.updated_at),
        "actions_open": sum(1 for t in meeting.actions.all() if t.done_at is None),
        "actions_total": len(meeting.actions.all()),
    }
    if full:
        data.update(
            {
                "present": meeting.present,
                "apologies": meeting.apologies,
                "minutes": meeting.minutes,
                "actions": [task_out(t) for t in meeting.actions.all()],
            }
        )
    return data


def meetings(event):
    return Meeting.objects.filter(event=event).select_related("recorded_by", "updated_by").prefetch_related(
        "actions__assignee", "actions__done_by", "actions__created_by", "actions__meeting"
    )


class MeetingInput(serializers.Serializer):
    title = serializers.CharField(max_length=150)
    held_on = serializers.DateField()
    venue = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    chaired_by = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    present = serializers.CharField(required=False, allow_blank=True, default="")
    apologies = serializers.CharField(required=False, allow_blank=True, default="")
    minutes = serializers.CharField(required=False, allow_blank=True, default="")


MEETING_FIELDS = ["title", "held_on", "venue", "chaired_by", "present", "apologies", "minutes"]


class Meetings(EventScopedView):
    permission_classes = [method_permissions(GET="programme.view", POST="programme.manage")]

    def get(self, request, event_id):
        return Response([meeting_out(m, full=False) for m in meetings(self.get_event())])

    def post(self, request, event_id):
        event = self.get_event()
        data = MeetingInput(data=request.data)
        data.is_valid(raise_exception=True)
        meeting = Meeting.objects.create(event=event, recorded_by=request.user, updated_by=request.user, **data.validated_data)
        record("programme.minutes", f"{name(request.user)} recorded the minutes of {meeting}.", request=request, event=event, target=meeting)
        return Response(meeting_out(meetings(event).get(pk=meeting.pk)), status=status.HTTP_201_CREATED)


class MeetingDetail(EventScopedView):
    permission_classes = [method_permissions(GET="programme.view", PATCH="programme.manage")]

    def get(self, request, event_id, pk):
        return Response(meeting_out(get_object_or_404(meetings(self.get_event()), pk=pk)))

    def patch(self, request, event_id, pk):
        event = self.get_event()
        meeting = get_object_or_404(Meeting, pk=pk, event=event)
        data = MeetingInput(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        changes = changed(meeting, data.validated_data, MEETING_FIELDS)
        if changes:
            meeting.updated_by = request.user
            meeting.save()
            # Minutes are a record: every edit keeps what it replaced.
            record("programme.minutes.update", f"{name(request.user)} edited the minutes of {meeting}.", request=request, event=event, target=meeting, changes=changes)
        return Response(meeting_out(meetings(event).get(pk=meeting.pk)))
