from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand

from apps.usermanagement.profiles.avatars import AVATAR_EXT, delete_file, make_avatar_thumbnail
from apps.usermanagement.profiles.models import Profile


class Command(BaseCommand):
    help = 'Replace avatars uploaded before thumbnails existed with 256 px WebP thumbnails (dry run unless --commit).'

    def add_arguments(self, parser):
        parser.add_argument('--commit', action='store_true', help='Write thumbnails and delete the originals.')

    def handle(self, *args, **options):
        done = 0
        for profile in Profile.objects.exclude(avatar='').exclude(avatar__isnull=True):
            name = profile.avatar.name
            if name.endswith(f'.{AVATAR_EXT}'):
                continue
            try:
                size = profile.avatar.size
                with profile.avatar.open('rb') as original:
                    thumbnail = make_avatar_thumbnail(original)
            except (FileNotFoundError, ValidationError) as error:
                self.stdout.write(self.style.WARNING(f'{profile.user.email}: {name} skipped ({error})'))
                continue
            self.stdout.write(f'{profile.user.email}: {name} ({size:,} bytes) -> {len(thumbnail):,} bytes')
            if options['commit']:
                old = profile.avatar
                profile.avatar = None
                delete_file(old)
                profile.avatar.save(f'{profile.user_id}_{thumbnail.name}', thumbnail, save=True)
            done += 1
        verb = 'converted' if options['commit'] else 'would be converted (dry run, add --commit)'
        self.stdout.write(self.style.SUCCESS(f'{done} avatar(s) {verb}.'))
