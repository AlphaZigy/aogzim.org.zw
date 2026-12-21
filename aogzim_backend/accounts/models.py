"""
Identity and access.

Two things worth knowing before reading further.

**The user model is custom, and keyed on email.** The specification's sign-in
is "church email + password", so email is the credential; there is no username
to invent, forget or collide. Swapping the user model is only possible on an
empty database, which is why it happens now.

**There are two permission systems in this project, deliberately.** Django's
own (`is_superuser`, `user_permissions`) governs the Django admin, which stays
as the maintenance and emergency tool. The Role/Permission tables below govern
the organiser portal API, because that is what needs a curated capability
catalogue and per-event scoping — neither of which Django's model expresses.
Nothing in the API consults Django's permissions; see `accounts/access.py`.
"""

import datetime
import hashlib
import re
import secrets

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone

from common.phone import try_normalise


class UserManager(BaseUserManager):
    """Creates users by email. There is no username field to supply."""

    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("A user must have an email address.")
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("is_active", True)
        if not extra["is_staff"] or not extra["is_superuser"]:
            raise ValueError("A superuser must have is_staff and is_superuser set.")
        return self._create(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(max_length=254, unique=True)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=40, blank=True)

    # Where the person comes from in the church. A ministry organiser's region
    # is what limits them to their own people; for everybody else these are
    # labels, used to find and group the team.
    region = models.ForeignKey(
        "org.Region",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="users",
    )
    ministry = models.ForeignKey(
        "org.Ministry",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="users",
        help_text="Empty for the national events team and administrators.",
    )

    is_active = models.BooleanField(
        default=True,
        help_text="Unset this to disable an account. Disabling is preferred to "
        "deleting, which would take the person's audit trail with it.",
    )
    is_staff = models.BooleanField(
        default=False, help_text="Whether this person may open the Django admin."
    )
    date_joined = models.DateTimeField(default=timezone.now)

    # Organisers and administrators sign in in two steps. Members never do, and
    # nothing forces a second factor on an account that has no portal access.
    two_factor_enabled = models.BooleanField(
        default=True, verbose_name="Require a 2FA code at sign-in"
    )

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["full_name", "email"]

    def __str__(self):
        return self.full_name or self.email

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        self.phone = try_normalise(self.phone) if self.phone else ""

        changed_password = self._password_is_changing(kwargs.get("update_fields"))
        super().save(*args, **kwargs)

        if changed_password:
            # A new password is the one signal that reliably means "somebody
            # else may have had this account". Every browser that had been
            # excused the second factor must earn it again.
            self.trusted_devices.filter(revoked_at__isnull=True).update(
                revoked_at=timezone.now()
            )

    def _password_is_changing(self, update_fields):
        """
        Whether this save alters the stored password hash.

        Costs one query, and only on a save that could touch the password —
        `update_fields=["last_login"]` runs on every single sign-in and must
        not pay for this.
        """
        if not self.pk:
            return False
        if update_fields is not None and "password" not in update_fields:
            return False
        stored = (
            type(self)
            ._base_manager.filter(pk=self.pk)
            .values_list("password", flat=True)
            .first()
        )
        return stored is not None and stored != self.password

    def get_full_name(self):
        return self.full_name or self.email

    def get_short_name(self):
        name = self.full_name or self.email
        return name.split()[0] if name.split() else name


class Permission(models.Model):
    """
    One granular capability, e.g. `payments.record_cash`.

    Rows are seeded from `accounts.permissions.CATALOGUE` by `seed_rbac`. The
    table exists so roles can be composed without a deploy; the catalogue
    exists so the set of capabilities the code enforces stays reviewable.
    """

    code = models.CharField(max_length=60, unique=True)
    label = models.CharField(max_length=150)
    group = models.CharField(max_length=60, blank=True)
    event_scoped = models.BooleanField(
        default=False,
        help_text="Whether holding this permission is limited to the events the "
        "user is assigned to.",
    )

    class Meta:
        ordering = ["group", "code"]

    def __str__(self):
        return self.code


