import difflib

from django.conf import settings
from django.contrib import admin, messages
from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.html import format_html, format_html_join

from .emails import (
    render_invitation,
    render_whatsapp_invitation,
    send_invitations,
    send_whatsapp_invitations,
)
from .models import Correction, Hymn, TesterSignup, Verse


# --------------------------------------------------------------- testers ----


@admin.register(TesterSignup)
class TesterSignupAdmin(admin.ModelAdmin):
    list_display = [
        "full_name", "email", "phone", "google_account",
        "invitation", "whatsapp", "status", "created_at",
    ]
    list_filter = ["status", "is_gmail", "created_at"]
    search_fields = ["full_name", "email", "phone"]
    readonly_fields = [
        "is_gmail", "invited_at", "whatsapp_invited_at",
        "created_at", "submitted_ip", "user_agent",
    ]
    list_editable = ["status"]
    actions = [
        "send_invitation",
        "send_invitation_whatsapp",
        "send_invitation_both",
        "resend_invitation",
        "preview_invitation",
        "export_for_play_console",
        "mark_joined",
    ]

    fieldsets = [
        (None, {"fields": ["full_name", "email", "phone", "is_gmail"]}),
        ("Progress", {"fields": ["status", "invited_at", "whatsapp_invited_at", "notes"]}),
        ("Submission", {"classes": ["collapse"], "fields": ["created_at", "submitted_ip", "user_agent"]}),
    ]

    @admin.display(description="Google account", boolean=True, ordering="is_gmail")
    def google_account(self, obj):
        return obj.is_gmail

    @admin.display(description="Invited", ordering="invited_at")
    def invitation(self, obj):
        if not obj.invited_at:
            # Django 6 requires an argument: format_html() with none is an error.
            return format_html('<span style="color:#999">{}</span>', "not sent")
        local = timezone.localtime(obj.invited_at)
        return format_html(
            '<span title="{}">{}</span>',
            local.strftime("%Y-%m-%d %H:%M"),
            date_format(local, "j M"),
        )

    @admin.display(description="WhatsApp", ordering="whatsapp_invited_at")
    def whatsapp(self, obj):
        if not obj.phone:
            return format_html('<span style="color:#999">{}</span>', "no number")
        if not obj.whatsapp_invited_at:
            return format_html('<span style="color:#999">{}</span>', "not sent")
        local = timezone.localtime(obj.whatsapp_invited_at)
        return format_html(
            '<span title="{}">{}</span>',
            local.strftime("%Y-%m-%d %H:%M"),
            date_format(local, "j M"),
        )

    # ------------------------------------------------------- invitations ----

    def _deliverable(self, queryset, resend):
        """
        Splits a selection into who should actually be emailed and why the rest
        should not, so the admin can say so instead of silently doing less than
        was asked.
        """
        skipped = []

        not_google = list(queryset.filter(is_gmail=False))
        if not_google:
            skipped.append(
                f"{len(not_google)} without a Google account "
                "(Play testing cannot invite those addresses)"
            )

        targets = queryset.filter(is_gmail=True)

        if not resend:
            already = list(targets.filter(invited_at__isnull=False))
            if already:
                skipped.append(
                    f"{len(already)} already invited "
                    "(use “Resend testing invitation” to send again)"
                )
            targets = targets.filter(invited_at__isnull=True)

        return list(targets), skipped

    def _send(self, request, queryset, resend=False):
        targets, skipped = self._deliverable(queryset, resend)

        for note in skipped:
            self.message_user(request, f"Skipped {note}.", messages.WARNING)

        if not targets:
            self.message_user(request, "Nothing to send.", messages.WARNING)
            return

        sent, failures = send_invitations(targets)

        if sent:
            now = timezone.now()
            TesterSignup.objects.filter(pk__in=[s.pk for s in sent]).update(
                invited_at=now, status=TesterSignup.Status.INVITED
            )
            self.message_user(
                request,
                f"Invitation sent to {len(sent)} tester{'' if len(sent) == 1 else 's'}"
                f" ({', '.join(s.email for s in sent[:5])}"
                f"{f' and {len(sent) - 5} more' if len(sent) > 5 else ''}).",
                messages.SUCCESS,
            )

        for signup, reason in failures:
            self.message_user(
                request,
                f"Could not send to {signup.email}: {reason}",
                messages.ERROR,
            )

        # The console backend prints to the log rather than sending. Without
        # this the run looks identical to a successful one.
        if sent and "console" in settings.EMAIL_BACKEND:
            self.message_user(
                request,
                "Email is not configured (EMAIL_ENABLED is off), so those messages "
                "were written to the server log instead of being delivered.",
                messages.WARNING,
            )

    def _send_whatsapp(self, request, queryset, resend=False):
        targets = queryset.exclude(phone="")
        missing = queryset.filter(phone="").count()
        if missing:
            self.message_user(
                request,
                f"Skipped {missing} with no phone number on file.",
                messages.WARNING,
            )

        if not resend:
            already = targets.filter(whatsapp_invited_at__isnull=False).count()
            if already:
                self.message_user(
                    request,
                    f"Skipped {already} already messaged on WhatsApp.",
                    messages.WARNING,
                )
            targets = targets.filter(whatsapp_invited_at__isnull=True)

        targets = list(targets)
        if not targets:
            self.message_user(request, "No one to message on WhatsApp.", messages.WARNING)
            return

        sent, failures = send_whatsapp_invitations(targets)

        if sent:
            TesterSignup.objects.filter(pk__in=[s.pk for s in sent]).update(
                whatsapp_invited_at=timezone.now()
            )
            # "Queued", not "sent": Twilio accepts a message immediately and
            # decides delivery afterwards. Saying "sent" here is what made a
            # message that never arrived look like one that did.
            self.message_user(
                request,
                f"WhatsApp queued with Twilio for {len(sent)} "
                f"tester{'' if len(sent) == 1 else 's'}. Delivery is confirmed "
                "separately — see Messaging → Outbound messages.",
                messages.SUCCESS,
            )

        for signup, reason in failures:
            self.message_user(
                request, f"WhatsApp to {signup.phone or signup.full_name}: {reason}", messages.ERROR
            )

    @admin.action(description="Send testing invitation by email")
    def send_invitation(self, request, queryset):
        self._send(request, queryset, resend=False)

    @admin.action(description="Send testing invitation by WhatsApp")
    def send_invitation_whatsapp(self, request, queryset):
        self._send_whatsapp(request, queryset, resend=False)

    @admin.action(description="Send testing invitation by email and WhatsApp")
    def send_invitation_both(self, request, queryset):
        self._send(request, queryset, resend=False)
        self._send_whatsapp(request, queryset, resend=False)

    @admin.action(description="Resend invitation, email and WhatsApp, even if already sent")
    def resend_invitation(self, request, queryset):
        self._send(request, queryset, resend=True)
        self._send_whatsapp(request, queryset, resend=True)

    @admin.action(description="Preview the invitation (does not send)")
    def preview_invitation(self, request, queryset):
        """
        Renders the message for the first selected tester, personalisation and
        all. Cheaper than sending one to yourself to find out what it says.
        """
        signup = queryset.first()
        if signup is None:
            self.message_user(request, "Select a tester to preview.", messages.WARNING)
            return
        _, html = render_invitation(signup)
        # The WhatsApp text is shown above the email so both can be checked in
        # one look, since one action can send both.
        whatsapp = render_whatsapp_invitation(signup)
        banner = format_html(
            '<div style="font:14px/1.6 system-ui;background:#111b21;color:#e9edef;'
            'padding:20px;margin:0 0 24px">'
            '<strong style="color:#25d366">WhatsApp message</strong>'
            '<pre style="white-space:pre-wrap;font:inherit;margin:12px 0 0">{}</pre></div>',
            whatsapp,
        )
        return HttpResponse(banner + html)

    @admin.action(description="Export selected as Play Console tester list")
    def export_for_play_console(self, request, queryset):
        """
        The plain address list Play's closed-testing upload expects.

        Non-Google addresses are left out rather than exported and rejected
        later: Play accepts the file and then silently never delivers to them.
        """
        usable = queryset.filter(is_gmail=True).order_by("email")
        skipped = queryset.count() - usable.count()

        response = HttpResponse(
            "\n".join(usable.values_list("email", flat=True)) + "\n",
            content_type="text/plain; charset=utf-8",
        )
        response["Content-Disposition"] = 'attachment; filename="play-testers.txt"'

        if skipped:
            messages.warning(
                request,
                f"{skipped} address(es) left out of the file because they are not Google accounts.",
            )
        return response

    @admin.action(description="Mark selected as joined")
    def mark_joined(self, request, queryset):
        updated = queryset.update(status=TesterSignup.Status.JOINED)
        self.message_user(request, f"{updated} marked as joined.")


