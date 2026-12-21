"""
Static file storage that survives a half-finished deploy.

WhiteNoise's manifest storage hashes every collected file and records the
mapping in `staticfiles.json`, which is what lets the admin's CSS be served
with a far-future cache header. The catch is the default posture on a name it
cannot find: `ManifestFilesMixin` raises `ValueError`.

`{% static %}` is evaluated while a template renders, and the very first line
of the admin's base template asks for `admin/css/base.css`. So on a deploy
where `collectstatic` has not run — or ran before a change that added a file —
every admin page answers 500, while the JSON API carries on perfectly well
because it renders no templates. The one part of the site you would visit to
work out what is wrong is the part that is down, and the traceback names a
stylesheet rather than the missing deploy step.

Turning strictness off trades a hard failure for a visible one: the URL falls
back to the unhashed name, the page renders, and the styling is missing in the
obvious way that section 9 of DEPLOY.md describes. `collectstatic` is still
required — this only decides how the omission announces itself.
"""

from whitenoise.storage import CompressedManifestStaticFilesStorage


class ForgivingManifestStaticFilesStorage(CompressedManifestStaticFilesStorage):
    """Manifest storage that serves an unhashed URL rather than raising."""

    # Off so that a name missing from the manifest is hashed from the file on
    # disk instead of raising — which is the right answer when the manifest is
    # merely stale, because the URL still points at the real collected file.
    manifest_strict = False

    def stored_name(self, name):
        """
        The hashed name, or the plain one when nothing can be hashed.

        With the manifest absent *and* the file uncollected there is nothing
        left to compute a hash from, and the base class says so with a
        `ValueError`. That is a reasonable thing to tell a deploy script and a
        terrible thing to tell somebody opening the admin, so the plain name is
        served instead: the page renders, the stylesheet 404s, and the fix is
        the one DEPLOY.md already names.
        """
        try:
            return super().stored_name(name)
        except ValueError:
            return self.clean_name(name)