class Role(models.Model):
    """A named set of permissions. A user holds one or more."""

    slug = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)

    all_events = models.BooleanField(
        default=False,
        verbose_name="Covers every event",
        help_text="On: this role's event-scoped permissions apply to all events, "
        "without per-event assignment — for a Super Administrator, or a Finance "
        "Officer reconciling the whole organisation. Off: the user only reaches "
        "events they have been assigned to.",
    )
    is_system = models.BooleanField(
        default=False,
        help_text="Created by seed_rbac. Its permissions are reset on every seed, "
        "so copy it rather than editing it.",
    )

    # Two kinds of role, never offered in the same list. A *system* role is
    # held by a person across the organisation (System Administrator, Overall
    # Treasurer). An *event* role is held on one event at a time, through that
    # event's team: the same person can be Treasurer at NYC and on the gate at
    # Winter School.
    SYSTEM = "system"
    EVENT = "event"
    KIND_CHOICES = [(SYSTEM, "System role"), (EVENT, "Event role")]
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default=SYSTEM)

    region_scoped = models.BooleanField(
        default=False,
        verbose_name="Limited to own region",
        help_text="On: within an event, the holder works only with people from "
        "their own region. For ministry organisers, who should never browse or "
        "export the national list.",
    )

    permissions = models.ManyToManyField(Permission, related_name="roles", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class UserRole(models.Model):
    """Who holds which role, and who said so."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="user_roles")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="user_roles")
    granted_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="roles_granted"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("user", "role")]
        ordering = ["role__name"]

    def __str__(self):
        return f"{self.user} - {self.role}"


# --------------------------------------------------------------- sign-in ----


def _hash(value):
    """
    SHA-256, for values that are already high-entropy random secrets.

    Deliberately not a password hash: these are 32-byte tokens with nothing to
    guess, and they are verified on every authenticated request, where a slow
    KDF would be a self-inflicted denial of service. The emailed 2FA *code* is
    six digits and therefore guessable, so that one does use a password hash.
    """
    return hashlib.sha256(value.encode()).hexdigest()


class LoginChallenge(models.Model):
    """
    Step one of a two-step sign-in, waiting for the emailed code.

    Holding this server-side is the point: the client is handed only an opaque
    challenge id, so a caller who never receives the email cannot progress, and
    the password is not re-sent in step two.
    """

    MAX_ATTEMPTS = 5

    # How many times one sign-in may ask for a fresh code. Each resend retires
    # the previous challenge and starts a new one with `attempts` back at zero,
    # so without a ceiling the five-attempt limit could be refreshed forever.
    # Four codes of five attempts is twenty guesses against a million.
    MAX_RESENDS = 3

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="login_challenges")
    challenge = models.CharField(max_length=64, unique=True, db_index=True)
    code_hash = models.CharField(max_length=128)

    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)

    # Retired by a resend, as opposed to `consumed_at` — used successfully.
    #
    # These were one field once, and conflating them is what made the resend
    # button useless: a challenge could not be told apart from one that had
    # already signed somebody in, so neither could be given a fresh code.
    superseded_at = models.DateTimeField(null=True, blank=True)

    # When the *first* challenge of this chain was created, carried forward by
    # every resend. This is what stops a challenge id becoming a permanent
    # password-free handle for having codes emailed: the whole chain dies a
    # fixed time after the password was actually entered.
    chain_started_at = models.DateTimeField(default=timezone.now)
    resends = models.PositiveSmallIntegerField(default=0)

    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"2FA for {self.user} at {self.created_at:%Y-%m-%d %H:%M}"

    @classmethod
    def start(cls, user, ip=None, user_agent="", previous=None):
        """
        Creates a challenge and returns it with the plain code to email.

        `previous` continues an existing chain rather than beginning one, so a
        resend inherits when the password was entered and how many codes have
        already been sent for it.
        """
        code = f"{secrets.randbelow(1000000):06d}"
        minutes = getattr(settings, "TWO_FACTOR_CODE_MINUTES", 10)
        now = timezone.now()
        challenge = cls.objects.create(
            user=user,
            challenge=secrets.token_urlsafe(32),
            code_hash=make_password(code),
            expires_at=now + datetime.timedelta(minutes=minutes),
            chain_started_at=previous.chain_started_at if previous else now,
            resends=previous.resends + 1 if previous else 0,
            ip=ip,
            user_agent=(user_agent or "")[:300],
        )
        return challenge, code

    @property
    def is_usable(self):
        return (
            self.consumed_at is None
            and self.superseded_at is None
            and self.attempts < self.MAX_ATTEMPTS
            and timezone.now() < self.expires_at
        )

    @property
    def can_resend(self):
        """
        Whether this challenge may be exchanged for a fresh code.

        Deliberately *not* `is_usable`. Expiry and a burnt attempt counter are
        the two states a person most needs a new code from — refusing them is
        what sent organisers back to re-typing their password, which is how
        passwords end up on sticky notes.

        What it does still refuse: a challenge already used to sign in, one
        already replaced by an earlier resend (no forking a chain into two live
        codes), and a chain that has had enough codes or has simply gone on too
        long since the password.
        """
        minutes = getattr(settings, "TWO_FACTOR_CHAIN_MINUTES", 30)
        return (
            self.consumed_at is None
            and self.superseded_at is None
            and self.resends < self.MAX_RESENDS
            and timezone.now() < self.chain_started_at + datetime.timedelta(minutes=minutes)
        )

    def verify(self, code):
        """
        Checks a submitted code, counting the attempt either way.

        Counting failures is what stops six digits being brute-forced:
        `is_usable` goes false at MAX_ATTEMPTS and the whole challenge has to
        be restarted from the password.
        """
        if not self.is_usable:
            return False
        self.attempts += 1
        ok = check_password((code or "").strip(), self.code_hash)
        if ok:
            self.consumed_at = timezone.now()
        self.save(update_fields=["attempts", "consumed_at"])
        return ok


class AccessTokenManager(models.Manager):
    def issue(self, user, ip=None, user_agent="", label=""):
        """Returns (instance, plain_token). The plain token is never stored."""
        plain = secrets.token_urlsafe(32)
        hours = getattr(settings, "AUTH_TOKEN_HOURS", 12)
        token = self.create(
            user=user,
            key_hash=_hash(plain),
            expires_at=timezone.now() + datetime.timedelta(hours=hours),
            ip=ip,
            user_agent=(user_agent or "")[:300],
            label=(label or "")[:100],
        )
        return token, plain

    def resolve(self, plain):
        """The live token for this string, or None. Never raises on garbage."""
        if not plain:
            return None
        return (
            self.select_related("user")
            .filter(key_hash=_hash(plain), revoked_at__isnull=True, expires_at__gt=timezone.now())
            .first()
        )


class AccessToken(models.Model):
    """
    A bearer token for the organiser portal.

    Stored as a hash, so a database dump does not hand out live sessions. It
    expires, and it can be revoked one device at a time — neither of which
    DRF's built-in single permanent token per user can do.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="access_tokens")
    key_hash = models.CharField(max_length=64, unique=True, db_index=True)
    label = models.CharField(max_length=100, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)

    objects = AccessTokenManager()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} until {self.expires_at:%Y-%m-%d %H:%M}"

    @property
    def is_live(self):
        return self.revoked_at is None and timezone.now() < self.expires_at

    def touch(self):
        """
        Records use, at most once a minute.

        Every authenticated request passes through here, and a write per
        request would make this the busiest table in the database for
        information nobody reads to the minute.
        """
        now = timezone.now()
        if self.last_used_at and (now - self.last_used_at).total_seconds() < 60:
            return
        self.last_used_at = now
        self.save(update_fields=["last_used_at"])

    def revoke(self):
        if self.revoked_at is None:
            self.revoked_at = timezone.now()
            self.save(update_fields=["revoked_at"])


