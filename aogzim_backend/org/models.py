"""
Church structure: regions, the assemblies within them, and the ministries.

These are reference data, not event data — the same list serves every event,
which is what makes "how many delegates came from Masvingo Region?" answerable
across years. Registrations point at rows here rather than storing typed-in
text, because free text does not aggregate: "Mashava", "mashava" and "Mashava
Assembly" are three regions in a report and one in reality.
"""

from django.db import models
from django.utils.text import slugify


class Region(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=110, unique=True, blank=True)
    code = models.CharField(max_length=20, blank=True, help_text="Optional short code.")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:110]
        super().save(*args, **kwargs)


class Ministry(models.Model):
    """
    A ministry of the church — Youth, Mothers, Men, Girls, Children's Church.

    A ministry owns events (the National Youth Convention belongs to Youth)
    and has organisers of its own, who work alongside the national events
    team. Like regions, ministries are data that an administrator manages, not
    a list in code: `seed_ministries` only puts the starting set in place.
    """

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=110, unique=True, blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(
        default=True,
        help_text="Off retires the ministry: it disappears from the lists while "
        "events and people that already name it keep reporting correctly.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "ministries"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:110]
        super().save(*args, **kwargs)


class Assembly(models.Model):
    """A local church. Names repeat across regions, so it is unique per region."""

    region = models.ForeignKey(Region, on_delete=models.PROTECT, related_name="assemblies")
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=160, blank=True)
    town = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["region__name", "name"]
        unique_together = [("region", "name")]
        verbose_name_plural = "assemblies"

    def __str__(self):
        return f"{self.name} ({self.region.name})"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:160]
        super().save(*args, **kwargs)
