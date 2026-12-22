"""
The planning timeline: when each task runs, what it waits for, and which
tasks have no room to slip.

Every task here already has its dates — people plan in dates, not durations —
so the critical path is worked out backwards from the deadlines rather than
forwards from a start:

  - A task with nothing waiting on it must be finished by the event's first
    day (or by its own due date, if it is planned for during or after the
    event).
  - A task that others wait for must be finished the day before the earliest
    of them has to start, given how long that one takes.

The days between when a task is due and that latest finish are its *slack*.
No slack means a day late on this task is a day late on something that
matters — those tasks are the critical path. Negative slack means the plan
as written already does not fit, and says by how many days.

A task that starts before something it waits for is due is flagged too: the
plan contradicts itself, and the timeline says so in words.
"""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import PlanTemplate, PlanTemplateItem, Task


class PlanRefused(Exception):
    pass


def _span(task):
    """(start, end) dates, or None for a task with no dates at all."""
    end = task.due_on or task.starts_on
    if end is None:
        return None
    start = task.starts_on or end
    if task.is_milestone or start > end:
        start = end
    return start, end


def _order(tasks, waits):
    """Topological order: every task after everything it waits for."""
    seen, ordered = set(), []

    def visit(task_id, trail):
        if task_id in seen:
            return
        if task_id in trail:
            raise PlanRefused("These tasks wait for each other in a circle.")
        trail.add(task_id)
        for before in waits.get(task_id, ()):
            visit(before, trail)
        trail.discard(task_id)
        seen.add(task_id)
        ordered.append(task_id)

    for task_id in tasks:
        visit(task_id, set())
    return ordered


def check_no_circle(task, new_waits):
    """Refuses a "waits for" list that would make the plan circular."""
    event_tasks = Task.objects.filter(event_id=task.event_id).prefetch_related("depends_on")
    waits = {t.pk: [d.pk for d in t.depends_on.all()] for t in event_tasks}
    waits[task.pk] = [w.pk for w in new_waits]
    if task.pk in waits[task.pk]:
        raise PlanRefused("A task cannot wait for itself.")
    _order(list(waits), waits)


def timeline(event):
    tasks = list(
        Task.objects.filter(event=event)
        .select_related("assignee")
        .prefetch_related("depends_on")
        .order_by("starts_on", "due_on", "pk")
    )
    today = timezone.localdate()
    by_id = {t.pk: t for t in tasks}
    waits = {t.pk: [d.pk for d in t.depends_on.all() if d.pk in by_id] for t in tasks}
    needed_by = {t.pk: [] for t in tasks}
    for task_id, befores in waits.items():
        for before in befores:
            needed_by[before].append(task_id)

    spans = {t.pk: _span(t) for t in tasks}
    event_start = event.starts_on

    # Latest finish, backwards through the plan. Work before the event must be
    # done by the day before it starts; work planned for during or after it is
    # held to its own due date and is not part of the run-up's critical path.
    latest = {}
    after_start = set()
    for task_id in reversed(_order(list(by_id), waits)):
        span = spans[task_id]
        if span is None:
            continue
        start, end = span
        limits = []
        for after in needed_by[task_id]:
            if after in latest and spans[after]:
                a_start, a_end = spans[after]
                length = (a_end - a_start).days
                limits.append(latest[after] - timedelta(days=length) - timedelta(days=1))
        if not limits:
            if event_start and end < event_start:
                limits.append(event_start - timedelta(days=1))
            else:
                limits.append(end)
                after_start.add(task_id)
        latest[task_id] = min(limits)

    rows = []
    for task in tasks:
        span = spans[task.pk]
        done = task.done_at is not None
        problems = []
        slack = None
        if span:
            start, end = span
            slack = None if task.pk in after_start else (latest[task.pk] - end).days
            for before_id in waits[task.pk]:
                before = by_id[before_id]
                b_span = spans[before_id]
                if b_span and b_span[1] >= start and not task.is_milestone:
                    problems.append(f"Starts before “{before.title}” is due.")
                elif b_span and b_span[1] > start:
                    problems.append(f"Comes before “{before.title}” is due.")
            if slack is not None and slack < 0 and not done:
                problems.append(
                    f"Due {-slack} day{'s' if slack != -1 else ''} later than the plan allows."
                )
        late = bool(span and not done and span[1] < today)
        blocked = [by_id[b].title for b in waits[task.pk] if by_id[b].done_at is None]
        progress = 100 if done else min(task.progress, 100)
        planned = None
        if span and not done:
            start, end = span
            total = (end - start).days + 1
            planned = 0 if today < start else 100 if today > end else round(
                ((today - start).days + 1) * 100 / total
            )
        rows.append(
            {
                "id": task.pk,
                "title": task.title,
                "category": task.category,
                "category_label": task.get_category_display(),
                "who": task.who,
                "mine": False,
                "starts_on": span[0].isoformat() if span else None,
                "due_on": span[1].isoformat() if span else None,
                "is_milestone": task.is_milestone,
                "progress": progress,
                "planned_progress": planned,
                "behind": planned is not None and progress < planned,
                "done": done,
                "late": late,
                "waits_for": waits[task.pk],
                "waiting_on": blocked,
                "slack": slack,
                "critical": slack is not None and slack <= 0 and not done,
                "problems": problems,
            }
        )

    dated = [s for s in spans.values() if s]
    open_rows = [r for r in rows if not r["done"]]
    return {
        "event": {
            "starts_on": event.starts_on.isoformat() if event.starts_on else None,
            "ends_on": event.ends_on.isoformat() if event.ends_on else None,
        },
        "from": min(s[0] for s in dated).isoformat() if dated else None,
        "to": max([s[1] for s in dated] + ([event.ends_on or event.starts_on] if event.starts_on else [])).isoformat()
        if dated
        else None,
        "today": today.isoformat(),
        "tasks": rows,
        "counts": {
            "total": len(rows),
            "done": sum(1 for r in rows if r["done"]),
            "late": sum(1 for r in open_rows if r["late"]),
            "critical": sum(1 for r in open_rows if r["critical"]),
            "behind": sum(1 for r in open_rows if r["behind"]),
            "undated": sum(1 for r in rows if r["due_on"] is None),
            "problems": sum(1 for r in rows if r["problems"]),
        },
    }