# ----------------------------------------------------------------- hymns ----


class VerseInline(admin.TabularInline):
    model = Verse
    extra = 0
    can_delete = False
    readonly_fields = ["ordinal", "kind", "label", "body"]

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Hymn)
class HymnAdmin(admin.ModelAdmin):
    """
    Read-only on purpose.

    The hymns app owns this text; `import_hymns` writes it. Editing here would
    be overwritten by the next import and would never reach the app, which
    ships its hymns offline in the bundle.
    """

    list_display = ["number", "title", "collection", "language", "verse_count", "pending_corrections"]
    list_filter = ["collection", "language"]
    search_fields = ["number", "title"]
    inlines = [VerseInline]
    readonly_fields = ["song_id", "collection", "number", "number_sort", "title", "language", "imported_at"]

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(
                n_verses=Count("verses", distinct=True),
                n_pending=Count(
                    "corrections",
                    filter=Q(corrections__status=Correction.Status.PENDING),
                    distinct=True,
                ),
            )
        )

    @admin.display(description="Verses", ordering="n_verses")
    def verse_count(self, obj):
        return obj.n_verses

    @admin.display(description="Pending", ordering="n_pending")
    def pending_corrections(self, obj):
        return obj.n_pending or ""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


# ----------------------------------------------------------- corrections ----


