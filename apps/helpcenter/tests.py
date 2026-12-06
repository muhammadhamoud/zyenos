from django.test import TestCase, override_settings
from django.urls import reverse

from apps.helpcenter import services as svc
from apps.helpcenter.markdown import plain, render
from apps.helpcenter.models import HelpArticle, SupportTicket


class MarkdownTests(TestCase):
    """The article body is written by the site owner but still rendered safely: HTML is escaped, links are checked."""

    def test_html_is_escaped(self):
        html, _ = render('<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>')
        self.assertNotIn('<script', html)
        self.assertNotIn('<img src=x', html)
        self.assertIn('&lt;script&gt;', html)

    def test_unsafe_links_dropped(self):
        # Unsafe targets stay as plain text, never a link or an image
        html, _ = render('[click](javascript:alert(1)) and ![x](data:image/png;base64,AAAA) [p](//evil.com) [q](/\\evil.com)')
        self.assertNotIn('<a ', html)
        self.assertNotIn('<img', html)
        html, _ = render('[ok](https://example.com/a) [mail](mailto:a@b.c) [in](/help/)')
        self.assertIn('href="https://example.com/a"', html)
        self.assertIn('href="mailto:a@b.c"', html)
        self.assertIn('href="/help/"', html)

    def test_quote_in_link_cannot_break_attribute(self):
        html, _ = render('[x](https://e.com/" onmouseover="alert(1))')
        self.assertNotIn('" onmouseover="', html)

    def test_headings_lists_and_toc(self):
        html, toc = render('## Start\n\nText **bold**\n\n### Detail\n\n- one\n- two\n\n1. a\n2. b')
        self.assertIn('<h2 id="start">Start</h2>', html)
        self.assertIn('<strong>bold</strong>', html)
        self.assertIn('<ul>', html)
        self.assertIn('<ol>', html)
        self.assertEqual([h['level'] for h in toc], [2, 3])

    def test_plain(self):
        self.assertEqual(plain('## Title\n\n**Hello** [world](https://x.y)'), 'Title Hello world')


class LinkTests(TestCase):
    def test_youtube_id(self):
        for url in ('https://www.youtube.com/watch?v=dQw4w9WgXcQ', 'https://youtu.be/dQw4w9WgXcQ?t=3',
                    'https://www.youtube.com/embed/dQw4w9WgXcQ', 'https://youtube.com/shorts/dQw4w9WgXcQ',
                    'https://m.youtube.com/watch?v=dQw4w9WgXcQ&list=x'):
            self.assertEqual(svc.youtube_id(url), 'dQw4w9WgXcQ', url)
        for url in ('', 'https://vimeo.com/123', 'https://evil.com/watch?v=dQw4w9WgXcQ', 'https://youtu.be/short',
                    'javascript:alert(1)'):
            self.assertIsNone(svc.youtube_id(url), url)
        self.assertTrue(svc.youtube_embed('https://youtu.be/dQw4w9WgXcQ').startswith('https://www.youtube-nocookie.com/embed/'))

    def test_presentation_embed(self):
        self.assertEqual(svc.presentation_embed('https://docs.google.com/presentation/d/abc/edit#slide=1'),
                         'https://docs.google.com/presentation/d/abc/embed?start=false&loop=false')
        self.assertIsNone(svc.presentation_embed('https://evil.example.com/slides'))
        self.assertIsNone(svc.presentation_embed('http://docs.google.com/presentation/d/abc/edit'))