# --------------------------------------------------------- trusted devices --

# Everything in a user agent that changes on its own: version numbers, build
# ids. A browser updating itself is not a new device, and re-challenging
# somebody every six weeks because Chrome went from 120 to 121 is the surest
# way to teach them that the code email is noise.
_VERSIONS = re.compile(r"[\d._]+")


def device_fingerprint(user_agent):
    """
    A coarse, version-free hash of the browser and platform.

    Not an identifier — the secret token below is what proves the device. This
    is a second, weaker check so that a stolen token replayed from a different
    browser or operating system still meets the second factor. It deliberately
    ignores versions, because the alternative is a false challenge on every
    automatic update.
    """
    return _hash(_VERSIONS.sub("", (user_agent or "").lower()))


def device_label(user_agent):
    """A name a person would recognise in a list of their own sessions."""
    agent = (user_agent or "").lower()

    if "iphone" in agent:
        platform = "iPhone"
    elif "ipad" in agent:
        platform = "iPad"
    elif "android" in agent:
        platform = "Android"
    elif "windows" in agent:
        platform = "Windows"
    elif "mac os" in agent or "macintosh" in agent:
        platform = "Mac"
    elif "linux" in agent:
        platform = "Linux"
    else:
        platform = "Unknown device"

    # Order matters: Edge and Opera both claim to be Chrome, and Chrome claims
    # to be Safari. Checking the impostors first is the whole trick.
    for needle, name in [
        ("edg/", "Edge"),
        ("opr/", "Opera"),
        ("firefox", "Firefox"),
        ("chrome", "Chrome"),
        ("safari", "Safari"),
    ]:
        if needle in agent:
            return f"{name} on {platform}"
    return platform


