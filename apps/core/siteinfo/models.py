from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models

from apps.core.siteinfo import defaults

IMAGE_TYPES = ['svg', 'png', 'jpg', 'jpeg', 'webp']
ICON_TYPES = ['ico', 'png', 'svg']
MAX_BYTES = 2 * 1024 * 1024


def _max_size(f):
    if f and getattr(f, 'size', 0) > MAX_BYTES:
        raise ValidationError('Keep the file under 2 MB.')


def _blank(default: str) -> str:
    return f'Leave empty to use the default: "{default}"' if default else 'Leave empty to leave it out.'


class SiteInformation(models.Model):
    """
    The site's high-level information in one record (edited in Django admin): name, subtitle, company, logos,
    the sign-in page texts and the notices in the footer of the sign-in and account pages.
    Any empty field uses the default (apps/core/siteinfo/defaults.py); read it through services.get_site_info().
    Texts may use {company}, {site_name} and {year}.
    """

    # identity
    site_name = models.CharField('Site name', max_length=80, blank=True,
                                 help_text=_blank(defaults.site_name()) + ' Shown in the sidebar, page titles and e-mails.')
    slogan = models.CharField('Subtitle', max_length=120, blank=True,
                              help_text=_blank(defaults.slogan()) + ' Shown under the site name.')
    company_name = models.CharField('Company', max_length=160, blank=True,
                                    help_text='The legal owner, used in the notices and the copyright line. Leave empty to use the site name.')
    logo = models.FileField('Logo', upload_to='site/', blank=True,
                            validators=[FileExtensionValidator(IMAGE_TYPES), _max_size],
                            help_text='SVG, PNG, JPG or WebP, square works best, under 2 MB. Leave empty for the built-in mark.')
    logo_dark = models.FileField('Logo for dark mode', upload_to='site/', blank=True,
                                 validators=[FileExtensionValidator(IMAGE_TYPES), _max_size],
                                 help_text='Optional: shown in dark mode instead of the logo.')
    favicon = models.FileField('Browser tab icon', upload_to='site/', blank=True,
                               validators=[FileExtensionValidator(ICON_TYPES), _max_size],
                               help_text='Optional .ico, .png or .svg. Leave empty to keep the current icons.')

    # sign-in page
    login_headline = models.CharField('Sign-in headline', max_length=200, blank=True,
                                      help_text=_blank(defaults.TEXTS['login_headline']))
    login_intro = models.TextField('Sign-in introduction', blank=True, help_text=_blank(defaults.TEXTS['login_intro']))
    sign_in_title = models.CharField('Sign-in box title', max_length=80, blank=True,
                                     help_text=_blank(defaults.TEXTS['sign_in_title']))
    sign_in_text = models.CharField('Sign-in box text', max_length=255, blank=True,
                                    help_text=_blank(defaults.TEXTS['sign_in_text']))
    support_email = models.EmailField('Support e-mail', blank=True,
                                      help_text='Optional: shown on the sign-in and password pages as "Need help?".')

    # footer of the sign-in and account pages
    security_notice = models.TextField('Security notice', blank=True,
                                       help_text='Leave empty for the default. The first, bold line of the footer.')
    legal_notice = models.TextField('Legal notice', blank=True,
                                    help_text='Leave empty for the default confidentiality notice. Shown after a bold "Legal Notice:". {company} is replaced by the company.')
    monitoring_notice = models.TextField('Monitoring notice', blank=True,
                                         help_text='Leave empty for the default notice that activity may be monitored.')
    copyright_start_year = models.PositiveSmallIntegerField('Copyright from', null=True, blank=True,
                                                            help_text='e.g. 2024 gives "© 2024 – this year". Leave empty for this year only.')
    copyright_text = models.CharField('Copyright text', max_length=160, blank=True,
                                      help_text=_blank(defaults.TEXTS['copyright_text']))
    terms_url = models.URLField('Terms of Use link', blank=True,
                                help_text='Optional: your own Terms of Use page. Empty: the built-in page with the text below.')
    terms_text = models.TextField('Terms of Use text', blank=True,
                                  help_text='The built-in Terms of Use page. Leave empty for the default. A line starting with "## " is a heading.')
    privacy_url = models.URLField('Privacy Policy link', blank=True,
                                  help_text='Optional: your own Privacy Policy page. Empty: the built-in page with the text below.')
    privacy_text = models.TextField('Privacy Policy text', blank=True,
                                    help_text='The built-in Privacy Policy page. Leave empty for the default. A line starting with "## " is a heading.')

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'site_information'
        verbose_name = 'Site information'
        verbose_name_plural = 'Site information'

    def save(self, *args, **kwargs):
        self.pk = 1          # one record only
        super().save(*args, **kwargs)

    def __str__(self):
        return self.site_name or defaults.site_name()
