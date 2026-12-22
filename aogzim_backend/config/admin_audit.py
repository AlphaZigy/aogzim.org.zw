"""
Every change made in the system console goes into the audit log.

The developer is the one person who can change anything, money included,
because somebody has to be able to test and repair the live system. That
is only acceptable if it cannot happen quietly. So every add, change, delete
and bulk action made here is written to the chained audit log, with:

- what changed, field by field, old value and new;
- for a delete, everything the record held, so nothing is lost with it;
- a reason, which a change or delete cannot be saved without.

Entries are tagged `admin.*`, attached to the record's event where it has one,
and so appear in that event's history in the portal next to everything else —
the events team and the treasurer see them there.

This is applied to every model registered with the console (see
admin_site.py), including ones added later, so nobody has to remember to.
"""

import dataclasses
import functools

from django import forms
from django.contrib import messages
from django.contrib.admin.options import ActionLocation
from django.http import HttpResponseRedirect

from audit.record import _plain, record

REASON = "audit_reason"

# Never written into the log, even as "old → new": a hash in the audit log
# is still a hash someone could try to crack.
SECRET_FIELDS = {"password", "token_hash", "code_hash", "secret", "key_hash"}


def _reason(request):
    return (request.POST.get(REASON) or "").strip()


def _event_of(obj):
    """The event a record belongs to, so the entry shows in that event's history."""
    from events.models import Event

    if isinstance(obj, Event):
        return obj
    event = getattr(obj, "event", None)
    return event if isinstance(event, Event) else None


def _value(obj, field):
    if field.name in SECRET_FIELDS:
        return "(hidden)"
    if field.many_to_many:
        if obj.pk is None:
            return []
        return sorted(str(item) for item in getattr(obj, field.name).all())
    value = field.value_from_object(obj)
    if field.is_relation and value is not None:
        related = getattr(obj, field.name, None)
        return f"{related} (#{value})" if related is not None else f"#{value}"
    return _plain(value)


def snapshot(obj):
    """Everything a record holds, as plain values: what a delete would lose."""
    return {
        field.name: _value(obj, field)
        for field in obj._meta.concrete_fields
    }


def _sentence(request, verb, obj, detail, reason):
    who = request.user.get_full_name() or request.user.email
    text = f"System administrator {who} {verb} {obj._meta.verbose_name} “{obj}”"
    if detail:
        text += f": {detail}"
    if reason:
        text += f". Reason: {reason}"
    return text[:300]