class TrustedDeviceManager(models.Manager):
    def trust(self, user, *, ip=None, user_agent=""):
        """
        Remembers this browser, and returns (instance, plain_token).

        The plain token is stored by the browser and sent with the next
        sign-in. Like the access token it is only ever kept here as a hash, so
        a database dump hands out no second factors.
        """
        plain = secrets.token_urlsafe(32)
        days = getattr(settings, "TRUSTED_DEVICE_DAYS", 30)
        device = self.create(
            user=user,
            key_hash=_hash(plain),
            fingerprint=device_fingerprint(user_agent),
            label=device_label(user_agent),
            expires_at=timezone.now() + datetime.timedelta(days=days),
            ip=ip,
            user_agent=(user_agent or "")[:300],
        )
        return device, plain

    def resolve(self, plain, user, user_agent=""):
        """
        The live trusted device for this token and this user, or None.

        Scoped to the user on purpose. A token is proof that *a* browser passed
        the second factor once; without this it would be proof for whichever
        account the sign-in form happened to name.
        """
        if not plain or user is None:
            return None

        device = self.filter(
            user=user,
            key_hash=_hash(plain),
            revoked_at__isnull=True,
            expires_at__gt=timezone.now(),
        ).first()

        if device is None:
            return None

        if device.fingerprint and device.fingerprint != device_fingerprint(user_agent):
            # The token is right but it is being presented by a different
            # browser or platform. Treat it as a new device and burn the token:
            # the honest case for this is rare, and the dishonest one is
            # exactly what the second factor is for.
            device.revoke()
            return None

        return device