# --------------------------------------------------------------- templates --


def apply_template(*, event, template, user):
    """
    Adds the template's tasks to the event, dated from its first day. Tasks
    already on the event are left alone; nobody is assigned — the team does
    that — so each new task is given to "To assign".
    """
    if not event.starts_on:
        raise PlanRefused("Give the event its dates first: the plan is counted back from the first day.")
    items = list(template.items.order_by("position"))
    if not items:
        raise PlanRefused("That template has no tasks.")
    day = event.starts_on
    made = {}
    with transaction.atomic():
        for item in items:
            due = day - timedelta(days=item.due_before)
            start = day - timedelta(days=item.starts_before) if item.starts_before is not None else None
            if start and start > due:
                start = due
            made[item.position] = Task.objects.create(
                event=event,
                title=item.title,
                details=item.details,
                category=item.category,
                assignee_name="To assign",
                starts_on=None if item.is_milestone else start,
                due_on=due,
                is_milestone=item.is_milestone,
                created_by=user,
            )
        for item in items:
            befores = [made[p] for p in item.depends_on if p in made and p != item.position]
            if befores:
                made[item.position].depends_on.set(befores)
    return list(made.values())


def save_as_template(*, event, name, description, user):
    """The event's plan, as a template for the next one: dates become offsets."""
    if not event.starts_on:
        raise PlanRefused("The event needs its dates: a template counts days back from the first day.")
    if PlanTemplate.objects.filter(name__iexact=name.strip()).exists():
        raise PlanRefused("There is already a template with that name.")
    tasks = list(
        Task.objects.filter(event=event, due_on__isnull=False)
        .prefetch_related("depends_on")
        .order_by("due_on", "pk")
    )
    if not tasks:
        raise PlanRefused("None of this event's tasks has a date, so there is no plan to keep.")
    position = {task.pk: index for index, task in enumerate(tasks)}
    day = event.starts_on
    with transaction.atomic():
        template = PlanTemplate.objects.create(name=name.strip(), description=description, created_by=user)
        PlanTemplateItem.objects.bulk_create(
            PlanTemplateItem(
                template=template,
                position=index,
                title=task.title,
                details=task.details,
                category=task.category,
                starts_before=(day - task.starts_on).days if task.starts_on else None,
                due_before=(day - task.due_on).days,
                is_milestone=task.is_milestone,
                depends_on=[position[d.pk] for d in task.depends_on.all() if d.pk in position],
            )
            for index, task in enumerate(tasks)
        )
    return template