@admin.register(Correction)
class CorrectionAdmin(admin.ModelAdmin):
    list_display = ["hymn_number", "hymn_title", "where", "kind", "submitter_name", "status", "created_at"]
    list_filter = ["status", "kind", "created_at", "hymn__collection"]
    search_fields = ["hymn__number", "hymn__title", "submitter_name", "submitter_email", "note"]
    autocomplete_fields = ["hymn"]
    date_hierarchy = "created_at"
    actions = ["approve", "reject", "mark_applied"]

    readonly_fields = [
        "hymn",
        "verse",
        "kind",
        "diff",
        "original_body",
        "proposed_body",
        "note",
        "submitter_name",
        "submitter_email",
        "created_at",
        "submitted_ip",
        "user_agent",
    ]

    fieldsets = [
        ("The correction", {"fields": ["hymn", "verse", "kind", "diff", "note"]}),
        ("Raw text", {"classes": ["collapse"], "fields": ["original_body", "proposed_body"]}),
        ("From", {"fields": ["submitter_name", "submitter_email"]}),
        ("Review", {"fields": ["status", "reviewer_note", "reviewed_at"]}),
        ("Submission", {"classes": ["collapse"], "fields": ["created_at", "submitted_ip", "user_agent"]}),
    ]

    @admin.display(description="Hymn", ordering="hymn__number_sort")
    def hymn_number(self, obj):
        return obj.hymn.number

    @admin.display(description="Title", ordering="hymn__title")
    def hymn_title(self, obj):
        return obj.hymn.title

    @admin.display(description="Where")
    def where(self, obj):
        if not obj.verse:
            return "whole hymn"
        return f"{obj.verse.kind} {obj.verse.label or obj.verse.ordinal}"

    @admin.display(description="Before and after")
    def diff(self, obj):
        """
        The whole review, on one screen.

        Reviewing is the bottleneck in this workflow: if seeing what changed
        takes more than a glance, corrections pile up unread. So the changed
        lines are marked and the untouched ones are dimmed.
        """
        if not obj.proposed_body.strip():
            return format_html(
                '<p style="margin:0;color:#666">{}</p>',
                "No replacement text — this is a written report. See the note above.",
            )

        before = obj.original_body.splitlines()
        after = obj.proposed_body.splitlines()
        rows = []

        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, before, after).get_opcodes():
            if tag == "equal":
                for line in before[i1:i2]:
                    rows.append(("", line, line))
            elif tag == "replace":
                for offset in range(max(i2 - i1, j2 - j1)):
                    rows.append(
                        (
                            "changed",
                            before[i1 + offset] if i1 + offset < i2 else "",
                            after[j1 + offset] if j1 + offset < j2 else "",
                        )
                    )
            elif tag == "delete":
                rows.extend(("removed", line, "") for line in before[i1:i2])
            elif tag == "insert":
                rows.extend(("added", "", line) for line in after[j1:j2])

        palette = {
            "": ("#fff", "#fff", "#333"),
            "changed": ("#fff4e5", "#e6f4ea", "#000"),
            "removed": ("#fdecea", "#fafafa", "#000"),
            "added": ("#fafafa", "#e6f4ea", "#000"),
        }

        body = format_html_join(
            "",
            '<tr><td style="padding:2px 10px;background:{};color:{};white-space:pre-wrap;'
            'border-bottom:1px solid #eee">{}</td>'
            '<td style="padding:2px 10px;background:{};color:{};white-space:pre-wrap;'
            'border-bottom:1px solid #eee">{}</td></tr>',
            (
                (palette[tag][0], palette[tag][2], old or " ", palette[tag][1], palette[tag][2], new or " ")
                for tag, old, new in rows
            ),
        )

        return format_html(
            '<table style="border-collapse:collapse;width:100%;max-width:900px;'
            'font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13px">'
            '<thead><tr>'
            '<th style="text-align:left;padding:4px 10px;background:#f3f3f3;width:50%">In the hymnal now</th>'
            '<th style="text-align:left;padding:4px 10px;background:#f3f3f3;width:50%">Proposed</th>'
            "</tr></thead><tbody>{}</tbody></table>",
            body,
        )

    # -------------------------------------------------------- actions ----

    @admin.action(description="Approve — ready to apply to HymnsData.ts")
    def approve(self, request, queryset):
        updated = queryset.exclude(status=Correction.Status.APPLIED).update(
            status=Correction.Status.APPROVED, reviewed_at=timezone.now()
        )
        self.message_user(
            request,
            f"{updated} approved. Run `python manage.py export_corrections` for the text to paste "
            "into content/source/HymnsData.ts, then rebuild the app's hymnal.",
            messages.SUCCESS,
        )

    @admin.action(description="Reject")
    def reject(self, request, queryset):
        updated = queryset.update(status=Correction.Status.REJECTED, reviewed_at=timezone.now())
        self.message_user(request, f"{updated} rejected.")

    @admin.action(description="Mark as applied to the hymnal")
    def mark_applied(self, request, queryset):
        updated = queryset.update(status=Correction.Status.APPLIED, reviewed_at=timezone.now())
        self.message_user(request, f"{updated} marked as applied.")

    def has_add_permission(self, request):
        return False