class TrustedDevice(models.Model):
    """
    A browser that has already passed the second factor.

    Section 5 wants two-step sign-in; it does not want it seven times a week on
    the same laptop. A code emailed on every sign-in stops being a check and
    becomes a habit — people stop reading it, and the one time it arrives
    unexpectedly they approve it anyway.

    So the second factor is asked once per device and then remembered for
    `TRUSTED_DEVICE_DAYS`. The password is still required every time; this only
    skips the code. It is asked again when:

    * this browser has never been trusted, or the token has expired;
    * the browser or platform behind the token has changed;
    * the account's password has changed;
    * somebody signed out of every device, here or from Profile.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="trusted_devices")
    key_hash = models.CharField(max_length=64, unique=True, db_index=True)

    # A version-free hash of the browser and platform. See `device_fingerprint`.
    fingerprint = models.CharField(max_length=64, blank=True)
    label = models.CharField(max_length=100, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)

    objects = TrustedDeviceManager()

    class Meta:
        ordering = ["-last_used_at", "-created_at"]

    def __str__(self):
        return f"{self.label or 'Device'} for {self.user}"

    @property
    def is_live(self):
        return self.revoked_at is None and timezone.now() < self.expires_at

    def used(self):
        """
        Records a sign-in, and pushes the expiry out again.

        Rolling rather than fixed: "trusted for thirty days" should mean thirty
        days since you last used it, or somebody who signs in every morning is
        re-challenged monthly for no reason anybody can see.
        """
        days = getattr(settings, "TRUSTED_DEVICE_DAYS", 30)
        self.last_used_at = timezone.now()
        self.expires_at = self.last_used_at + datetime.timedelta(days=days)
        self.save(update_fields=["last_used_at", "expires_at"])

    def revoke(self):
        if self.revoked_at is None:
            self.revoked_at = timezone.now()
            self.save(update_fields=["revoked_at"])


# ------------------------------------------------------------ invitations ----
#
# Staff accounts only. Members never have an account: they register, check
# their status and pay on the public side without signing in. The people who
# sign in with a password — administrators, the national events team,
# treasurers and ministry organisers — join by invitation and nothing else.


class InvitationManager(models.Manager):
    def issue(self, invitation):
        """
        Gives `invitation` a fresh link and returns the raw token.

        Only the hash is stored, as with access tokens: the database holds
        nothing a reader could use to accept somebody else's invitation.
        Issuing again (a resend) replaces the token, so an earlier email's link
        stops working the moment a new one goes out.
        """
        raw = secrets.token_urlsafe(32)
        invitation.token_hash = _hash(raw)
        invitation.expires_at = timezone.now() + datetime.timedelta(
            days=getattr(settings, "INVITATION_DAYS", 7)
        )
        return raw

    def resolve(self, raw):
        """The open invitation behind a link, or None however it failed."""
        if not raw:
            return None
        invitation = (
            self.select_related("region", "ministry", "event", "event_role", "invited_by")
            .filter(token_hash=_hash(raw))
            .first()
        )
        if invitation is None or not invitation.is_open:
            return None
        return invitation


class Invitation(models.Model):
    """
    A staff member invited to the portal who has not finished joining yet.

    What they will be able to do is decided here, by the person inviting them,
    and applied only when they accept: their system roles, and optionally a
    role on one event's team. They choose their own password — nobody else
    ever knows it.

    Delivered by email for now. The channel is deliberately not part of the
    model: WhatsApp, when its template is approved, is a second sender, not a
    second kind of invitation.
    """

    email = models.EmailField(max_length=254)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=40, blank=True)
    region = models.ForeignKey(
        "org.Region", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    ministry = models.ForeignKey(
        "org.Ministry", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    system_roles = models.ManyToManyField(Role, blank=True, related_name="+")
    event = models.ForeignKey(
        "events.Event",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="invitations",
    )
    event_role = models.ForeignKey(
        Role, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()

    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    send_error = models.CharField(max_length=300, blank=True)

    accepted_at = models.DateTimeField(null=True, blank=True)
    accepted_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)

    objects = InvitationManager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["email"])]

    def __str__(self):
        return f"Invitation for {self.full_name} <{self.email}>"

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        self.phone = try_normalise(self.phone) if self.phone else ""
        super().save(*args, **kwargs)

    @property
    def is_open(self):
        return (
            self.accepted_at is None
            and self.revoked_at is None
            and self.expires_at > timezone.now()
        )

    @property
    def state(self):
        if self.accepted_at:
            return "accepted"
        if self.revoked_at:
            return "revoked"
        if self.expires_at <= timezone.now():
            return "expired"
        return "pending"