@override_settings(ANGULAR_FRONTEND=False)   # these test the Django pages (the backup), not the redirect to /app/
class AccessAndTicketTests(TestCase):
    """Who sees what, and the ticket flow: create, reply, status changes, internal notes."""

    @classmethod
    def setUpTestData(cls):
        from apps.usermanagement.users.models import User
        cls.owner = User.objects.create_superuser(email='hc-owner@example.com', username='hc-owner', password='x')
        cls.alice = User.objects.create_user(email='hc-alice@example.com', username='hc-alice', password='x')
        cls.bob = User.objects.create_user(email='hc-bob@example.com', username='hc-bob', password='x')
        cls.draft = HelpArticle.objects.create(title='Hidden draft', slug='hc-test-draft', body='x', is_published=False)
        cls.live = HelpArticle.objects.create(title='Live guide', slug='hc-test-live', body='## Hi\n\ntext')

    def test_drafts_only_for_the_site_owner(self):
        self.assertFalse(svc.visible_articles(self.alice).filter(pk=self.draft.pk).exists())
        self.assertTrue(svc.visible_articles(self.alice).filter(pk=self.live.pk).exists())
        self.assertTrue(svc.visible_articles(self.owner).filter(pk=self.draft.pk).exists())
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(reverse('help:article', args=[self.draft.slug])).status_code, 404)
        self.assertEqual(self.client.get(reverse('help:article', args=[self.live.slug])).status_code, 200)

    def test_only_the_site_owner_manages_content(self):
        self.client.force_login(self.alice)
        self.assertNotEqual(self.client.get(reverse('help:manage')).status_code, 200)
        self.assertNotEqual(self.client.post(reverse('help:preview'), {'body': 'x'}).status_code, 200)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse('help:manage')).status_code, 200)
        r = self.client.post(reverse('help:preview'), {'body': '<b>x</b> **y**'})
        self.assertContains(r, '&lt;b&gt;')
        self.assertContains(r, '<strong>y</strong>')

    def test_ticket_flow(self):
        self.client.force_login(self.alice)
        r = self.client.post(reverse('help:ticket-new'), {
            'subject': 'Budget column is empty', 'category': 'data', 'priority': 'normal',
            'body': 'For one hotel since Monday.', 'page_url': '/analytics/'})
        t = SupportTicket.objects.get(subject='Budget column is empty')
        self.assertRedirects(r, t.get_absolute_url(), fetch_redirect_response=False)
        self.assertEqual(t.requester, self.alice)
        self.assertEqual(t.status, 'open')

        # Another user cannot see it
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(t.get_absolute_url()).status_code, 404)

        # Support replies (ticket waits on the requester) and adds an internal note
        self.client.force_login(self.owner)
        self.client.post(t.get_absolute_url(), {'action': 'reply', 'body': 'Which hotel?'})
        self.client.post(t.get_absolute_url(), {'action': 'reply', 'body': 'Secret note', 'internal': 'on'})
        t.refresh_from_db()
        self.assertEqual(t.status, 'waiting')

        # The requester never sees the internal note; replying puts the ticket back to open
        self.client.force_login(self.alice)
        r = self.client.get(t.get_absolute_url())
        self.assertContains(r, 'Which hotel?')
        self.assertNotContains(r, 'Secret note')
        self.client.post(t.get_absolute_url(), {'action': 'reply', 'body': 'DXBJV'})
        t.refresh_from_db()
        self.assertEqual(t.status, 'open')

        # A requester may resolve, but not set other statuses
        self.client.post(t.get_absolute_url(), {'action': 'status', 'status': 'in_progress'})
        t.refresh_from_db()
        self.assertEqual(t.status, 'open')
        self.client.post(t.get_absolute_url(), {'action': 'status', 'status': 'resolved'})
        t.refresh_from_db()
        self.assertEqual(t.status, 'resolved')
        self.assertIsNotNone(t.resolved_at)

    def test_page_url_must_be_local(self):
        # A link to another site is dropped (the ticket is still sent)
        self.client.force_login(self.alice)
        for i, url in enumerate(('https://evil.example.com/', '//evil.example.com/', '/\\evil.example.com/')):
            self.client.post(reverse('help:ticket-new'), {
                'subject': f'Bad page {i}', 'category': 'question', 'priority': 'normal', 'body': 'x', 'page_url': url})
            self.assertEqual(SupportTicket.objects.get(subject=f'Bad page {i}').page_url, '')


class UploadTests(TestCase):
    def test_article_file_type_checked(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.helpcenter.forms import ArticleForm
        data = {'title': 'File test', 'kind': 'material', 'body': 'x', 'sort_order': 0}
        bad = ArticleForm(data, {'attachment': SimpleUploadedFile('run.exe', b'MZ')})
        self.assertFalse(bad.is_valid())
        self.assertIn('attachment', bad.errors)
        good = ArticleForm(data, {'attachment': SimpleUploadedFile('guide.pdf', b'%PDF-1.4')})
        self.assertTrue(good.is_valid(), good.errors)
