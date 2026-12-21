"""
The Django admin for identity and access.

This is the maintenance door, not the organiser portal. It exists so a
superuser can create the first accounts, fix a role that locked everyone out,
and read the sign-in history — the things you need before or instead of the
React application.
"""

from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import AdminPasswordChangeForm
from django.utils.html import format_html

from .access import forget
from .models import AccessToken, LoginChallenge, Permission, Role, User, UserRole


class UserCreationForm(forms.ModelForm):
    """Django's own assumes a username field; this one asks for an email."""

    password1 = forms.CharField(label="Password", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Password again", widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ["email", "full_name", "phone"]

    def clean_password2(self):
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")
        if password1 and password2 and password1 != password2:
            raise forms.ValidationError("The two passwords do not match.")
        return password2

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class UserChangeForm(forms.ModelForm):
    """
    Shows the password as a link to the change form, never as an editable box.

    Django's default does the same thing, and the reason is worth keeping:
    a plain field here would let an administrator paste a hash in and lock the
    account, or read one out.
    """

    password = forms.CharField(
        label="Password",
        required=False,
        help_text='Stored hashed. Use the "change password" form to set a new one.',
        widget=forms.PasswordInput(render_value=False),
    )

    class Meta:
        model = User
        fields = "__all__"

    def clean_password(self):
        return self.initial.get("password")


class UserRoleInline(admin.TabularInline):
    model = UserRole
    fk_name = "user"
    extra = 1
    autocomplete_fields = ["role"]
    verbose_name_plural = "Roles"


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    add_form = UserCreationForm
    form = UserChangeForm
    change_password_form = AdminPasswordChangeForm
    model = User

    list_display = ["email", "full_name", "role_list", "two_factor_enabled", "is_active", "is_staff"]
    list_filter = ["is_active", "is_staff", "is_superuser", "two_factor_enabled", "user_roles__role"]
    search_fields = ["email", "full_name", "phone"]
    ordering = ["full_name"]
    inlines = [UserRoleInline]

    fieldsets = [
        (None, {"fields": ["email", "password"]}),
        ("Person", {"fields": ["full_name", "phone"]}),
        (
            "Access",
            {
                "fields": ["is_active", "two_factor_enabled", "is_staff", "is_superuser"],
                "description": (
                    "Roles are set below and govern the organiser portal. "
                    "<b>Staff status</b> and <b>superuser status</b> govern this "
                    "admin site only — they are two different systems, and a "
                    "portal user does not need either."
                ),
            },
        ),
        ("Django permissions (this admin only)", {"fields": ["groups", "user_permissions"], "classes": ["collapse"]}),
        ("Dates", {"fields": ["last_login", "date_joined"], "classes": ["collapse"]}),
    ]

    add_fieldsets = [
        (
            None,
            {
                "classes": ["wide"],
                "fields": ["email", "full_name", "phone", "password1", "password2"],
            },
        ),
    ]

    @admin.display(description="Roles")
    def role_list(self, user):
        names = [user_role.role.name for user_role in user.user_roles.all()]
        return ", ".join(names) if names else format_html('<span style="color:#999">{}</span>', "none")

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # Roles are cached for a minute; clear immediately so a revoked role
        # is not still in force while an administrator watches.
        forget(form.instance)


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ["name", "all_events", "permission_count", "user_count", "is_system"]
    list_filter = ["all_events", "is_system"]
    search_fields = ["name", "slug", "description"]
    prepopulated_fields = {"slug": ["name"]}
    filter_horizontal = ["permissions"]
    readonly_fields = ["is_system", "created_at"]

    @admin.display(description="Permissions")
    def permission_count(self, role):
        return role.permissions.count()

    @admin.display(description="Users")
    def user_count(self, role):
        return role.user_roles.count()

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        for user_role in form.instance.user_roles.select_related("user"):
            forget(user_role.user)


@admin.register(Permission)
class PermissionAdmin(admin.ModelAdmin):
    list_display = ["code", "label", "group", "event_scoped"]
    list_filter = ["group", "event_scoped"]
    search_fields = ["code", "label"]

    def has_add_permission(self, request):
        # The catalogue in accounts/permissions.py is the source of truth, and
        # a code typed in here would be a permission nothing ever checks.
        return False


@admin.register(AccessToken)
class AccessTokenAdmin(admin.ModelAdmin):
    list_display = ["user", "created_at", "expires_at", "last_used_at", "state", "ip"]
    list_filter = ["created_at", "expires_at"]
    search_fields = ["user__email", "user__full_name", "ip"]
    readonly_fields = [
        field.name for field in AccessToken._meta.fields if field.name != "id"
    ]
    actions = ["revoke_selected"]

    @admin.display(description="State")
    def state(self, token):
        if token.revoked_at:
            return "revoked"
        return "live" if token.is_live else "expired"

    def has_add_permission(self, request):
        return False

    @admin.action(description="Revoke the selected sessions")
    def revoke_selected(self, request, queryset):
        count = 0
        for token in queryset:
            if token.revoked_at is None:
                token.revoke()
                count += 1
        self.message_user(request, f"{count} session(s) revoked.")


@admin.register(LoginChallenge)
class LoginChallengeAdmin(admin.ModelAdmin):
    """
    Read-only, and here for one question: is someone being attacked?

    A run of challenges against one account, or a rising attempt count, is
    what that looks like.
    """

    list_display = ["user", "created_at", "attempts", "consumed_at", "expires_at", "ip"]
    list_filter = ["created_at"]
    search_fields = ["user__email", "ip"]
    readonly_fields = [
        field.name for field in LoginChallenge._meta.fields if field.name != "id"
    ]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
