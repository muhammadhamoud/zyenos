from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.text import slugify

from apps.core.common.forms import StyledFormMixin
from apps.helpcenter import services as svc
from apps.helpcenter.models import HelpArticle, HelpCategory, SupportTicket


class ArticleForm(StyledFormMixin, forms.ModelForm):
    remove_attachment = forms.BooleanField(required=False, label='Remove the current file')

    class Meta:
        model = HelpArticle
        fields = ['title', 'kind', 'category', 'summary', 'body', 'video_url', 'embed_url', 'attachment', 'duration',
                  'tags', 'audience_roles', 'is_featured', 'is_published', 'sort_order', 'published_at', 'slug']
        widgets = {
            'body': forms.Textarea(attrs={'rows': 18, 'class': 'help-editor', 'spellcheck': 'true'}),
            'summary': forms.Textarea(attrs={'rows': 2}),
            'published_at': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
        }
        labels = {'video_url': 'YouTube video', 'embed_url': 'Presentation link', 'attachment': 'File (PDF, PowerPoint, …)',
                  'is_featured': 'Show on the help center home', 'is_published': 'Published'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = HelpCategory.objects.filter(is_active=True)
        self.fields['category'].empty_label = 'No topic'
        self.fields['category'].label = 'Topic'
        self.fields['slug'].required = False
        self.fields['slug'].help_text = 'Web address of the article; leave empty to make it from the title.'
        self.fields['published_at'].required = False
        self.fields['published_at'].help_text = 'Empty means now. A later date keeps it hidden until then.'

    def clean_video_url(self):
        url = self.cleaned_data.get('video_url', '').strip()
        if url and not svc.youtube_id(url):
            raise ValidationError('Use a YouTube link, e.g. https://www.youtube.com/watch?v=… or https://youtu.be/…')
        return url

    def clean_embed_url(self):
        url = self.cleaned_data.get('embed_url', '').strip()
        if url and not svc.embed_allowed(url):
            raise ValidationError('Only https links from Google Slides, OneDrive / SharePoint or Canva can be shown in the page. '
                                  'Upload the file instead, or add the link in the text.')
        return url

    def clean_attachment(self):
        f = self.cleaned_data.get('attachment')
        if isinstance(f, UploadedFile):   # a new upload (an existing file comes back as the stored FieldFile)
            svc.check_upload(f, max_mb=max(50, svc.settings.HELP_MAX_UPLOAD_MB))
        return f

    def clean(self):
        data = super().clean()
        slug = slugify(data.get('slug') or data.get('title') or '')[:170] or 'article'
        base, n = slug, 2
        while HelpArticle.objects.filter(slug=slug).exclude(pk=self.instance.pk).exists():
            slug, n = f'{base}-{n}', n + 1
        data['slug'] = slug
        if not data.get('published_at'):
            data['published_at'] = self.instance.published_at if self.instance.pk else timezone.now()
        kind = data.get('kind')
        if kind == HelpArticle.Kind.TUTORIAL and not data.get('video_url'):
            self.add_error('video_url', 'A video tutorial needs a YouTube link.')
        return data


class CategoryForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = HelpCategory
        fields = ['name', 'description', 'icon', 'color', 'sort_order', 'is_active']

    def save(self, commit=True):
        obj = super().save(commit=False)
        if not obj.slug:
            base = slugify(obj.name)[:80] or 'category'
            slug, n = base, 2
            while HelpCategory.objects.filter(slug=slug).exclude(pk=obj.pk).exists():
                slug, n = f'{base}-{n}', n + 1
            obj.slug = slug
        if commit:
            obj.save()
        return obj


class TicketForm(StyledFormMixin, forms.ModelForm):
    body = forms.CharField(label='Describe the request', widget=forms.Textarea(attrs={'rows': 7}),
                           help_text='What did you try, what did you expect, and what happened? Include dates and properties.')
    attachment = forms.FileField(required=False, label='Screenshot or file (optional)')

    class Meta:
        model = SupportTicket
        fields = ['subject', 'category', 'priority', 'property', 'page_url']
        labels = {'page_url': 'Page it is about (optional)', 'property': 'Property (optional)'}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.core.common.access import get_accessible_properties
        self.fields['property'].queryset = get_accessible_properties(user).order_by('name') if user else self.fields['property'].queryset.none()
        self.fields['property'].required = False

    def clean_attachment(self):
        f = self.cleaned_data.get('attachment')
        svc.check_upload(f)
        return f

    def clean_page_url(self):
        url = (self.cleaned_data.get('page_url') or '').strip()
        # Only a page of this site: browsers read //host and /\host as another site.
        return url if url.startswith('/') and url[1:2] not in ('/', '\\') else ''


class ReplyForm(StyledFormMixin, forms.Form):
    body = forms.CharField(label='Reply', widget=forms.Textarea(attrs={'rows': 4, 'placeholder': 'Write a reply…'}))
    attachment = forms.FileField(required=False, label='Attach a file')
    internal = forms.BooleanField(required=False, label='Internal note (support team only)')

    def clean_attachment(self):
        f = self.cleaned_data.get('attachment')
        svc.check_upload(f)
        return f
