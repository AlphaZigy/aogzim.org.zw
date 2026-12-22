"""
The close-out report: one document that says how an event went.

For the events team, the treasurers and the church leadership, on the
letterhead, signed and filed. It brings together what is otherwise on five
screens:

  1. Who came — registered, cancelled, checked in, by region.
  2. The money — what came in and what went out, per tender, never converted.
  3. Budget against target — target, projected and actual, with the gaps and
     the team's notes explaining them.
  4. The plan — how much of it was done, and what was late.
  5. The review — what went well, lessons, recommendations.

If the books are not yet closed the report says so at the top: the figures
can still change, and a reader must not mistake a draft for the final word.
"""

from collections import defaultdict
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.utils import timezone

from common import documents
from common.documents import amount, local


def _people(event):
    from checkin.models import CheckIn
    from registrations.models import Registration

    regs = Registration.objects.filter(event=event)
    live = regs.exclude(status=Registration.Status.CANCELLED)
    arrived = set(
        CheckIn.objects.filter(event=event, undone_at__isnull=True).values_list("registration_id", flat=True)
    )
    by_region = defaultdict(lambda: {"registered": 0, "arrived": 0})
    for reg_id, region in live.values_list("pk", "region__name"):
        row = by_region[region or "No region given"]
        row["registered"] += 1
        row["arrived"] += reg_id in arrived
    return {
        "registered": live.count(),
        "cancelled": regs.filter(status=Registration.Status.CANCELLED).count(),
        "paid": live.filter(payment_status=Registration.PaymentStatus.PAID).count(),
        "unpaid": live.filter(
            payment_status__in=[Registration.PaymentStatus.PENDING, Registration.PaymentStatus.FAILED]
        ).count(),
        "arrived": len(arrived & set(live.values_list("pk", flat=True))),
        "by_region": sorted(by_region.items(), key=lambda item: -item[1]["registered"]),
    }


def _spending(event):
    from finance.models import BudgetLine, Payout

    rows = (
        Payout.objects.live()
        .filter(line__event=event)
        .values("line__category", "line__tender")
        .annotate(total=Sum("amount"))
        .order_by("line__tender", "line__category")
    )
    labels = dict(BudgetLine.Category.choices)
    return [(labels.get(r["line__category"], r["line__category"]), r["line__tender"], r["total"]) for r in rows]


def _plan(event):
    from programme.models import Task

    tasks = Task.objects.filter(event=event)
    last_day = event.ends_on or event.starts_on
    counts = tasks.aggregate(
        total=Count("pk"),
        done=Count("pk", filter=Q(done_at__isnull=False)),
        milestones=Count("pk", filter=Q(is_milestone=True)),
    )
    late = [
        t for t in tasks.filter(due_on__isnull=False).select_related("assignee")
        if (t.done_at and timezone.localdate(t.done_at) > t.due_on)
        or (not t.done_at and t.due_on < timezone.localdate())
    ]
    milestones = list(tasks.filter(is_milestone=True).order_by("due_on"))
    return counts, late, milestones, last_day