class AuditedAdmin:
    """Mixed into every ModelAdmin the console registers."""

    delete_confirmation_template = "admin/audited_delete_confirmation.html"
    delete_selected_confirmation_template = "admin/audited_delete_selected_confirmation.html"

    # --- the reason box ---------------------------------------------------

    def _can_edit(self, request, obj):
        if obj is None:
            return self.has_add_permission(request)
        return self.has_change_permission(request, obj)

    def get_form(self, request, obj=None, change=False, **kwargs):
        # The reason is not a model field, so it must not reach the model form
        # factory: it is added to the finished form class below instead.
        if "fields" not in kwargs:
            fieldsets = self.get_fieldsets(request, obj)
            kwargs["fields"] = [
                name
                for _title, options in fieldsets
                for name in _flatten(options.get("fields", ()))
            ]
        if kwargs["fields"] is not None:
            kwargs["fields"] = [name for name in kwargs["fields"] if name != REASON]
        form = super().get_form(request, obj, change=change, **kwargs)
        reason = forms.CharField(
            label="Reason for this change",
            required=obj is not None,
            max_length=200,
            widget=forms.TextInput(attrs={"size": 80}),
            help_text=(
                "Recorded in the audit log with exactly what changed, and shown to "
                "the events team. Required for a change; optional when adding."
            ),
        )
        return type(form.__name__, (form,), {REASON: reason})

    def get_fieldsets(self, request, obj=None):
        fieldsets = [
            (title, {**options, "fields": [f for f in _flatten(options.get("fields", ())) if f != REASON]})
            for title, options in super().get_fieldsets(request, obj)
        ]
        if self._can_edit(request, obj):
            fieldsets.append(("Audit", {"fields": [REASON]}))
        return fieldsets

    # --- capturing what changed -------------------------------------------

    def save_model(self, request, obj, form, change):
        if change:
            before = type(obj)._default_manager.filter(pk=obj.pk).first()
            request._audit_before = snapshot(before) if before is not None else {}
            request._audit_changed = [
                name for name in form.changed_data if name != REASON
            ]
        super().save_model(request, obj, form, change)

    def save_formset(self, request, form, formset, change):
        """Rows edited under this record — a payment's items, say — are logged too."""
        notes = getattr(request, "_audit_inlines", [])
        edited = []
        for inline_form in formset.forms:
            instance = inline_form.instance
            if instance.pk is None or not inline_form.has_changed():
                continue
            # Read back from the database: validation has already copied the
            # submitted values onto the form's instance.
            stored = type(instance)._default_manager.filter(pk=instance.pk).first()
            if stored is None:
                continue
            if formset.can_delete and formset._should_delete_form(inline_form):
                notes.append({"removed": str(stored), "values": snapshot(stored)})
            else:
                edited.append((instance, snapshot(stored), list(inline_form.changed_data)))

        super().save_formset(request, form, formset, change)

        for instance, before, changed in edited:
            after = snapshot(instance)
            fields = {
                name: [before.get(name), after.get(name)]
                for name in changed
                if name in after and before.get(name) != after.get(name)
            }
            if fields:
                notes.append({"row": str(instance), "fields": fields})
        for new in getattr(formset, "new_objects", []):
            notes.append({"added": str(new), "values": snapshot(new)})
        request._audit_inlines = notes

    # --- writing the entries ----------------------------------------------

    def log_addition(self, request, obj, message):
        result = super().log_addition(request, obj, message)
        reason = _reason(request)
        record(
            "admin.add",
            _sentence(request, "added", obj, "", reason),
            request=request,
            event=_event_of(obj),
            target=obj,
            changes={"values": snapshot(obj), "reason": reason, "inlines": getattr(request, "_audit_inlines", [])},
        )
        return result

    def log_change(self, request, obj, message):
        result = super().log_change(request, obj, message)
        reason = _reason(request) or "(none given)"
        before = getattr(request, "_audit_before", None)
        changed = getattr(request, "_audit_changed", None)
        after = snapshot(obj)
        if before is not None and changed is not None:
            fields = {
                name: [before.get(name), after.get(name)]
                for name in changed
                if name in after and before.get(name) != after.get(name)
            }
        else:
            # Changed without the form (a list edit, a password reset): the
            # admin's own message is all there is.
            fields = {}
        inlines = getattr(request, "_audit_inlines", [])
        detail = ", ".join(fields) or (_message_text(message) if not inlines else "rows below it")
        record(
            "admin.change",
            _sentence(request, "changed", obj, detail, reason),
            request=request,
            event=_event_of(obj),
            target=obj,
            changes={"fields": fields, "reason": reason, "inlines": inlines, "message": _message_text(message)},
        )
        return result

    def log_deletions(self, request, queryset):
        result = super().log_deletions(request, queryset)
        reason = _reason(request)
        for obj in queryset:
            record(
                "admin.delete",
                _sentence(request, "deleted", obj, "", reason),
                request=request,
                event=_event_of(obj),
                target=obj,
                changes={"values": snapshot(obj), "reason": reason},
            )
        return result

    # --- a delete needs a reason ------------------------------------------

    def delete_view(self, request, object_id, extra_context=None):
        if request.method == "POST" and request.POST.get("post") and not _reason(request):
            messages.error(request, "Give a reason for the delete. It is kept in the audit log.")
            return HttpResponseRedirect(request.get_full_path())
        return super().delete_view(request, object_id, extra_context)

    # --- bulk actions -----------------------------------------------------

    def get_actions(self, request, action_location=ActionLocation.CHANGE_LIST):
        actions = super().get_actions(request, action_location=action_location)
        return {
            name: dataclasses.replace(action, func=_audited_action(action.func, name, action.description))
            for name, action in actions.items()
        }


def _audited_action(func, name, description):
    @functools.wraps(func)
    def run(modeladmin, request, queryset):
        if name == "delete_selected":
            # Deletes are logged one by one in log_deletions; here only the
            # reason is enforced, on the confirming POST.
            if request.POST.get("post") and not _reason(request):
                messages.error(request, "Give a reason for the delete. Nothing was deleted.")
                return None
            return func(modeladmin, request, queryset)
        labels = [str(obj) for obj in queryset[:50]]
        count = queryset.count()
        response = func(modeladmin, request, queryset)
        opts = queryset.model._meta
        who = request.user.get_full_name() or request.user.email
        record(
            "admin.action",
            f"System administrator {who} ran “{description}” on {count} "
            f"{opts.verbose_name if count == 1 else opts.verbose_name_plural}"[:300],
            request=request,
            changes={"action": name, "count": count, "records": labels},
        )
        return response

    return run


def _flatten(fields):
    for item in fields:
        if isinstance(item, (list, tuple)):
            yield from item
        else:
            yield item


def _message_text(message):
    """The admin's change message is JSON or plain text; either reads as text."""
    if isinstance(message, list):
        parts = []
        for part in message:
            for verb, detail in part.items():
                names = detail.get("fields") or [detail.get("name", "")]
                parts.append(f"{verb} {', '.join(str(n) for n in names if n)}".strip())
        return "; ".join(parts)
    return str(message or "")
