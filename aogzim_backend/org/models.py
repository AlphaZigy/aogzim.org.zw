"""
Church structure: regions and the assemblies within them.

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