def closeout_report(event, *, entry, user, reference):
    from finance.services import summary, variance

    from .models import Review

    people = _people(event)
    books = summary(event)
    gaps = variance(event, books)
    spending = _spending(event)
    plan_counts, late, milestones, _last = _plan(event)
    review = Review.objects.filter(event=event).first()

    def notes(kit, title, text):
        if not text:
            return []
        return [kit.p(title, kit.heading)] + [kit.p(part) for part in text.split("\n") if part.strip()]

    def build(kit):
        story = [
            kit.p("Close-out report", kit.title),
            kit.p(
                event.name
                + (f"  ·  {documents.event_dates(event)}" if event.starts_on else "")
                + (f"  ·  {event.venue}" if event.venue else ""),
                kit.small,
            ),
        ]
        if event.books_closed_at:
            who = event.books_closed_by.get_full_name() if event.books_closed_by_id else ""
            story.append(kit.p(
                f"The books were closed by {who} on {local(event.books_closed_at)}. "
                "The figures below are final." + (f" Note: {event.books_close_note}" if event.books_close_note else ""),
                kit.small,
            ))
        else:
            story.append(kit.raw(
                "<b>Draft — the books are not yet closed.</b> The figures below can still change.",
                kit.small,
            ))
        story.append(kit.p(
            "Money is shown in the tender it was given in. Amounts in different tenders are "
            "never added together or converted.", kit.small))

        # --- 1. people ----------------------------------------------------------
        story.append(kit.p("1. Who came", kit.heading))
        story.append(kit.table(
            ["Registered", "Cancelled", "Paid", "Still owing", "Checked in"],
            [[str(people["registered"]), str(people["cancelled"]), str(people["paid"]),
              str(people["unpaid"]), str(people["arrived"])]],
            [0.2] * 5, numeric={0, 1, 2, 3, 4},
        ))
        if people["by_region"]:
            story.append(kit.space(6))
            story.append(kit.table(
                ["Region", "Registered", "Checked in", "Share who came"],
                [[region, str(r["registered"]), str(r["arrived"]),
                  f"{r['arrived'] * 100 // r['registered']}%" if r["registered"] else "—"]
                 for region, r in people["by_region"]],
                [0.46, 0.18, 0.18, 0.18], numeric={1, 2, 3},
            ))

        # --- 2. money -----------------------------------------------------------
        story.append(kit.p("2. The money", kit.heading))
        if books["tenders"]:
            story.append(kit.table(
                ["Tender", "Registration fees", "Collections", "Donations", "Income", "Paid out",
                 "Balance"],
                [[t["tender"], amount(t["registrations"]),
                  amount(Decimal(t["collections_verified"]) + Decimal(t["collections_unverified"])),
                  amount(t["donations"]), kit.raw(f"<b>{amount(t['income'])}</b>", kit.cell_right),
                  amount(t["paid"]), kit.raw(f"<b>{amount(t['cash_position'])}</b>", kit.cell_right)]
                 for t in books["tenders"]],
                [0.1, 0.16, 0.14, 0.14, 0.15, 0.15, 0.16], numeric={1, 2, 3, 4, 5, 6},
            ))
        else:
            story.append(kit.p("No money was recorded for this event."))
        if books["goods"]["count"]:
            estimated = ", ".join(f"{g['tender']} {amount(g['total'])}" for g in books["goods"]["estimated"])
            story.append(kit.p(
                f"Gifts in kind: {books['goods']['count']}" + (f", estimated at {estimated}" if estimated else "")
                + ". Not counted as money.", kit.small))
        if spending:
            story.append(kit.space(6))
            story.append(kit.table(
                ["Spent on", "Tender", "Paid out"],
                [[label, tender, amount(total)] for label, tender, total in spending],
                [0.6, 0.15, 0.25], numeric={2},
            ))

        # --- 3. budget against target -------------------------------------------
        story.append(kit.p("3. Budget against target", kit.heading))
        if gaps:
            rows = []
            for g in gaps:
                for side, label in (("income", "Income"), ("spend", "Spending")):
                    v = g[side]
                    rows.append([
                        f"{g['tender']} {label.lower()}",
                        amount(v["target"]) if v["target"] is not None else "not set",
                        amount(v["projected"]),
                        amount(v["actual"]),
                        amount(v["actual_vs_target"]) if v["actual_vs_target"] is not None else "—",
                        f"{v['actual_vs_target_pct']:+.1f}%" if v["actual_vs_target_pct"] is not None else "—",
                    ])
            story.append(kit.table(
                ["", "Target", "Projected", "Actual", "Actual − target", "Against target"],
                rows, [0.22, 0.15, 0.15, 0.15, 0.17, 0.16], numeric={1, 2, 3, 4, 5},
            ))
            story.append(kit.space(3))
            story.append(kit.p(
                "Projected income is what was received plus registration fees still owed. "
                "Projected spending is the approved budget lines. Actual spending is what was paid out.",
                kit.small))
        else:
            story.append(kit.p("No targets were set and no money was recorded."))
        if review:
            story += notes(kit, "Projected against target", review.projected_vs_target)
            story += notes(kit, "Actual against projected", review.actual_vs_projected)
            story += notes(kit, "Actual against target", review.actual_vs_target)
            story += notes(kit, "About the income", review.income_note)

        # --- 4. the plan --------------------------------------------------------
        story.append(kit.p("4. The plan", kit.heading))
        if plan_counts["total"]:
            story.append(kit.p(
                f"{plan_counts['done']} of {plan_counts['total']} tasks done. "
                f"{len(late)} finished late or are overdue."))
            if milestones:
                story.append(kit.space(4))
                story.append(kit.table(
                    ["Milestone", "Planned for", "Reached"],
                    [[m.title, local(m.due_on), local(m.done_at) if m.done_at else "Not reached"]
                     for m in milestones],
                    [0.5, 0.25, 0.25],
                ))
            if late:
                story.append(kit.space(4))
                story.append(kit.table(
                    ["Late or overdue", "Who", "Due", "Done"],
                    [[t.title, t.who, local(t.due_on), local(t.done_at) if t.done_at else "Not done"]
                     for t in late[:40]],
                    [0.44, 0.22, 0.17, 0.17],
                ))
        else:
            story.append(kit.p("No tasks were planned in the system for this event."))

        # --- 5. review ----------------------------------------------------------
        story.append(kit.p("5. Review", kit.heading))
        if review and (review.went_well or review.lessons or review.recommendations):
            story += notes(kit, "What went well", review.went_well)
            story += notes(kit, "Lessons learned", review.lessons)
            story += notes(kit, "Recommendations for next time", review.recommendations)
        else:
            story.append(kit.p("The team has not written its review yet."))

        from reportlab.platypus import KeepTogether

        story.append(kit.space(18))
        story.append(KeepTogether([
            kit.p("Presented and approved", kit.heading),
            kit.signatures("Events team", "Treasurer", "Church leadership"),
        ]))
        return story

    return documents.pdf(
        title="Close-out report", event=event, reference=reference, entry=entry, user=user, build=build
    )
