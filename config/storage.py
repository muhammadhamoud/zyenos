"""
Static files storage: WhiteNoise's compressed, hashed files (collectstatic), with two safety nets.

- static/src/ holds build inputs (the Tailwind sources: `@import "tailwindcss"` means something only to the Tailwind
  CLI). They are never served, so collectstatic does not post-process them; otherwise one unknown @import or url()
  stops collectstatic before it writes the manifest, and every page fails with "Missing staticfiles manifest entry".
- manifest_strict = False: a file missing from the manifest (e.g. collectstatic not run after a deploy) is served
  under its plain name instead of breaking the whole page.
"""

from whitenoise.storage import CompressedManifestStaticFilesStorage

SKIP_PREFIXES = ('src/',)


class StaticStorage(CompressedManifestStaticFilesStorage):
    manifest_strict = False

    def post_process(self, paths, dry_run=False, **options):
        kept = {name: value for name, value in paths.items() if not name.replace(chr(92), '/').startswith(SKIP_PREFIXES)}
        yield from super().post_process(kept, dry_run=dry_run, **options)
