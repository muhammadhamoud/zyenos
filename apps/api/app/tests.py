"""The Angular app's API (/api/app/) and the /app/ page: sign-in, CSRF, scope switching, Dashboard."""

from django.test import Client, TestCase, override_settings


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from apps.properties.core.models import Organization, Property
        from apps.usermanagement.users.models import User
        cls.owner = User.objects.create_superuser(email='owner@example.com', username='owner', password='x')
        org = Organization.objects.create(name='API Org', slug='api-org', code='APIORG')
        cls.p1 = Property.objects.create(organization=org, code='P1', name='First Hotel', resort='AAA1')
        cls.p2 = Property.objects.create(organization=org, code='P2', name='Second Hotel', resort='AAA2')

    def client_for(self, user, csrf=True):
        c = Client(enforce_csrf_checks=csrf)
        c.force_login(user)
        return c

    def test_signed_out(self):
        c = Client()
        self.assertEqual(c.get('/api/app/bootstrap/').status_code, 403)
        r = c.get('/dashboard')
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r['Location'], '/login?next=%2Fdashboard')

    def test_bootstrap(self):
        c = self.client_for(self.owner)
        r = c.get('/api/app/bootstrap/')
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data['user']['email'], 'owner@example.com')
        self.assertTrue(data['user']['is_site_owner'])
        self.assertEqual(data['links']['property_create'], '/properties/new')   # opens inside the app
        self.assertIn('csrftoken', c.cookies)
        from apps.api.app.navigation import ANGULAR_ROUTES
        items = [i for s in data['sidebar'] for i in s['items']]
        dashboard = [i for i in items if i['label'] == 'Dashboard'][0]
        self.assertEqual(dashboard['route'], '/dashboard')        # ported: an Angular route
        routed = {i['route'] for i in items if i['route']}
        from apps.core.common.sidebar_navigation import SIDEBAR_MENU
        app_only = {i['app_route'] for sec in SIDEBAR_MENU for i in sec.get('items', []) if i.get('app_route')}
        self.assertTrue(routed <= {r for r in ANGULAR_ROUTES.values() if '{' not in r} | app_only)
        self.assertTrue(all(i['href'] for i in items if not i['route']))   # not ported: Django pages
        for key in ('notifications_unread', 'announcements', 'dataops_open', 'help_open'):
            self.assertIn(key, data['counts'])

    def test_scope_switch_needs_csrf(self):
        c = self.client_for(self.owner)
        c.get('/api/app/bootstrap/')
        value = f'property:{self.p2.pk}'
        self.assertEqual(c.post('/api/app/scope/', {'value': value}, content_type='application/json').status_code, 403)
        r = c.post('/api/app/scope/', {'value': value}, content_type='application/json',
                   HTTP_X_CSRFTOKEN=c.cookies['csrftoken'].value)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['scope']['label'], 'Second Hotel')
        self.assertEqual(c.get('/api/app/bootstrap/').json()['scope']['value'], value)   # kept in the session

    def test_scope_refuses_bad_values(self):
        c = self.client_for(self.owner, csrf=False)
        for value in ('property:999999', 'cluster:abc', 'nonsense', ''):
            self.assertEqual(c.post('/api/app/scope/', {'value': value}, content_type='application/json').status_code, 400, value)

    def test_scope_options_and_search(self):
        c = self.client_for(self.owner, csrf=False)
        data = c.get('/api/app/scope/options/').json()
        self.assertGreaterEqual(data['total'], 2)
        found = c.get('/api/app/scope/options/', {'q': 'Second'}).json()
        self.assertEqual([p['name'] for p in found['properties']], ['Second Hotel'])

    def test_dashboard(self):
        c = self.client_for(self.owner, csrf=False)
        c.post('/api/app/scope/', {'value': f'property:{self.p1.pk}'}, content_type='application/json')
        r = c.get('/api/app/dashboard/', {'period': 'LM'})
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data['period'], 'LM')
        self.assertEqual(data['scope_label'], 'First Hotel')
        self.assertEqual([x['key'] for x in data['periods']][:3], ['MTD', 'TM', 'LM'])
        # ported pages are routes (no reload of the shell), not Django URLs
        self.assertEqual(data['links']['properties'], {'route': '/properties', 'href': None})
        self.assertEqual(data['links']['dataops_requests'], {'route': '/dataops/requests', 'href': None})
        self.assertTrue(all(link['route'] for link in data['links'].values()), data['links'])
        custom = c.get('/api/app/dashboard/', {'start_date': '2026-03-01', 'end_date': '2026-03-31'}).json()
        self.assertTrue(custom['is_custom_range'])
        self.assertEqual((custom['start_date'], custom['end_date']), ('2026-03-01', '2026-03-31'))


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppReportsApiTests(TestCase):
    """A viewer sees only the report groups their property subscribes to, and never gets a token for another."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.powerbi.embedded.models import PowerBIReport, PropertyReportGroupSubscription, ReportGroup
        from apps.properties.core.models import Organization, Property
        from apps.usermanagement.users.models import User, UserPropertyAccess
        org = Organization.objects.create(name='Rep Org', slug='rep-org', code='REPORG')
        mine = Property.objects.create(organization=org, code='M1', name='Mine', resort='MINE1')
        other = Property.objects.create(organization=org, code='O1', name='Other', resort='OTHR1')
        cls.viewer = User.objects.create_user(email='viewer@example.com', username='viewer', password='x')
        cls.viewer.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        UserPropertyAccess.objects.create(user=cls.viewer, property=mine)
        cls.g_mine = ReportGroup.objects.create(name='Revenue', slug='revenue', icon='fa-chart-line', color='sky')
        cls.g_other = ReportGroup.objects.create(name='Secret', slug='secret')
        PropertyReportGroupSubscription.objects.create(property=mine, report_group=cls.g_mine)
        PropertyReportGroupSubscription.objects.create(property=other, report_group=cls.g_other)
        common = dict(powerbi_report_id='r', workspace_id='w', embed_url='https://app.powerbi.com/x')
        PowerBIReport.objects.create(report_group=cls.g_mine, name='Daily revenue', slug='daily-revenue', **common)
        PowerBIReport.objects.create(report_group=cls.g_other, name='Hidden numbers', slug='hidden-numbers', **common)

    def setUp(self):
        self.c = Client()
        self.c.force_login(self.viewer)

    def test_groups_follow_subscriptions(self):
        data = self.c.get('/api/app/reports/').json()
        self.assertEqual([g['slug'] for g in data['groups']], ['revenue'])
        self.assertEqual(data['groups'][0]['reports'], 1)
        hits = self.c.get('/api/app/reports/', {'q': 'daily'}).json()
        self.assertEqual([r['slug'] for r in hits['reports']], ['daily-revenue'])
        self.assertEqual(self.c.get('/api/app/reports/', {'q': 'hidden'}).json()['reports'], [])

    def test_group_and_embed_access(self):
        self.assertEqual(self.c.get('/api/app/reports/groups/revenue/').json()['reports'][0]['slug'], 'daily-revenue')
        self.assertEqual(self.c.get('/api/app/reports/groups/secret/').status_code, 404)
        self.assertEqual(self.c.get('/api/app/reports/reports/hidden-numbers/embed/').status_code, 404)
        r = self.c.get('/api/app/reports/reports/daily-revenue/embed/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Cache-Control'], 'no-store')
        self.assertIsNone(r.json()['embed'])          # Power BI isn't configured in tests: a message instead
        self.assertIn('not configured', r.json()['error'])

    def test_menu_links_become_routes(self):
        menu = self.c.get('/api/app/bootstrap/').json()['report_menu']
        self.assertEqual(menu[0]['route'], '/reports/groups/revenue')
        self.assertEqual(menu[0]['items'][0]['route'], '/reports/reports/daily-revenue')
        self.assertEqual(menu[-1]['slug'], 'ai-insights')                     # AI Insights: last, for anyone with reports
        self.assertEqual(menu[-1]['items'][0]['route'], '/insights')
        main = self.c.get('/api/app/bootstrap/').json()['sidebar'][0]['items']
        labels = [i['label'] for i in main]
        self.assertEqual(labels[labels.index('Report Groups') + 1], 'AI Insights')   # sidebar: right below Report Groups
        self.assertEqual(main[labels.index('AI Insights')]['route'], '/insights')

    def test_no_reports_no_ai_insights(self):
        from apps.usermanagement.users.models import User
        c = Client()
        c.force_login(User.objects.create_user(email='none@example.com', username='none', password='x'))
        boot = c.get('/api/app/bootstrap/').json()
        self.assertEqual(boot['report_menu'], [])
        self.assertNotIn('AI Insights', [i['label'] for s in boot['sidebar'] for i in s['items']])


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppInboxApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.notifications.announcements.models import Announcement
        from apps.notifications.inbox.models import Notification
        from apps.usermanagement.users.models import User
        cls.a = User.objects.create_user(email='a@example.com', username='a', password='x')
        cls.b = User.objects.create_user(email='b@example.com', username='b', password='x')
        for u in (cls.a, cls.b):
            u.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        cls.n1 = Notification.objects.create(recipient=cls.a, title='Load done', message='DXBJV loaded', link_url='/reports/')
        cls.n2 = Notification.objects.create(recipient=cls.a, title='Second', message='m')
        cls.nb = Notification.objects.create(recipient=cls.b, title='For B', message='m')
        cls.ann = Announcement.objects.create(title='Maintenance', body='Sunday 2am', is_published=True)

    def setUp(self):
        self.c = Client()
        self.c.force_login(self.a)

    def test_only_own_notifications(self):
        data = self.c.get('/api/app/notifications/').json()
        self.assertEqual({n['title'] for n in data['items']}, {'Load done', 'Second'})
        self.assertFalse(data['can_manage'])
        opened = [n for n in data['items'] if n['title'] == 'Load done'][0]['open']
        self.assertEqual(opened['route'], '/reports')     # the link's page is in the Angular app
        self.assertEqual(self.c.post(f'/api/app/notifications/{self.nb.pk}/read/').status_code, 404)

    def test_mark_read_updates_counts(self):
        self.assertEqual(self.c.get('/api/app/bootstrap/').json()['counts']['notifications_unread'], 2)
        r = self.c.post(f'/api/app/notifications/{self.n1.pk}/read/').json()
        self.assertEqual(r['counts']['notifications_unread'], 1)
        r = self.c.post('/api/app/notifications/read-all/').json()
        self.assertEqual(r['counts']['notifications_unread'], 0)
        self.nb.refresh_from_db()
        self.assertIsNone(self.nb.read_at)                # someone else's stays unread

    def test_announcement_dismiss(self):
        data = self.c.get('/api/app/announcements/').json()
        self.assertEqual([a['title'] for a in data['items']], ['Maintenance'])
        self.assertTrue(data['items'][0]['can_dismiss'])
        r = self.c.post(f'/api/app/announcements/{self.ann.pk}/dismiss/').json()
        self.assertEqual(r['counts']['announcements'], 0)
        item = self.c.get('/api/app/announcements/').json()['items'][0]
        self.assertTrue(item['dismissed'])
        self.assertFalse(item['can_dismiss'])


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppHelpApiTests(TestCase):
    """Help center: articles and feedback; tickets with the same rules as the Django pages."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.helpcenter.models import HelpArticle, HelpCategory
        from apps.usermanagement.users.models import User
        cls.support = User.objects.create_superuser(email='support@example.com', username='support', password='x')
        cls.user = User.objects.create_user(email='user@example.com', username='user', password='x')
        cls.other = User.objects.create_user(email='other@example.com', username='other', password='x')
        for u in (cls.user, cls.other):
            u.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        cat = HelpCategory.objects.create(name='Budgets', slug='budgets')
        cls.art = HelpArticle.objects.create(category=cat, kind='guide', title='Load a budget', slug='load-a-budget',
                                             body='# Steps\n\nUse **Excel**.\n\n<script>alert(1)</script>')
        HelpArticle.objects.create(kind='faq', title='Draft FAQ', slug='draft-faq', body='x', is_published=False)

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def test_articles_and_safe_body(self):
        c = self.login(self.user)
        home = c.get('/api/app/help/').json()
        self.assertEqual([k['key'] for k in home['kinds']][:2], ['guide', 'tutorial'])
        found = c.get('/api/app/help/articles/', {'q': 'budget'}).json()
        slugs = [a['slug'] for a in found['items']]
        self.assertIn('load-a-budget', slugs)
        self.assertNotIn('draft-faq', [a['slug'] for a in c.get('/api/app/help/articles/', {'kind': 'faq'}).json()['items']])   # drafts hidden
        self.assertEqual(c.get('/api/app/help/articles/draft-faq/').status_code, 404)
        art = c.get('/api/app/help/articles/load-a-budget/').json()
        self.assertIn('<strong>Excel</strong>', art['body_html'])
        self.assertNotIn('<script>', art['body_html'])                          # escaped by helpcenter.markdown
        self.assertIsNone(art['votes'])                                         # vote counts: content managers only
        self.assertEqual(c.post('/api/app/help/articles/load-a-budget/feedback/', {'helpful': False},
                                content_type='application/json').json(), {'my_feedback': False})
        self.assertFalse(c.get('/api/app/help/articles/load-a-budget/').json()['my_feedback'])

    def test_ticket_flow(self):
        c, s = self.login(self.user), self.login(self.support)
        bad = c.post('/api/app/help/tickets/', {'subject': '', 'category': 'question', 'priority': 'normal', 'body': ''})
        self.assertEqual(bad.status_code, 400)
        self.assertIn('subject', bad.json()['errors'])
        r = c.post('/api/app/help/tickets/', {'subject': 'Budget empty', 'category': 'question', 'priority': 'normal',
                                              'body': 'The budget column is empty.', 'page_url': '//evil.example.com'})
        self.assertEqual(r.status_code, 201)
        tid = r.json()['id']
        t = c.get(f'/api/app/help/tickets/{tid}/').json()
        self.assertIsNone(t['ticket']['page_url'])                              # only pages of this site are kept
        self.assertEqual(self.login(self.other).get(f'/api/app/help/tickets/{tid}/').status_code, 404)
        # support: internal note (hidden from the requester), then a reply → waiting
        self.assertEqual(s.post(f'/api/app/help/tickets/{tid}/reply/', {'body': 'checking the version', 'internal': 'on'}).status_code, 200)
        s.post(f'/api/app/help/tickets/{tid}/reply/', {'body': 'Approve the version first.'})
        mine = c.get(f'/api/app/help/tickets/{tid}/').json()
        bodies = [m['body'] for m in mine['thread'] if not m['is_event']]
        self.assertNotIn('checking the version', bodies)
        self.assertEqual(mine['ticket']['status'], 'waiting')
        # requester: may not set "in progress" or assign, may mark solved
        self.assertEqual(c.post(f'/api/app/help/tickets/{tid}/status/', {'status': 'in_progress'}, content_type='application/json').status_code, 403)
        self.assertEqual(c.post(f'/api/app/help/tickets/{tid}/manage/', {'assignee': self.support.pk, 'priority': 'urgent'}, content_type='application/json').status_code, 403)
        self.assertEqual(c.post(f'/api/app/help/tickets/{tid}/status/', {'status': 'resolved'}, content_type='application/json').status_code, 200)
        # support assigns
        self.assertEqual(s.post(f'/api/app/help/tickets/{tid}/manage/', {'assignee': self.support.pk, 'priority': 'high'}, content_type='application/json').status_code, 200)
        t = s.get(f'/api/app/help/tickets/{tid}/').json()['ticket']
        self.assertEqual((t['assignee_id'], t['priority']), (self.support.pk, 'high'))

    def test_chat_waitlist(self):
        c = self.login(self.user)
        self.assertTrue(c.post('/api/app/help/chat/').json()['on_waitlist'])
        self.assertFalse(c.post('/api/app/help/chat/').json()['on_waitlist'])


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppDataOpsApiTests(TestCase):
    """Data Management: a viewer may look; an Owner sends files and asks for reloads; the site team closes requests."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.properties.core.models import Organization, Property
        from apps.usermanagement.users.models import User, UserPropertyAccess
        org = Organization.objects.create(name='DM Org', slug='dm-org', code='DMORG')
        cls.mine = Property.objects.create(organization=org, code='DM1', name='DM Hotel', resort='DMH1')
        cls.other = Property.objects.create(organization=org, code='DM2', name='Other Hotel', resort='DMH2')
        cls.site = User.objects.create_superuser(email='site@example.com', username='site', password='x')
        cls.owner = User.objects.create_user(email='owner2@example.com', username='owner2', password='x')
        cls.viewer = User.objects.create_user(email='viewer2@example.com', username='viewer2', password='x')
        cls.owner.groups.add(Group.objects.get_or_create(name='Owner')[0])
        cls.viewer.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        for u in (cls.owner, cls.viewer):
            UserPropertyAccess.objects.create(user=u, property=cls.mine)

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def test_overview_and_day(self):
        c = self.login(self.viewer)
        data = c.get('/api/app/dataops/').json()
        self.assertEqual(data['days'], 14)
        self.assertFalse(data['can_send'])
        day = c.get(f'/api/app/dataops/day/{self.mine.pk}/2026-12-01/')
        self.assertEqual(day.status_code, 200)
        self.assertIn('DMH1', day.json()['expected_name'])
        self.assertEqual(c.get(f'/api/app/dataops/day/{self.other.pk}/2026-12-01/').status_code, 404)   # not their property
        self.assertEqual(c.get(f'/api/app/dataops/day/{self.mine.pk}/not-a-date/').status_code, 404)

    def test_request_and_resolve(self):
        url = f'/api/app/dataops/day/{self.mine.pk}/2026-12-01/'
        self.assertEqual(self.login(self.viewer).post(url + 'request/', {'message': 'x'}, content_type='application/json').status_code, 403)
        owner = self.login(self.owner)
        self.assertEqual(owner.post(url + 'request/', {'message': 'Sent by e-mail'}, content_type='application/json').status_code, 201)
        req = owner.get(url).json()['requests'][0]
        self.assertEqual((req['status'], req['message']), ('open', 'Sent by e-mail'))
        self.assertEqual(owner.post(url + 'resolve/', {'request': req['id'], 'action': 'done'}, content_type='application/json').status_code, 403)
        site = self.login(self.site)
        self.assertEqual(site.post(url + 'resolve/', {'request': req['id'], 'action': 'done', 'note': 'Loaded'}, content_type='application/json').status_code, 200)
        self.assertEqual(site.get('/api/app/dataops/requests/', {'status': 'done'}).json()['items'][0]['resolution_note'], 'Loaded')

    def test_upload_checks(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        owner = self.login(self.owner)
        url = f'/api/app/dataops/day/{self.mine.pk}/2026-12-01/upload/'
        self.assertEqual(owner.post(url, {}).status_code, 400)                      # no file
        bad = owner.post(url, {'file': SimpleUploadedFile('notes.txt', b'hello')})  # not the property's ROI file
        self.assertEqual(bad.status_code, 400)
        self.assertTrue(bad.json()['detail'])


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppExchangeApiTests(TestCase):
    """Exchange rates: create a table, save the grid (bad values refused, nothing saved), details, copy, view-only
    tables for users who don't manage them; and the Django page's grid save, which now uses the same service."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.properties.core.models import Organization, Property
        from apps.usermanagement.users.models import User, UserPropertyAccess
        cls.org = Organization.objects.create(name='FX API Org', slug='fx-api-org', code='FXAPI')
        prop = Property.objects.create(organization=cls.org, code='FX1', name='FX Hotel', resort='FXH1')
        cls.site = User.objects.create_superuser(email='fxsite@example.com', username='fxsite', password='x')
        cls.viewer = User.objects.create_user(email='fxviewer@example.com', username='fxviewer', password='x')
        cls.viewer.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        UserPropertyAccess.objects.create(user=cls.viewer, property=prop)

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def make_table(self, c):
        r = c.post('/api/app/exchange/', {'name': 'Budget → USD', 'target': 'USD', 'kind': 'monthly',
                                          'owner': f'org:{self.org.pk}', 'as_of': '2026-12-01'}, content_type='application/json')
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()['id']

    def test_grid_flow(self):
        c = self.login(self.site)
        tid = self.make_table(c)
        bad = c.post(f'/api/app/exchange/{tid}/grid/', {'year': 2026, 'values': {'EUR': {'1': 'abc'}}, 'add': ''}, content_type='application/json')
        self.assertEqual(bad.status_code, 400)
        self.assertIn('Nothing saved', bad.json()['detail'])
        c.post(f'/api/app/exchange/{tid}/grid/', {'year': 2026, 'values': {}, 'add': 'EUR'}, content_type='application/json')
        ok = c.post(f'/api/app/exchange/{tid}/grid/', {'year': 2026, 'values': {'EUR': {'1': '1.0850', '2': '1.09'}}}, content_type='application/json').json()
        self.assertEqual((ok['added'], ok['changed'], ok['removed']), (2, 0, 0))
        table = c.get(f'/api/app/exchange/{tid}/', {'year': 2026}).json()
        eur = [r for r in table['rows'] if r['code'] == 'EUR'][0]
        self.assertEqual(eur['values'][:3], ['1.085', '1.09', None])
        again = c.post(f'/api/app/exchange/{tid}/grid/', {'year': 2026, 'values': {'EUR': {'1': '1.085', '2': '1.09', '3': ''}}}, content_type='application/json').json()
        self.assertEqual((again['added'], again['changed'], again['removed']), (0, 0, 0))   # nothing changed
        self.assertEqual(c.post(f'/api/app/exchange/{tid}/details/', {'name': 'Renamed'}, content_type='application/json').status_code, 200)
        copy = c.post(f'/api/app/exchange/{tid}/copy/', {'name': 'Constant USD', 'mode': 'freeze', 'period': '2026-02'}, content_type='application/json')
        self.assertEqual(copy.status_code, 201)
        frozen = c.get(f"/api/app/exchange/{copy.json()['id']}/").json()
        self.assertTrue(frozen['table']['is_constant'])
        self.assertEqual([r['values'] for r in frozen['rows'] if r['code'] == 'EUR'], [['1.09']])

    def test_viewer_cannot_change(self):
        tid = self.make_table(self.login(self.site))
        v = self.login(self.viewer)
        self.assertFalse(v.get(f'/api/app/exchange/{tid}/').json()['editable'])
        self.assertEqual(v.post(f'/api/app/exchange/{tid}/grid/', {'year': 2026, 'values': {}}, content_type='application/json').status_code, 403)
        self.assertEqual(v.post(f'/api/app/exchange/{tid}/delete/', {}, content_type='application/json').status_code, 403)
        self.assertEqual(v.post('/api/app/exchange/currencies/', {'code': 'ZZZ', 'name': 'Test'}, content_type='application/json').status_code, 403)

    def test_django_page_still_saves(self):
        c = self.login(self.site)
        tid = self.make_table(c)
        c.post(f'/api/app/exchange/{tid}/grid/', {'year': 2026, 'values': {}, 'add': 'GBP'}, content_type='application/json')
        r = c.post(f'/planning/exchange-rates/{tid}/', {'year': '2026', 'codes': ['GBP'], 'r-GBP-1': '1.27', 'r-GBP-2': ''})
        self.assertEqual(r.status_code, 302)
        gbp = [x for x in c.get(f'/api/app/exchange/{tid}/', {'year': 2026}).json()['rows'] if x['code'] == 'GBP'][0]
        self.assertEqual(gbp['values'][0], '1.27')


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppPropertiesApiTests(TestCase):
    """Profiles with attribute filters and inline values (validated), portfolios owned by their creator, organizations."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.properties.core.models import Organization, Property, PropertyAttribute
        from apps.usermanagement.users.models import User, UserPropertyAccess
        cls.org = Organization.objects.create(name='Prop Org', slug='prop-org', code='PROPORG')
        cls.p1 = Property.objects.create(organization=cls.org, code='PA', name='Alpha Hotel', resort='ALPH1')
        cls.p2 = Property.objects.create(organization=cls.org, code='PB', name='Beta Hotel', resort='BETA1')
        cls.rooms = PropertyAttribute.objects.create(organization=cls.org, key='rooms_x', label='Rooms X', data_type='number', is_filterable=True)
        cls.owner = User.objects.create_user(email='powner@example.com', username='powner', password='x')
        cls.viewer = User.objects.create_user(email='pviewer@example.com', username='pviewer', password='x')
        cls.owner.groups.add(Group.objects.get_or_create(name='Owner')[0])
        cls.viewer.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        for u in (cls.owner, cls.viewer):
            for p in (cls.p1, cls.p2):
                UserPropertyAccess.objects.create(user=u, property=p)

    def login(self, user):
        c = Client()
        c.force_login(user)
        c.post('/api/app/scope/', {'value': 'all'}, content_type='application/json')
        return c

    def test_profiles_cells_and_filters(self):
        c = self.login(self.owner)
        url = f'/api/app/properties/profiles/{self.p1.pk}/cell/{self.rooms.pk}/'
        self.assertEqual(c.post(url, {'value': 'lots'}, content_type='application/json').status_code, 400)   # not a number
        self.assertEqual(c.post(url, {'value': '120'}, content_type='application/json').json()['display'], '120')
        data = c.get('/api/app/properties/profiles/').json()
        self.assertEqual({r['name'] for r in data['rows']}, {'Alpha Hotel', 'Beta Hotel'})
        filtered = c.get('/api/app/properties/profiles/', {'f_rooms_x': '120'}).json()
        self.assertEqual([r['name'] for r in filtered['rows']], ['Alpha Hotel'])
        self.assertEqual(self.login(self.viewer).post(url, {'value': '5'}, content_type='application/json').status_code, 403)

    def test_portfolios(self):
        o, v = self.login(self.owner), self.login(self.viewer)
        bad = o.post('/api/app/portfolios/', {'name': '', 'properties': []}, content_type='application/json')
        self.assertEqual(bad.status_code, 400)
        r = o.post('/api/app/portfolios/', {'name': 'Gulf', 'description': 'x', 'is_shared': False,
                                            'properties': [self.p1.pk, self.p2.pk]}, content_type='application/json')
        self.assertEqual(r.status_code, 201)
        pid = r.json()['id']
        self.assertEqual(o.get('/api/app/portfolios/', {'mine': '1'}).json()['items'][0]['name'], 'Gulf')
        self.assertEqual(v.post(f'/api/app/portfolios/{pid}/', {'name': 'Mine now'}, content_type='application/json').status_code, 404)
        self.assertEqual(v.post(f'/api/app/portfolios/{pid}/delete/').status_code, 404)
        self.assertEqual(sorted(o.get(f'/api/app/portfolios/form/{pid}/').json()['portfolio']['properties']), sorted([self.p1.pk, self.p2.pk]))
        self.assertEqual(o.post(f'/api/app/portfolios/{pid}/delete/').status_code, 200)

    def test_organizations(self):
        c = self.login(self.owner)
        orgs = c.get('/api/app/organizations/').json()['items']
        self.assertIn('Prop Org', [o['name'] for o in orgs])
        detail = c.get(f'/api/app/organizations/{self.org.pk}/').json()
        self.assertEqual({p['name'] for p in detail['properties']}, {'Alpha Hotel', 'Beta Hotel'})


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppProfileApiTests(TestCase):
    """My profile: details and preferences through the Django page's forms, photo upload, password change."""

    @classmethod
    def setUpTestData(cls):
        from apps.usermanagement.users.models import User
        cls.user = User.objects.create_user(email='me@example.com', username='me', password='old-Secret-123')

    def setUp(self):
        self.c = Client()
        self.c.force_login(self.user)

    def test_get(self):
        self.assertEqual(Client().get('/api/app/profile/').status_code, 403)
        d = self.c.get('/api/app/profile/').json()
        self.assertEqual(d['user']['email'], 'me@example.com')
        self.assertIn('Asia/Dubai', d['choices']['timezones'])
        self.assertEqual(d['account']['access'], [])
        self.assertFalse(d['has_avatar'])

    def test_save_and_errors(self):
        r = self.c.post('/api/app/profile/', {'first_name': 'Mia', 'last_name': 'Lee', 'display_name': '', 'job_title': '',
                                              'phone_number': '', 'timezone': 'Europe/London', 'theme_preference': 'dark',
                                              'locale': 'en', 'bio': 'Hi → there', 'receive_email_notifications': 'false',
                                              'receive_product_announcements': 'true'})
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        self.assertEqual(d['user']['name'], 'Mia Lee')
        self.assertEqual(d['user']['theme'], 'dark')
        self.assertFalse(d['preferences']['receive_email_notifications'])
        self.assertTrue(d['preferences']['receive_product_announcements'])
        bad = self.c.post('/api/app/profile/', {'timezone': 'Mars/Base', 'theme_preference': 'pink', 'locale': 'en'})
        self.assertEqual(bad.status_code, 400)
        self.assertIn('timezone', bad.json()['errors'])
        self.assertIn('theme_preference', bad.json()['errors'])

    def test_avatar_upload_and_remove(self):
        import shutil, tempfile
        from io import BytesIO
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, True)
        buf = BytesIO()
        Image.new('RGB', (400, 300), 'red').save(buf, 'PNG')
        base = {'timezone': 'Asia/Dubai', 'theme_preference': 'system', 'locale': 'en'}
        with self.settings(MEDIA_ROOT=media):
            r = self.c.post('/api/app/profile/', {**base, 'avatar_upload': SimpleUploadedFile('me.png', buf.getvalue(), 'image/png')})
            self.assertEqual(r.status_code, 200, r.content)
            self.assertTrue(r.json()['has_avatar'])
            self.assertTrue(r.json()['user']['avatar_url'].endswith('.webp'))
            r = self.c.post('/api/app/profile/', {**base, 'remove_avatar': 'true'})
            self.assertFalse(r.json()['has_avatar'])
            bad = self.c.post('/api/app/profile/', {**base, 'avatar_upload': SimpleUploadedFile('x.png', b'not an image', 'image/png')})
            self.assertIn('avatar_upload', bad.json()['errors'])

    def test_password(self):
        bad = self.c.post('/api/app/profile/password/', {'old_password': 'wrong', 'new_password1': 'n3w-Secret-456', 'new_password2': 'n3w-Secret-456'},
                          content_type='application/json')
        self.assertEqual(bad.status_code, 400)
        self.assertIn('old_password', bad.json()['errors'])
        r = self.c.post('/api/app/profile/password/', {'old_password': 'old-Secret-123', 'new_password1': 'n3w-Secret-456', 'new_password2': 'n3w-Secret-456'},
                        content_type='application/json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.c.get('/api/app/profile/').status_code, 200)   # still signed in
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('n3w-Secret-456'))


@override_settings(ALLOWED_HOSTS=['testserver'])
class AngularRedirectTests(TestCase):
    """Django pages that have an Angular version redirect to the app's page (at the root); ?classic=1 / ANGULAR_FRONTEND=False keep them."""

    @classmethod
    def setUpTestData(cls):
        from apps.usermanagement.users.models import User
        cls.owner = User.objects.create_superuser(email='owner@example.com', username='owner', password='x')

    def setUp(self):
        self.c = Client()
        self.c.force_login(self.owner)

    def test_redirects(self):
        from django.urls import reverse
        self.assertEqual(self.c.get('/').status_code, 200)                              # the app, at the root
        r = self.c.get(reverse('analytics:metrics'))
        self.assertEqual((r.status_code, r['Location']), (302, '/dashboard'))
        r = self.c.get(reverse('exchange:table', args=[12]) + '?year=2027')
        self.assertEqual(r['Location'], '/exchange/12?year=2027')
        self.assertEqual(self.c.get(reverse('profiles:detail'))['Location'], '/profile')
        self.assertEqual(self.c.get(reverse('budget:home') + '?year=2027')['Location'], '/planning/budget?year=2027')
        self.assertEqual(self.c.get(reverse('forecast:editor', args=[3]))['Location'], '/planning/forecast/versions/3/edit')
        self.assertEqual(self.c.get(reverse('settings_mappings:domain-list', args=['special-days'])).status_code, 302)
        self.assertEqual(self.c.get(reverse('users:detail', args=[5]))['Location'], '/users/5')
        # The app's own paths are served, not redirected (no loop between /users/5/ and /users/5).
        for path in ('/dashboard', '/dashboard/', '/users/5', '/exchange/12', '/planning/budget', '/finance/contracts/3'):
            self.assertEqual(self.c.get(path).status_code, 200, path)
        self.assertEqual(self.c.get('/no-such-page/').status_code, 200)                # the app's own "not found" page
        # A Django page asked for without its slash goes on to it, as APPEND_SLASH did.
        self.assertEqual(self.c.get('/jobs')['Location'], '/jobs/')
        self.assertEqual(self.c.get('/analytics/metrics')['Location'], '/dashboard')
        self.assertEqual(self.c.get('/accounts/login').status_code, 302)
        # The app's old address (/app/...) moves to the same page at the root, its query kept.
        self.assertEqual(self.c.get('/app/')['Location'], '/')
        self.assertEqual(self.c.get('/app')['Location'], '/')
        self.assertEqual(self.c.get('/app/finance/invoices?status=draft')['Location'], '/finance/invoices?status=draft')
        self.assertEqual(self.c.get(reverse('analytics:metrics'), HTTP_HX_REQUEST='true').status_code, 200)   # htmx

    def test_classic_backup(self):
        from django.urls import reverse
        url = reverse('analytics:metrics')
        self.assertEqual(self.c.get(url + '?classic=1').status_code, 200)
        self.assertEqual(self.c.get(url).status_code, 200)                    # kept for the session
        self.assertEqual(self.c.get(url + '?classic=0').status_code, 302)
        with self.settings(ANGULAR_FRONTEND=False):
            self.assertEqual(self.c.get(url).status_code, 200)


@override_settings(ALLOWED_HOSTS=['testserver'], EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class AppAuthApiTests(TestCase):
    """Sign in, sign out and password reset in the Angular app: open pages, CSRF, lock-out, safe `next`, one-time links."""

    @classmethod
    def setUpTestData(cls):
        from apps.usermanagement.users.models import User
        cls.user = User.objects.create_user(email='anna@example.com', username='anna', password='Old-pass-123')

    def setUp(self):
        from django.core.cache import cache
        cache.clear()   # lock-out counters and the login throttle
        self.c = Client(enforce_csrf_checks=True)
        self.state = self.c.get('/api/app/auth/').json()

    def post(self, url, data):
        import json
        return self.c.post(url, json.dumps(data), content_type='application/json',
                           HTTP_X_CSRFTOKEN=self.c.cookies['csrftoken'].value)

    def test_open_pages(self):
        self.assertFalse(self.state['authenticated'])
        self.assertIn('sign_in_title', self.state['site'])
        for path in ('/login', '/password-reset', '/password-reset/sent', '/reset/MQ/abc-123',
                     '/reset/complete', '/signed-out'):
            self.assertEqual(self.c.get(path).status_code, 200, path)
        self.assertEqual(self.c.get('/users')['Location'], '/login?next=%2Fusers')
        self.assertEqual(self.c.get('/')['Location'], '/login')
        self.assertEqual(self.c.get('/app/login')['Location'], '/login')               # the old address
        # The Django account pages send on to the Angular ones, `next` included.
        self.assertEqual(self.c.get('/accounts/login/?next=/planning/budget/')['Location'], '/login?next=%2Fplanning%2Fbudget%2F')
        self.assertEqual(self.c.get('/accounts/password-reset/')['Location'], '/password-reset')
        self.assertEqual(self.c.get('/accounts/reset/MQ/abc-123/')['Location'], '/reset/MQ/abc-123')

    def test_login(self):
        import json
        body = {'username': 'anna', 'password': 'Old-pass-123', 'next': '/planning/budget'}
        r = self.c.post('/api/app/auth/login/', json.dumps(body), content_type='application/json')
        self.assertEqual(r.status_code, 403)                                           # no CSRF token
        r = self.post('/api/app/auth/login/', {**body, 'password': 'wrong'})
        self.assertEqual(r.status_code, 400)
        self.assertIn('__all__', r.json()['errors'])
        self.assertEqual(self.c.get('/api/app/bootstrap/').status_code, 403)
        r = self.post('/api/app/auth/login/', body)
        self.assertEqual(r.json(), {'next': '/planning/budget'})
        self.assertEqual(self.c.get('/api/app/bootstrap/').status_code, 200)
        self.assertEqual(self.c.get('/login?next=/users')['Location'], '/users')   # signed in: straight on
        r = self.post('/api/app/auth/logout/', {})
        self.assertEqual(r.json()['next'], '/signed-out')
        self.assertEqual(self.c.get('/api/app/bootstrap/').status_code, 403)

    def test_next_stays_on_site(self):
        for bad in ('https://evil.example/x', '//evil.example/x', 'javascript:alert(1)', ''):
            self.assertEqual(self.c.get('/api/app/auth/', {'next': bad}).json()['next'], '/', bad)
            self.c.cookies.pop('sessionid', None)
            r = self.post('/api/app/auth/login/', {'username': 'anna', 'password': 'Old-pass-123', 'next': bad})
            self.assertEqual(r.json()['next'], '/', bad)

    def test_lockout(self):
        from django.test import override_settings as o
        with o(LOGIN_FAILURE_LIMIT=3):
            for _ in range(3):
                self.assertEqual(self.post('/api/app/auth/login/', {'username': 'anna', 'password': 'bad'}).status_code, 400)
            r = self.post('/api/app/auth/login/', {'username': 'anna', 'password': 'Old-pass-123'})
            self.assertEqual(r.status_code, 400)
            self.assertIn('Too many', r.json()['errors']['__all__'][0])

    def test_password_reset(self):
        import re
        from django.core import mail
        r = self.post('/api/app/auth/password-reset/', {'email': 'nobody@example.com'})
        self.assertEqual((r.status_code, len(mail.outbox)), (200, 0))                 # same answer, no e-mail
        r = self.post('/api/app/auth/password-reset/', {'email': 'anna@example.com'})
        self.assertEqual(r.json()['next'], '/password-reset/sent')
        self.assertEqual(len(mail.outbox), 1)
        uid, token = re.search(r'/accounts/reset/([^/]+)/([^/]+)/', mail.outbox[0].body).groups()
        self.assertEqual(self.c.get(f'/accounts/reset/{uid}/{token}/')['Location'], f'/reset/{uid}/{token}')
        api = f'/api/app/auth/reset/{uid}/{token}/'
        self.assertTrue(self.c.get(api).json()['valid'])
        self.assertFalse(self.c.get(f'/api/app/auth/reset/{uid}/wrong-token/').json()['valid'])
        r = self.post(api, {'new_password1': 'New-pass-456!', 'new_password2': 'different'})
        self.assertEqual(r.status_code, 400)
        self.assertIn('new_password2', r.json()['errors'])
        r = self.post(api, {'new_password1': 'New-pass-456!', 'new_password2': 'New-pass-456!'})
        self.assertEqual(r.json()['next'], '/reset/complete')
        self.assertFalse(self.c.get(api).json()['valid'])                                # works once
        self.assertEqual(self.post(api, {'new_password1': 'x', 'new_password2': 'x'}).status_code, 400)
        r = self.post('/api/app/auth/login/', {'username': 'anna@example.com', 'password': 'New-pass-456!'})
        self.assertEqual(r.status_code, 200)


@override_settings(ALLOWED_HOSTS=['testserver'], EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class AppUsersApiTests(TestCase):
    """Users: only users you manage, the Django forms' rules for roles and access, toggle, welcome e-mail."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.properties.core.models import Organization, Property
        from apps.usermanagement.users.models import User, UserPropertyAccess
        org = Organization.objects.create(name='US Org', slug='us-org', code='USORG')
        cls.mine = Property.objects.create(organization=org, code='US1', name='Mine Hotel', resort='USH1')
        cls.theirs = Property.objects.create(organization=org, code='US2', name='Their Hotel', resort='USH2')
        cls.site = User.objects.create_superuser(email='site@example.com', username='site', password='x')
        cls.admin = User.objects.create_user(email='admin@example.com', username='admin', password='x')
        cls.staff = User.objects.create_user(email='staff@example.com', username='staff', password='x')
        cls.outside = User.objects.create_user(email='outside@example.com', username='outside', password='x')
        cls.admin.groups.add(Group.objects.get_or_create(name='Admin')[0])
        cls.staff.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        for u, p in ((cls.admin, cls.mine), (cls.staff, cls.mine), (cls.outside, cls.mine), (cls.outside, cls.theirs)):
            UserPropertyAccess.objects.create(user=u, property=p)

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def test_access_rules(self):
        self.assertEqual(self.login(self.staff).get('/api/app/users/').status_code, 403)   # a Viewer manages nobody
        c = self.login(self.admin)
        d = c.get('/api/app/users/').json()
        self.assertEqual([u['email'] for u in d['items']], ['staff@example.com'])   # not themself, not a user beyond their properties
        self.assertFalse(d['can_send_welcome'])
        self.assertEqual(c.get(f'/api/app/users/{self.outside.pk}/').status_code, 404)
        self.assertEqual(c.post(f'/api/app/users/{self.outside.pk}/toggle-active/').status_code, 404)
        self.assertEqual(c.post(f'/api/app/users/{self.staff.pk}/send-welcome/').status_code, 403)
        site = self.login(self.site).get('/api/app/users/?q=outside').json()
        self.assertEqual(site['page']['count'], 1)

    def test_create_edit_toggle(self):
        c = self.login(self.admin)
        form = c.get('/api/app/users/form/').json()
        self.assertFalse(form['can_site_team'])
        self.assertEqual([p['name'] for p in form['properties']], ['Mine Hotel'])
        self.assertEqual(c.get('/api/app/users/suggest-username/?email=staff@x.com').json()['username'], 'staff1')
        body = {'email': 'new@example.com', 'first_name': 'New', 'role': 'Viewer', 'password1': 'Long-enough-pass-9',
                'password2': 'Long-enough-pass-9', 'is_active': True, 'properties': []}
        bad = c.post('/api/app/users/', body, content_type='application/json')
        self.assertEqual(bad.status_code, 400)
        self.assertIn('properties', bad.json()['errors'])                       # an Admin must give access
        outside = c.post('/api/app/users/', {**body, 'properties': [self.theirs.pk]}, content_type='application/json')
        self.assertIn('properties', outside.json()['errors'])                   # not a property they don't have
        r = c.post('/api/app/users/', {**body, 'properties': [self.mine.pk], 'send_welcome_email': True}, content_type='application/json')
        self.assertEqual(r.status_code, 201, r.content)
        from django.core import mail
        self.assertEqual(len(mail.outbox), 1)
        pk = r.json()['id']
        u = c.get(f'/api/app/users/{pk}/').json()
        self.assertEqual((u['username'], u['role'], u['property_count']), ('new', 'Viewer', 1))
        edit = c.get(f'/api/app/users/form/{pk}/').json()['user']
        self.assertEqual(edit['properties'], [self.mine.pk])
        r = c.post(f'/api/app/users/{pk}/', {**edit, 'role': 'Owner', 'last_name': 'User'}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(c.get(f'/api/app/users/{pk}/').json()['role'], 'Owner')
        self.assertFalse(c.post(f'/api/app/users/{pk}/toggle-active/').json()['is_active'])

    def test_role_change_when_the_groups_were_never_seeded(self):
        from django.contrib.auth.models import Group
        Group.objects.filter(name='Manager').delete()   # a portal where seed_roles never ran
        c = self.login(self.site)
        edit = c.get(f'/api/app/users/form/{self.admin.pk}/').json()['user']
        r = c.post(f'/api/app/users/{self.admin.pk}/', {**edit, 'role': 'Manager'}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(c.get(f'/api/app/users/{self.admin.pk}/').json()['role'], 'Manager')
        self.assertEqual(list(self.admin.groups.values_list('name', flat=True)), ['Manager'])
        self.assertTrue(Group.objects.get(name='Manager').permissions.exists())   # seeded with its permissions

    def test_site_owner_welcome(self):
        c = self.login(self.site)
        self.assertTrue(c.get('/api/app/users/form/').json()['can_site_team'])
        r = c.post(f'/api/app/users/{self.staff.pk}/send-welcome/').json()
        self.assertEqual(r['level'], 'success')
        c.post(f'/api/app/users/{self.staff.pk}/toggle-active/')
        self.assertEqual(c.post(f'/api/app/users/{self.staff.pk}/send-welcome/').json()['level'], 'warning')


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppMappingsApiTests(TestCase):
    """Mappings overview and audit for the working scope; sync and import only for Owners and Admins."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.properties.core.models import Organization, Property
        from apps.usermanagement.users.models import User, UserPropertyAccess
        org = Organization.objects.create(name='MP Org', slug='mp-org', code='MPORG')
        cls.p1 = Property.objects.create(organization=org, code='MP1', name='Map Hotel', resort='MPH1')
        cls.admin = User.objects.create_user(email='madmin@example.com', username='madmin', password='x')
        cls.viewer = User.objects.create_user(email='mviewer@example.com', username='mviewer', password='x')
        cls.nobody = User.objects.create_user(email='mnobody@example.com', username='mnobody', password='x')
        cls.admin.groups.add(Group.objects.get_or_create(name='Admin')[0])
        cls.viewer.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        for u in (cls.admin, cls.viewer):
            UserPropertyAccess.objects.create(user=u, property=cls.p1)

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def test_overview_and_audit(self):
        self.assertEqual(self.login(self.nobody).get('/api/app/mappings/').status_code, 403)
        c = self.login(self.viewer)
        d = c.get('/api/app/mappings/').json()
        self.assertEqual(d['scope']['count'], 1)
        self.assertFalse(d['can_manage'])
        self.assertTrue(d['domains'])
        self.assertTrue(all(m['list']['route'] or m['list']['href'] for m in d['domains']))
        self.assertEqual(set(d['totals']), {'mapped', 'unmapped', 'review', 'inactive'})
        a = c.get('/api/app/mappings/audit/').json()
        self.assertEqual([r['name'] for r in a['rows']], ['Map Hotel'])
        self.assertEqual(len(a['rows'][0]['cells']), len(a['domains']))

    def test_changes_need_owner_or_admin(self):
        v = self.login(self.viewer)
        self.assertEqual(v.post('/api/app/mappings/sync/', {}, content_type='application/json').status_code, 403)
        self.assertEqual(v.post('/api/app/mappings/import/').status_code, 403)
        c = self.login(self.admin)
        self.assertTrue(c.get('/api/app/mappings/').json()['can_manage'])
        self.assertEqual(c.post('/api/app/mappings/sync/', {'domain': 'nonsense'}, content_type='application/json').status_code, 400)
        r = c.post('/api/app/mappings/import/')
        self.assertEqual((r.status_code, r.json()['message']), (400, 'Choose the mappings file (.xlsx) first.'))
        from django.core.files.uploadedfile import SimpleUploadedFile
        r = c.post('/api/app/mappings/import/', {'file': SimpleUploadedFile('codes.csv', b'a,b', 'text/csv')})
        self.assertEqual(r.status_code, 400)
        self.assertIn('.xlsx', r.json()['message'])
        self.assertEqual(c.get('/api/app/mappings/import/status/').json(), {'running': [], 'result': None})


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppMappingListApiTests(TestCase):
    """Code lists: the Django list view's rows; inline changes and bulk mapping only within a row's own property."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.properties.core.models import Organization, Property
        from apps.settings.mappings.services.registry import MAPPING_DOMAIN_REGISTRY
        from apps.usermanagement.users.models import User, UserPropertyAccess
        org = Organization.objects.create(name='ML Org', slug='ml-org', code='MLORG')
        cls.p1 = Property.objects.create(organization=org, code='ML1', name='List Hotel', resort='MLH1')
        cls.p2 = Property.objects.create(organization=org, code='ML2', name='Other Hotel', resort='MLH2')
        cls.admin = User.objects.create_user(email='mladmin@example.com', username='mladmin', password='x')
        cls.viewer = User.objects.create_user(email='mlviewer@example.com', username='mlviewer', password='x')
        cls.admin.groups.add(Group.objects.get_or_create(name='Admin')[0])
        cls.viewer.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        for u in (cls.admin, cls.viewer):
            for p in (cls.p1, cls.p2):
                UserPropertyAccess.objects.create(user=u, property=p)
        c = MAPPING_DOMAIN_REGISTRY['room-types']
        cls.std = {}
        for p in (cls.p1, cls.p2):
            g = c['group_model'].objects.create(property=p, code='GR', name='Guest Rooms')
            cat = c['category_model'].objects.create(property=p, code='STD', name='Standard', group=g)
            cls.std[p.pk] = c['mapping_model'].objects.create(property=p, code='KING', name='King', category=cat)
        cls.d1 = c['detail_model'].objects.create(property=cls.p1, code='K1', name='King room', is_review_required=True)
        cls.d2 = c['detail_model'].objects.create(property=cls.p2, code='K2', name='King room 2')

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def test_list(self):
        c = self.login(self.viewer)
        c.post('/api/app/scope/', {'value': 'all'}, content_type='application/json')
        d = c.get('/api/app/mappings/room-types/detail/').json()
        self.assertEqual([l['key'] for l in d['domain']['levels']], ['group', 'category', 'mapping', 'detail'])
        self.assertEqual(sorted(r['cells'][1]['value'] for r in d['rows']), ['K1', 'K2'])
        self.assertFalse(d['can_manage'])
        self.assertEqual(c.get(f'/api/app/mappings/room-types/detail/?property={self.p1.pk}').json()['page']['count'], 1)
        self.assertEqual(c.get('/api/app/mappings/room-types/detail/?review_required=yes').json()['page']['count'], 1)
        self.assertEqual(len(c.get('/api/app/mappings/room-types/category/').json()['rows']), 2)
        self.assertEqual(c.get('/api/app/mappings/nonsense/detail/').status_code, 404)
        self.assertEqual(c.get('/api/app/mappings/room-types/other/').status_code, 404)

    def test_excel_from_the_list(self):
        """Export to Excel: one property per file; all of them in one file only for the site owner (superuser)."""
        import io
        from openpyxl import load_workbook
        from apps.usermanagement.users.models import User
        c = self.login(self.viewer)
        c.post('/api/app/scope/', {'value': 'all'}, content_type='application/json')
        data = c.get('/api/app/mappings/room-types/detail/').json()
        url, choice = data['domain']['export'], data['excel_export']
        self.assertEqual(([p['code'] for p in choice['properties']], choice['all']), (['MLH1', 'MLH2'], False))

        def resorts(client, **extra):
            r = client.post(url, {'domain': 'room-types', **extra}, HTTP_ACCEPT='application/json, */*')
            self.assertEqual(r.status_code, 200, r.content[:200])
            cells = {v for ws in load_workbook(io.BytesIO(r.content), read_only=True).worksheets
                     for row in ws.iter_rows(values_only=True) for v in row}
            return sorted(x for x in ('MLH1', 'MLH2', 'ML1', 'ML2') if x in cells)

        one = resorts(c, property=self.p1.pk)
        self.assertTrue(one and all(x.endswith('1') for x in one), one)
        for extra, error in (({}, 'Choose the property to export.'),
                             ({'property': 'all'}, 'Choose one property: exporting several at once is for the site owner only.'),
                             ({'property': 999999}, 'That property is not in your working scope.')):
            r = c.post(url, {'domain': 'room-types', **extra}, HTTP_ACCEPT='application/json')
            self.assertEqual((r.status_code, r.json()['error']), (400, error))
        self.assertFalse(c.get('/api/app/mappings/').json()['excel_export']['all'])

        # a scope of one property: no choice to make
        c.post('/api/app/scope/', {'value': f'property:{self.p2.pk}'}, content_type='application/json')
        self.assertTrue(resorts(c) and all(x.endswith('2') for x in resorts(c)))

        owner = User.objects.create_superuser(email='mlowner@example.com', username='mlowner', password='x')
        o = self.login(owner)
        o.post('/api/app/scope/', {'value': 'all'}, content_type='application/json')
        self.assertTrue(o.get('/api/app/mappings/room-types/detail/').json()['excel_export']['all'])
        both = resorts(o, property='all')
        self.assertEqual(len(both), 2 * len(resorts(o, property=self.p1.pk)), both)

    def test_import_comes_back_to_the_list(self):
        from unittest import mock
        c = self.login(self.admin)
        with mock.patch('apps.settings.mappings.services.workbook.start_import', return_value=('success', 'Queued.')) as start:
            c.post('/api/app/mappings/import/', {'next': '/mappings/room-types/detail?property=1'})
            c.post('/api/app/mappings/import/', {'next': 'https://evil.example/'})
        self.assertEqual([call.args[3] for call in start.call_args_list], ['/mappings/room-types/detail?property=1', '/mappings'])

    def test_inline_and_bulk(self):
        url = f'/api/app/mappings/room-types/detail/{self.d1.pk}/mapping/'
        self.assertEqual(self.login(self.viewer).post(url, {'value': self.std[self.p1.pk].pk}, content_type='application/json').status_code, 403)
        c = self.login(self.admin)
        other = c.post(url, {'value': self.std[self.p2.pk].pk}, content_type='application/json')
        self.assertEqual(other.status_code, 400)                    # another property's standard code
        r = c.post(url, {'value': self.std[self.p1.pk].pk}, content_type='application/json').json()
        self.assertEqual(r['display'], 'KING - King')
        self.assertFalse(r['review'])                              # mapping a code is the review
        self.assertEqual(c.post(f'/api/app/mappings/room-types/detail/{self.d1.pk}/name/', {'value': ' '}, content_type='application/json').status_code, 400)
        self.assertEqual(c.post(f'/api/app/mappings/room-types/detail/{self.d1.pk}/name/', {'value': 'King deluxe'}, content_type='application/json').json()['value'], 'King deluxe')
        self.assertEqual(c.post(f'/api/app/mappings/room-types/detail/{self.d1.pk}/origin/', {'value': 1}, content_type='application/json').status_code, 404)
        b = c.post('/api/app/mappings/room-types/bulk/', {'mapping_id': self.std[self.p1.pk].pk, 'detail_ids': [self.d1.pk, self.d2.pk]},
                   content_type='application/json').json()
        self.assertEqual(b['level'], 'success')                    # d2 gets its own property's KING
        self.d2.refresh_from_db()
        self.assertEqual(self.d2.mapping_id, self.std[self.p2.pk].pk)


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppMappingFormApiTests(TestCase):
    """Forms, code pages, hierarchy, calendar, standard mappings and copy: the Django views' rules, as JSON."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.properties.core.models import Organization, Property
        from apps.settings.mappings.services.registry import MAPPING_DOMAIN_REGISTRY
        from apps.usermanagement.users.models import User, UserPropertyAccess
        org = Organization.objects.create(name='MF Org', slug='mf-org', code='MFORG')
        cls.p1 = Property.objects.create(organization=org, code='MF1', name='Form Hotel', resort='MFH1')
        cls.p2 = Property.objects.create(organization=org, code='MF2', name='Copy Hotel', resort='MFH2')
        cls.admin = User.objects.create_user(email='mfadmin@example.com', username='mfadmin', password='x')
        cls.viewer = User.objects.create_user(email='mfviewer@example.com', username='mfviewer', password='x')
        cls.admin.groups.add(Group.objects.get_or_create(name='Admin')[0])
        cls.viewer.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        for u in (cls.admin, cls.viewer):
            for p in (cls.p1, cls.p2):
                UserPropertyAccess.objects.create(user=u, property=p)
        c = cls.c = MAPPING_DOMAIN_REGISTRY['room-types']
        cls.group = c['group_model'].objects.create(property=cls.p1, code='GR', name='Guest Rooms')
        cls.cat = c['category_model'].objects.create(property=cls.p1, code='STD', name='Standard', group=cls.group)
        cls.std = c['mapping_model'].objects.create(property=cls.p1, code='KING', name='King', category=cls.cat)
        cls.other_cat = c['category_model'].objects.create(
            property=cls.p2, code='STD', name='Standard 2', group=c['group_model'].objects.create(property=cls.p2, code='GR', name='G2'))
        cls.d1 = c['detail_model'].objects.create(property=cls.p1, code='K1', name='King room', mapping=cls.std)

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def test_viewer_reads_but_cannot_change(self):
        c = self.login(self.viewer)
        for url in ('/api/app/mappings/room-types/detail/new/', f'/api/app/mappings/room-types/detail/{self.d1.pk}/edit/',
                    '/api/app/mappings/standard/', '/api/app/mappings/copy/'):
            self.assertEqual(c.get(url).status_code, 403, url)
        self.assertEqual(c.delete(f'/api/app/mappings/room-types/mapping/{self.std.pk}/').status_code, 403)
        d = c.get(f'/api/app/mappings/room-types/detail/{self.d1.pk}/').json()
        self.assertEqual((d['code'], d['mapped'], d['can_manage']), ('K1', 'KING - King', False))
        self.assertEqual([p['value']['code'] for p in d['path']], ['GR', 'STD', 'KING'])
        m = c.get(f'/api/app/mappings/room-types/mapping/{self.std.pk}/').json()
        self.assertEqual([x['code'] for x in m['codes']], ['K1'])
        t = c.get(f'/api/app/mappings/room-types/tree/?property={self.p1.pk}').json()
        self.assertEqual(t['tree'][0]['children'][0]['children'][0]['code'], 'KING')
        self.assertIsNone(t['tree'][0]['edit'])                       # a Viewer gets no edit links
        self.assertEqual(c.get('/api/app/mappings/calendar/').status_code, 200)
        self.assertEqual(c.get('/api/app/mappings/room-types/group/1/').status_code, 404)   # groups have no page

    def test_create_edit_delete(self):
        c = self.login(self.admin)
        f = c.get(f'/api/app/mappings/room-types/mapping/new/?property={self.p1.pk}').json()
        fields = {x['name']: x for x in f['form']['fields']}
        self.assertEqual([x['value'] for x in fields['category']['choices']], [str(self.cat.pk)])   # only that property's
        self.assertTrue(fields['is_active']['status'])
        bad = c.post('/api/app/mappings/room-types/mapping/new/', {'property': self.p1.pk, 'category': self.other_cat.pk,
                                                                   'code': 'QUEEN', 'name': 'Queen', 'sort_order': 0},
                     content_type='application/json')
        self.assertEqual(bad.status_code, 400)                        # another property's category
        r = c.post('/api/app/mappings/room-types/mapping/new/?q=Q', {'property': self.p1.pk, 'category': self.cat.pk,
                   'code': 'QUEEN', 'name': 'Queen', 'sort_order': 0, 'is_active': True}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['next'], '/mappings/room-types/detail?q=Q')   # back to the list, filters kept
        queen = self.c['mapping_model'].objects.get(property=self.p1, code='QUEEN')
        self.assertEqual(queen.created_by, self.admin)
        e = c.get(f'/api/app/mappings/room-types/detail/{self.d1.pk}/edit/').json()
        self.assertTrue({x['name']: x for x in e['form']['fields']}['property']['disabled'])
        r = c.post(f'/api/app/mappings/room-types/detail/{self.d1.pk}/edit/', {'property': self.p2.pk, 'mapping': queen.pk, 'code': 'K1',
                   'name': 'King room', 'sort_order': 0, 'is_active': True, 'is_review_required': True}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['next'], f'/mappings/room-types/detail/{self.d1.pk}')
        self.d1.refresh_from_db()
        self.assertEqual((self.d1.property_id, self.d1.mapping_id, self.d1.is_review_required), (self.p1.pk, queen.pk, False))
        protected = c.delete(f'/api/app/mappings/room-types/group/{self.group.pk}/')
        self.assertEqual(protected.status_code, 400)                   # its categories still use it (PROTECT)
        self.assertEqual(c.delete(f'/api/app/mappings/room-types/mapping/{self.std.pk}/').status_code, 200)
        self.assertEqual(c.delete(f'/api/app/mappings/room-types/detail/{self.d1.pk}/').status_code, 404)  # codes come from the PMS

    def test_rate_code_commission(self):
        """Rate codes carry the PMS commission code and flag, and a commission % the user enters (0 to 100)."""
        from apps.properties.core.setup_workbook import rate_rows
        from apps.settings.mappings.models import RateCodeDetail
        from apps.settings.mappings.services.registry import DOMAINS
        rate = RateCodeDetail.objects.create(property=self.p1, code='BAR', name='Best available', commission_code='CEN',
                                             commissionable='Y')
        c = self.login(self.admin)
        url = f'/api/app/mappings/rate-codes/detail/{rate.pk}/edit/'
        fields = {x['name']: x for x in c.get(url).json()['form']['fields']}
        self.assertTrue({'commission_code', 'commissionable', 'commission_percent'} <= set(fields))
        self.assertEqual((fields['commission_code']['value'], fields['commission_percent']['kind']), ('CEN', 'number'))
        base = {'property': self.p1.pk, 'code': 'BAR', 'name': 'Best available', 'commission_code': 'CEN',
                'commissionable': 'Y', 'sort_order': 0, 'is_active': True}
        self.assertEqual(c.post(url, {**base, 'commission_percent': '150'}, content_type='application/json').status_code, 400)
        r = c.post(url, {**base, 'commission_percent': '12.5'}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        rate.refresh_from_db()
        self.assertEqual(str(rate.commission_percent), '12.50')
        listing = c.get(f'/api/app/mappings/rate-codes/detail/?property={self.p1.pk}').json()
        self.assertIn('Commission %', listing['headers'])
        self.assertIn('12.5%', str(listing['rows']))
        d = next(x for x in DOMAINS if x.key == 'rate-codes')
        self.assertEqual({k: rate_rows(d, self.p1)[0][k] for k in ('commission_code', 'commissionable', 'commission_percent')},
                         {'commission_code': 'CEN', 'commissionable': 'Y', 'commission_percent': '12.5'})   # the Excel sheet
        # The list: the commission cell is edited in place, and links lead to the lists rate codes take their mappings from.
        cell = next(x for x in listing['rows'][0]['cells'] if x.get('field') == 'commission_percent')
        self.assertEqual((cell['type'], cell['value'], cell['display'], cell['hint']), ('percent', '12.5', '12.5%', 'Commissionable'))
        self.assertEqual([x['label'] for x in listing['related']], ['Segmentation', 'Booking sources'])
        self.assertIn('Booking source', listing['headers'])
        self.assertTrue(all(f'property={self.p1.pk}' in (x['route'] or x['href']) for x in listing['related']))
        save = f'/api/app/mappings/rate-codes/detail/{rate.pk}/commission_percent/'
        r = c.post(save, {'value': '7.25'}, content_type='application/json')
        self.assertEqual((r.status_code, r.json()), (200, {'value': '7.25', 'display': '7.25%'}))
        for bad in ('101', '-1', 'abc', '1.234'):
            self.assertEqual(c.post(save, {'value': bad}, content_type='application/json').status_code, 400, bad)
        rate.refresh_from_db()
        self.assertEqual(str(rate.commission_percent), '7.25')
        self.assertEqual(c.post(save, {'value': ''}, content_type='application/json').json(), {'value': '', 'display': ''})
        rate.refresh_from_db()
        self.assertIsNone(rate.commission_percent)
        self.assertEqual(self.login(self.viewer).post(save, {'value': '5'}, content_type='application/json').status_code, 403)
        other = c.get(f'/api/app/mappings/{self.c["key"]}/detail/').json()
        self.assertEqual(other['related'], [])

    def test_origin_and_booking_source_names(self):
        """Origin = the PMS channel codes, Booking Source = the PMS origins of booking; Excel files made before the
        names were swapped are refused, so their codes never land in the other list."""
        import io
        from openpyxl import Workbook
        from apps.properties.core import setup_workbook as sw
        from apps.settings.mappings.services.registry import MAPPING_DOMAIN_REGISTRY as R
        self.assertEqual((R['booking-sources']['label'], R['booking-sources']['opera_source'].table), ('Origin', 'config.channel_codes'))
        self.assertEqual((R['origins']['label'], R['origins']['opera_source'].table), ('Booking Source', 'config.origins_of_booking'))
        titles = [x.title for x in sw.sheet_specs(['origins', 'booking-sources'], setup=False)]
        self.assertEqual(sorted(titles), ['Booking Source (source)', 'Booking Source (source) codes', 'Origin (channel)', 'Origin (channel) codes'])
        wb = Workbook()
        wb.active.title = 'Origin codes'
        wb.create_sheet(sw.LISTS)['Z1'] = sw.MARKER_MAPPINGS
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        with self.assertRaisesMessage(sw.SetupError, 'made before Origin and Booking Source were renamed'):
            sw.load_workbook_file(buf, self.admin, check_only=True, expect='mappings', allowed_ids=[self.p1.pk])

    def test_copy_and_standard(self):
        c = self.login(self.admin)
        self.assertIn('source_property', [x['name'] for x in c.get('/api/app/mappings/copy/').json()['form']['fields']])
        same = c.post('/api/app/mappings/copy/', {'source_property': self.p1.pk, 'target_property': self.p1.pk,
                      'domain_keys': ['room-types'], 'copy_groups': True, 'mode': 'skip'}, content_type='application/json')
        self.assertEqual(same.status_code, 400)
        r = c.post('/api/app/mappings/copy/', {'source_property': self.p1.pk, 'target_property': self.p2.pk, 'domain_keys': ['room-types'],
                   'copy_groups': True, 'copy_categories': True, 'copy_mappings': True, 'mode': 'skip'}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(self.c['mapping_model'].objects.filter(property=self.p2, code='KING').exists())
        c.post('/api/app/scope/', {'value': 'all'}, content_type='application/json')
        s = c.get('/api/app/mappings/standard/').json()
        self.assertIn('template', [x['name'] for x in s['form']['fields']])
        p = c.post('/api/app/mappings/standard/', {'template': self.p1.pk, 'action': 'preview'}, content_type='application/json')
        self.assertEqual(p.status_code, 200, p.content)
        self.assertIn('Copy Hotel', [x['name'] for x in p.json()['preview']['rows']])


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppPropertyAdminApiTests(TestCase):
    """Attributes (Owner/Admin), organizations (site team adds, Owner/Admin of the whole organization edits), clusters."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.properties.core.models import Organization, Property, PropertyAttribute, PropertyAttributeValue
        from apps.usermanagement.users.models import User, UserOrganizationAccess, UserPropertyAccess
        cls.org = Organization.objects.create(name='Adm Org', slug='adm-org', code='ADMORG')
        cls.other = Organization.objects.create(name='Far Org', slug='far-org', code='FARORG')
        cls.p1 = Property.objects.create(organization=cls.org, code='AD1', name='Admin Hotel', resort='ADM1')
        cls.region = PropertyAttribute.objects.create(organization=cls.org, key='zone_x', label='Zone X', data_type='text')
        cls.brand = PropertyAttribute.objects.create(organization=cls.org, key='brand_x', label='Brand X', data_type='text')
        PropertyAttributeValue.objects.create(property=cls.p1, attribute=cls.region, value='GCC')
        cls.site = User.objects.create_superuser(email='site@example.com', username='site', password='x')
        cls.admin = User.objects.create_user(email='aadmin@example.com', username='aadmin', password='x')
        cls.viewer = User.objects.create_user(email='aviewer@example.com', username='aviewer', password='x')
        cls.admin.groups.add(Group.objects.get_or_create(name='Admin')[0])
        cls.viewer.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        for u in (cls.admin, cls.viewer):
            UserPropertyAccess.objects.create(user=u, property=cls.p1)
        UserOrganizationAccess.objects.create(user=cls.admin, organization=cls.org)

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def test_attributes(self):
        v = self.login(self.viewer)
        d = v.get('/api/app/attributes/').json()
        self.assertTrue({'Zone X', 'Brand X'} <= {r['label'] for r in d['rows']})   # with the seeded defaults
        self.assertFalse(d['can_manage'])
        self.assertEqual([r['label'] for r in v.get('/api/app/attributes/', {'q': 'zone x'}).json()['rows']], ['Zone X'])
        self.assertEqual(v.get('/api/app/entity/attribute/new/').status_code, 403)
        self.assertEqual(v.post('/api/app/attributes/delete/', {'ids': [self.region.pk]}, content_type='application/json').status_code, 403)
        a = self.login(self.admin)
        bad = a.post('/api/app/entity/attribute/new/', {'organization': self.org.pk, 'label': 'Tier', 'data_type': 'choice',
                                                        'sort_order': 0, 'is_active': True}, content_type='application/json')
        self.assertEqual(bad.status_code, 400)                        # a choice attribute needs values
        r = a.post('/api/app/entity/attribute/new/', {'organization': self.org.pk, 'label': 'Tier', 'data_type': 'choice',
                   'choices_text': 'A\nB', 'sort_order': 0, 'is_active': True}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()['next']['route'], r.json()['message']), ('/attributes', 'Attribute "Tier" saved (key: tier).'))
        e = a.get(f'/api/app/entity/attribute/{self.region.pk}/').json()
        self.assertTrue({f['name']: f for f in e['form']['fields']}['organization']['disabled'])
        b = a.post('/api/app/attributes/delete/', {'ids': [self.region.pk, self.brand.pk]}, content_type='application/json').json()
        self.assertEqual(b['message'], '2 attributes (Brand X, Zone X) and 1 value deleted.')
        self.assertEqual(a.post('/api/app/attributes/delete/', {'ids': []}, content_type='application/json').status_code, 400)

    def test_organizations_and_clusters(self):
        a = self.login(self.admin)
        self.assertEqual(a.get('/api/app/entity/organization/new/').status_code, 403)          # site team only
        self.assertEqual(a.get(f'/api/app/entity/organization/{self.other.pk}/').status_code, 403)
        r = a.post(f'/api/app/entity/organization/{self.org.pk}/', {'name': 'Adm Org', 'code': 'ADMORG', 'legal_name': 'Adm LLC',
                   'business_type': 'hotel_group', 'is_active': True}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['next']['route'], f'/organizations/{self.org.pk}')
        c = a.post('/api/app/entity/cluster/new/?next=/properties/properties/new/', {'organization': self.org.pk, 'name': 'Jumeirah',
                   'is_active': True}, content_type='application/json')
        self.assertEqual(c.status_code, 200, c.content)
        self.assertIn('cluster=', c.json()['next']['route'])                   # back to the property form with it chosen
        self.assertEqual(self.login(self.viewer).get('/api/app/entity/cluster/new/').status_code, 403)
        s = self.login(self.site)
        n = s.post('/api/app/entity/organization/new/', {'name': 'New Co', 'business_type': 'hotel_group', 'is_active': True}, content_type='application/json')
        self.assertEqual(n.status_code, 200, n.content)
        self.assertEqual(n.json()['message'], 'Organization New Co added.')
        from apps.properties.core.models import Organization
        self.assertEqual(Organization.objects.get(name='New Co').code, 'NEW-CO')   # derived from the name
        detail = s.get(f'/api/app/organizations/{self.org.pk}/').json()
        self.assertEqual(detail['links']['edit']['route'], f'/organizations/{self.org.pk}/edit')

    def test_organization_standard_mapping(self):
        """A new organization picks the organization whose mappings its new properties copy (USALI Standard by
        default, or a sister organization); the property behind it is found per mapping type."""
        from apps.properties.core.models import Organization, Property
        from apps.settings.mappings.services.registry import MAPPING_DOMAIN_REGISTRY
        from apps.settings.mappings.services.standardize import _org_peers, hierarchy_domains
        usali_org = Organization.objects.create(name='USALI Standard', slug='usali', code='STANDARD')
        usali = Property.objects.create(organization=usali_org, code='STANDARD', name='USALI Standard', resort='STANDARD')
        usali_org.mapping_template = usali
        usali_org.save()
        s = self.login(self.site)
        form = s.get('/api/app/entity/organization/new/').json()['form']
        fields = {f['name']: f for f in form['fields']}
        self.assertNotIn('mapping_template', fields)                       # organizations, not properties
        field = fields['standard_organization']
        self.assertEqual((field['label'], str(field['value'])), ('Standard mapping', str(usali_org.pk)))   # the default
        self.assertIn('USALI Standard (recommended)', str(field))
        self.assertIn('Far Org', str(field))
        self.assertNotIn('standard_organization', {f['name'] for f in s.get(f'/api/app/entity/organization/{usali_org.pk}/').json()['form']['fields']})
        r = s.post('/api/app/entity/organization/new/', {'name': 'Std Co', 'business_type': 'hotel_group', 'is_active': True,
                   'standard_organization': usali_org.pk}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        org = Organization.objects.get(name='Std Co')
        self.assertEqual(org.standard_organization, usali_org)
        new = s.get('/api/app/properties/new/?manual=1').json()
        self.assertEqual([m['key'] for m in new['mapping_sources']], ['peers', 'property', 'none'])
        self.assertEqual(new['org_standards'][str(org.pk)]['label'], 'USALI Standard')
        self.assertIn('not chosen yet', new['org_standards'][str(self.other.pk)]['label'])
        # the hierarchy comes from the standard organization's property, although it is another organization's
        c = MAPPING_DOMAIN_REGISTRY['room-types']

        def hierarchy(prop):
            g = c['group_model'].objects.create(property=prop, code='GR', name='Guest Rooms')
            cat = c['category_model'].objects.create(property=prop, code='STD', name='Standard', group=g)
            c['mapping_model'].objects.create(property=prop, code='KING', name='King', category=cat)
        hierarchy(usali)
        domain = next(d for d in hierarchy_domains() if d.mapping_model is c['mapping_model'])
        first = Property.objects.create(organization=org, code='SC1', name='Std Hotel', resort='SC1')
        self.assertEqual(_org_peers(domain, first), [usali])
        # a sister organization: its mapped property supplies the hierarchy, before the organization's own properties
        sister = Property.objects.create(organization=self.other, code='FR1', name='Far Hotel', resort='FR1')
        hierarchy(sister)
        hierarchy(first)
        org.standard_organization = self.other
        org.save()
        second = Property.objects.create(organization=org, code='SC2', name='Std Hotel Two', resort='SC2')
        self.assertEqual(_org_peers(domain, Property.objects.get(pk=second.pk)), [sister, first])


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppPropertyPagesApiTests(TestCase):
    """The property page (Owner/Admin edit, others view), a new property (site owner) and setup from Excel (site owner)."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.properties.core.models import Organization, Property, PropertyAttribute
        from apps.usermanagement.users.models import User, UserOrganizationAccess, UserPropertyAccess
        cls.org = Organization.objects.create(name='Page Org', slug='page-org', code='PAGEORG')
        cls.p1 = Property.objects.create(organization=cls.org, code='PG1', name='Page Hotel', resort='PGH1', currency='AED', timezone='Asia/Dubai')
        cls.tier = PropertyAttribute.objects.create(organization=cls.org, key='tier_x', label='Tier X', data_type='text')
        cls.site = User.objects.create_superuser(email='psite@example.com', username='psite', password='x')
        cls.admin = User.objects.create_user(email='padmin@example.com', username='padmin', password='x')
        cls.viewer = User.objects.create_user(email='pgviewer@example.com', username='pgviewer', password='x')
        cls.admin.groups.add(Group.objects.get_or_create(name='Admin')[0])
        cls.viewer.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        for u in (cls.admin, cls.viewer):
            UserPropertyAccess.objects.create(user=u, property=cls.p1)
        UserOrganizationAccess.objects.create(user=cls.admin, organization=cls.org)

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def values(self, form):
        return {f['name']: f['value'] for f in form['fields']}

    def test_property_page(self):
        url = f'/api/app/properties/{self.p1.pk}/page/'
        v = self.login(self.viewer)
        d = v.get(url).json()
        self.assertFalse(d['can_edit'])
        self.assertIn(f'attr_{self.tier.pk}', [r['name'] for r in d['attributes']['rows']])
        self.assertEqual(v.post(url, {'details': {}}, content_type='application/json').status_code, 403)
        a = self.login(self.admin)
        d = a.get(url).json()
        self.assertTrue(d['can_edit'])
        self.assertTrue({f['name']: f for f in d['details']['form']['fields']}['code']['disabled'])   # site owner only
        details = self.values(d['details']['form'])
        bad = a.post(url, {'details': {**details, 'name': ''}, 'attributes': {}}, content_type='application/json')
        self.assertEqual(bad.status_code, 400)
        self.assertTrue({f['name']: f for f in bad.json()['details']['form']['fields']}['name']['errors'])
        r = a.post(url, {'details': {**details, 'name': 'Page Hotel Two'}, 'attributes': {f'attr_{self.tier.pk}': 'Gold'}},
                   content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()['next']['route'], r.json()['message']), ('/properties', 'Page Hotel Two saved.'))
        self.assertEqual(self.p1.attribute_values.get(attribute=self.tier).value, 'Gold')
        add = a.post(url, {'add_attribute': {'label': 'Brand Y', 'data_type': 'text'}}, content_type='application/json').json()
        self.assertTrue(add['edit'].startswith('attr_'))

    def test_new_property_from_opera_takes_total_rooms(self):
        """Step 2 from a PMS resort: name and city from property_def, total rooms from the latest daily file (KWARGS)."""
        from unittest import mock
        row = {'resort': 'KWG1', 'name': 'Kwargs Hotel', 'city': 'Dubai', 'country_code': 'AE', 'currency_code': 'AED',
               'timezone_region': 'Asia/Dubai', 'total_rooms': 491}
        with mock.patch('apps.properties.core.views.opera_resorts_to_set_up', return_value=[row]):
            f = self.login(self.site).get('/api/app/properties/new/?resort=KWG1').json()
        values = self.values(f['form'])
        self.assertEqual((values['name'], str(values['total_rooms'])), ('Kwargs Hotel', '491'))   # still editable
        self.assertFalse({x['name']: x for x in f['form']['fields']}['total_rooms']['disabled'])

    def test_new_property_and_setup(self):
        a = self.login(self.admin)
        self.assertEqual(a.get('/api/app/properties/new/').status_code, 403)
        self.assertEqual(a.get('/api/app/properties/setup/').status_code, 403)
        s = self.login(self.site)
        self.assertEqual(s.get('/api/app/properties/new/').json()['step'], 1)
        self.assertEqual(s.get('/api/app/properties/new/?resort=NOPE').status_code, 400)
        f = s.get('/api/app/properties/new/?manual=1').json()
        self.assertEqual(f['step'], 2)
        values = {**self.values(f['form']), 'organization': self.org.pk, 'name': 'Hand Hotel', 'code': 'HAND1', 'resort': 'HND1',
                  'total_rooms': 10, 'mapping_source': 'none'}
        r = s.post('/api/app/properties/new/?manual=1', values, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        from apps.properties.core.models import Property
        new = Property.objects.get(code='HAND1')
        self.assertEqual(r.json()['next']['route'], f'/properties/{new.pk}?step=3')
        dup = s.post('/api/app/properties/new/?manual=1', {**values, 'name': 'Other'}, content_type='application/json')
        self.assertEqual(dup.status_code, 400)                        # the code is already used
        self.assertIn('Code HAND1 is already used', str(dup.content))
        self.assertNotIn('already a property', str(dup.content))     # the resort may be shared
        same_resort = s.post('/api/app/properties/new/?manual=1', {**values, 'name': 'Hand Two', 'code': 'HAND2'},
                             content_type='application/json')
        self.assertEqual(same_resort.status_code, 200, same_resort.content)
        self.assertEqual(Property.objects.filter(resort='HND1').count(), 2)
        g = s.get('/api/app/properties/setup/').json()
        self.assertIn('properties', [x['name'] for x in g['gen']['fields']])
        wb = s.post('/api/app/properties/setup/', {**self.values(g['gen']), 'action': 'generate', 'properties': [str(self.p1.pk)]},
                    content_type='application/json')
        self.assertEqual(wb.status_code, 200, wb.content[:300])
        self.assertIn('spreadsheetml', wb['Content-Type'])
        from django.core.files.uploadedfile import SimpleUploadedFile
        bad = s.post('/api/app/properties/setup/', {'action': 'check', 'file': SimpleUploadedFile('x.csv', b'a,b')})
        self.assertEqual(bad.status_code, 400)
        self.assertTrue({x['name']: x for x in bad.json()['upload']['fields']}['file']['errors'])


class AppPlanningApiTests(TestCase):
    """Budget and Forecast: everyone with access views, an Owner/Admin/Manager changes figures, an Owner/Admin approves."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.properties.core.models import Organization, Property
        from apps.usermanagement.users.models import User, UserOrganizationAccess, UserPropertyAccess
        cls.org = Organization.objects.create(name='Plan Org', slug='plan-org', code='PLANORG')
        cls.p1 = Property.objects.create(organization=cls.org, code='PL1', name='Plan Hotel', resort='PLH1', currency='AED', timezone='Asia/Dubai')
        cls.admin = User.objects.create_user(email='pladmin@example.com', username='pladmin', password='x')
        cls.manager = User.objects.create_user(email='plmanager@example.com', username='plmanager', password='x')
        cls.viewer = User.objects.create_user(email='plviewer@example.com', username='plviewer', password='x')
        for user, role in ((cls.admin, 'Admin'), (cls.manager, 'Manager'), (cls.viewer, 'Viewer')):
            user.groups.add(Group.objects.get_or_create(name=role)[0])
            UserPropertyAccess.objects.create(user=user, property=cls.p1)
        UserOrganizationAccess.objects.create(user=cls.admin, organization=cls.org)

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def new_version(self, c, kind='budget', name='Plan A'):
        from django.utils import timezone
        return c.post(f'/api/app/planning/{kind}/versions/new/', {'scope': 'property', 'property': self.p1.pk, 'name': name,
                                                                  'year': timezone.localdate().year}, content_type='application/json')

    def test_home_and_access(self):
        v = self.login(self.viewer)
        self.assertEqual(v.get('/api/app/planning/nothing/').status_code, 404)
        d = v.get('/api/app/planning/budget/').json()
        self.assertEqual(d['plan']['kind'], 'budget')
        self.assertFalse(d['can_edit'])
        self.assertEqual([s['key'] for s in d['steps']], ['versions', 'monthly', 'segments', 'daily', 'import'])
        self.assertEqual(d['days_url'], '/planning/budget/trend/days/')
        self.assertNotIn('system', d)
        self.assertEqual(self.new_version(v).status_code, 403)
        f = v.get('/api/app/planning/forecast/').json()
        self.assertTrue(f['plan']['is_forecast'])
        self.assertFalse(f['system']['can_run'])
        self.assertEqual(v.post('/api/app/planning/forecast/system/run/', {}, content_type='application/json').status_code, 403)
        self.assertEqual(v.get('/api/app/planning/forecast/system/').status_code, 200)

    def test_version_lifecycle(self):
        from apps.planning.budget.models import BudgetVersion
        m = self.login(self.manager)
        r = self.new_version(m)
        self.assertEqual(r.status_code, 200, r.content)
        version = BudgetVersion.objects.get(name='Plan A')
        self.assertEqual(r.json()['next']['route'], f'/planning/budget/versions/{version.pk}')
        self.assertEqual(self.new_version(m).json()['level'], 'error')        # the same name twice
        d = m.get(f'/api/app/planning/budget/versions/{version.pk}/').json()
        self.assertTrue(d['can_edit'])
        self.assertFalse(d['can_approve'])
        self.assertEqual(d['version']['status'], 'draft')
        self.assertEqual([r['resort'] for r in d['rows']], ['PLH1'])
        url = f'/api/app/planning/budget/versions/{version.pk}/action/'
        self.assertEqual(m.post(url, {'action': 'approve'}, content_type='application/json').status_code, 403)
        bad = m.post(url, {'action': 'nonsense'}, content_type='application/json')
        self.assertEqual((bad.status_code, bad.json()['message']), (400, 'Unknown action.'))
        # the editor's frame, and its grid through the Django endpoint
        e = m.get(f'/api/app/planning/budget/versions/{version.pk}/editor/').json()
        self.assertEqual((e['property']['id'], e['grid']), (self.p1.pk, f'/planning/budget/versions/{version.pk}/grid/'))
        self.assertEqual(m.get(e['grid'], {'property': self.p1.pk}).status_code, 200)
        # a forecast version is not a budget
        self.assertEqual(m.get(f'/api/app/planning/forecast/versions/{version.pk}/').status_code, 404)
        a = self.login(self.admin)
        self.assertTrue(a.get(f'/api/app/planning/budget/versions/{version.pk}/').json()['can_approve'])
        gone = m.post(url, {'action': 'delete'}, content_type='application/json').json()
        self.assertEqual(gone['next']['route'].split('?')[0], '/planning/budget')
        self.assertFalse(BudgetVersion.objects.filter(pk=version.pk).exists())

    def test_forecast_version(self):
        from apps.planning.budget.models import BudgetVersion
        m = self.login(self.manager)
        r = self.new_version(m, 'forecast', 'Fc A')
        self.assertEqual(r.status_code, 200, r.content)
        version = BudgetVersion.objects.get(name='Fc A')
        self.assertEqual(version.kind, 'forecast')
        self.assertEqual(r.json()['next']['route'], f'/planning/forecast/versions/{version.pk}')
        self.assertEqual(m.get('/api/app/planning/forecast/').json()['versions'][0]['open']['route'], f'/planning/forecast/versions/{version.pk}')
        bad = m.post('/api/app/planning/forecast/system/apply/', {'property': self.p1.pk, 'version': version.pk}, content_type='application/json')
        self.assertEqual(bad.status_code, 400)                                  # no system forecast run yet
        tpl = m.get('/api/app/planning/forecast/template/', {'version': version.pk, 'granularity': 'month'})
        self.assertIn(tpl.status_code, (200, 400))


    def test_actual_update(self):
        """Actual update: the four extra lines, by month, months that have started, last year and this year."""
        import json
        from datetime import date
        from unittest import mock
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.planning.budget.models import BudgetLine, BudgetVersion
        y = date.today().year
        june = mock.patch('apps.planning.budget.actuals.timezone.localdate', return_value=date(y, 6, 15))
        june.start()
        self.addCleanup(june.stop)
        m = self.login(self.manager)
        d = m.get('/api/app/planning/actual/').json()
        self.assertTrue(d['plan']['is_actual'])
        self.assertEqual((d['plan']['label'], d['plan']['noun']), ('Actual update', 'actual update'))
        self.assertEqual([s['key'] for s in d['steps']], ['versions', 'monthly', 'import'])
        self.assertEqual(d['years'], [y - 1, y])
        self.assertIsNone(d['chart'])
        self.assertEqual(d['adjustments']['open'], [True] * 6 + [False] * 6)
        nxt = m.post('/api/app/planning/actual/versions/new/', {'scope': 'property', 'property': self.p1.pk, 'name': 'Act next',
                                                                 'year': y + 1}, content_type='application/json')
        self.assertIn(f'{y - 1} and {y}', nxt.json()['message'])                 # no actuals next year
        r = self.new_version(m, 'actual', 'Act A')
        self.assertEqual(r.status_code, 200, r.content)
        version = BudgetVersion.objects.get(name='Act A')
        self.assertEqual((version.kind, r.json()['next']['route']), ('actual', f'/planning/actual/versions/{version.pk}'))
        page = m.get(f'/api/app/planning/actual/versions/{version.pk}/').json()
        self.assertEqual([st['key'] for st in page['steps']], ['figures', 'approval', 'approval', 'database'])
        self.assertEqual(page['published']['table'].split('.')[-1], 'actual_adjustment')
        # the grid: only the four extra lines, months that have started are open
        grid_url = f'/planning/actual/versions/{version.pk}/grid/?property={self.p1.pk}'
        g = m.get(grid_url).json()
        self.assertEqual([row['code'] for row in g['rows']], ['SERVICE_CHARGE', 'ADJUSTMENT', 'REBATE', 'HEDGE'])
        self.assertEqual((g['open'], g['kind']), ([True] * 6 + [False] * 6, 'actual'))

        def change(row, month, value, day=None):
            body = {'op': 'set', 'row': row, 'month': month, 'metric': 'revenue', 'value': value}
            if day:
                body['day'] = day
            return m.post(grid_url, json.dumps(body), content_type='application/json')

        self.assertEqual(change('x:adjustment', 3, '-1500').status_code, 200)    # negative amounts allowed
        self.assertEqual(change('x:hedge', 6, '250').status_code, 200)            # this month is open
        self.assertIn('has not started', change('x:rebate', 7, '10').json()['error'])
        self.assertIn('by month', change('x:rebate', 3, '10', day=2).json()['error'])
        self.assertIn('service charges, adjustment, rebate and hedge only', change('x:capacity', 3, '100').json()['error'])
        self.assertEqual(sorted(BudgetLine.objects.filter(version=version).values_list('line_type', 'period', 'revenue')),
                         [('adjustment', date(y, 3, 1), -1500), ('hedge', date(y, 6, 1), 250)])
        # no daily phasing
        phase = m.post(f'/api/app/planning/actual/versions/{version.pk}/action/', {'action': 'phase', 'method': 'even'},
                       content_type='application/json')
        self.assertIn('no daily phasing', phase.json()['message'])
        # the template: by month, the six started months, the four lines; the upload checks the same rules
        from io import BytesIO
        from openpyxl import Workbook, load_workbook
        tpl = m.get('/api/app/planning/actual/template/', {'version': version.pk, 'granularity': 'day'})
        self.assertEqual(tpl.status_code, 200)
        rows = list(load_workbook(BytesIO(tpl.content)).worksheets[0].iter_rows(min_row=2, values_only=True))
        self.assertEqual(len(rows), 6 * 4)
        self.assertEqual({r[2] for r in rows}, {'SERVICE_CHARGE', 'ADJUSTMENT', 'REBATE', 'HEDGE'})
        self.assertEqual(max(r[1] for r in rows).date(), date(y, 6, 1))

        def upload(lines):
            from apps.planning.budget.loading import load_file
            wb = Workbook()
            wb.active.append(['resort_code', 'date', 'segment_code', 'segment_name', 'currency', 'room_nights', 'revenue'])
            for line in lines:
                wb.active.append(line)
            buf = BytesIO()
            wb.save(buf)
            return load_file(version, SimpleUploadedFile('act.xlsx', buf.getvalue()), self.manager)

        bad = upload([['PLH1', date(y, 8, 1), 'REBATE', '', 'AED', None, 5],
                      ['PLH1', date(y, 2, 1), 'CAPACITY', '', 'AED', 100, None],
                      ['PLH1', date(y, 2, 3), 'REBATE', '', 'AED', None, 5]])
        self.assertEqual([e[0] for e in bad.errors], [2, 3, 4])
        good = upload([['PLH1', date(y, 1, 1), 'SERVICE_CHARGE', '', 'AED', None, 900]])
        self.assertTrue(good.ok, good.errors)
        # approved and active: the home page shows the adjustments in force
        a = self.login(self.admin)
        url = f'/api/app/planning/actual/versions/{version.pk}/action/'
        self.assertEqual(a.post(url, {'action': 'approve'}, content_type='application/json').status_code, 200)
        self.assertEqual(a.post(url, {'action': 'activate'}, content_type='application/json').status_code, 200)
        t = m.get('/api/app/planning/actual/').json()['adjustments']['tables'][0]
        self.assertEqual((t['currency'], t['year_total']), ('AED', 900 - 1500 + 250))
        self.assertEqual({r['code']: r['total'] for r in t['rows']}, {'SERVICE_CHARGE': 900, 'ADJUSTMENT': -1500, 'REBATE': 0, 'HEDGE': 250})
        # an actual update is neither a budget nor a forecast
        self.assertEqual(m.get(f'/api/app/planning/budget/versions/{version.pk}/').status_code, 404)
        # the Django URLs open the Angular pages; the classic pages still render
        from django.test import override_settings
        from django.urls import reverse
        self.assertEqual(m.get(reverse('actual:home'))['Location'], '/planning/actual')
        self.assertEqual(m.get(reverse('actual:editor', args=[version.pk]))['Location'], f'/planning/actual/versions/{version.pk}/edit')
        with override_settings(ANGULAR_FRONTEND=False):
            for name, args in (('actual:home', []), ('actual:version', [version.pk]), ('actual:editor', [version.pk])):
                self.assertEqual(m.get(reverse(name, args=args)).status_code, 200, name)

class AppPropertyImportApiTests(TestCase):
    """Import properties from Excel (replaces the import_properties command): site owner only, one template per
    organization with that organization's attribute columns, all or nothing."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.properties.core.models import Organization, Property, PropertyAttribute
        from apps.usermanagement.users.models import User, UserOrganizationAccess
        cls.org = Organization.objects.create(name='Import Org', slug='import-org', code='IMPORG')
        cls.other = Organization.objects.create(name='Other Org', slug='other-org', code='OTHORG')
        cls.p1 = Property.objects.create(organization=cls.org, code='IMP1', name='Import Hotel', resort='IMPH1', total_rooms=50)
        cls.p9 = Property.objects.create(organization=cls.other, code='OTH9', name='Other Hotel', resort='OTHH9')
        cls.brand = PropertyAttribute.objects.create(organization=cls.org, key='brand_z', label='Brand Z', data_type='choice',
                                                     choices=['Tryp', 'Ciel'])
        cls.opened = PropertyAttribute.objects.create(organization=cls.org, key='opened_z', label='Opened Z', data_type='date')
        cls.managed = PropertyAttribute.objects.create(organization=cls.org, key='managed_z', label='Managed Z', data_type='boolean')
        PropertyAttribute.objects.create(organization=cls.other, key='region_o', label='Region O', data_type='text')
        cls.site = User.objects.create_superuser(email='isite@example.com', username='isite', password='x')
        cls.admin = User.objects.create_user(email='iadmin@example.com', username='iadmin', password='x')
        cls.admin.groups.add(Group.objects.get_or_create(name='Admin')[0])
        UserOrganizationAccess.objects.create(user=cls.admin, organization=cls.org)

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def template(self, c, org, existing=1):
        import io
        from openpyxl import load_workbook
        r = c.get(f'/api/app/properties/import/template/?organization={org.pk}&existing={existing}')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertIn('spreadsheetml', r['Content-Type'])
        return load_workbook(io.BytesIO(r.content))

    def upload(self, c, wb, action, name='f.xlsx', **extra):
        import io
        from django.core.files.uploadedfile import SimpleUploadedFile
        if not isinstance(wb, bytes):
            out = io.BytesIO()
            wb.save(out)
            wb = out.getvalue()
        return c.post('/api/app/properties/import/', {'action': action, 'file': SimpleUploadedFile(name, wb), **extra})

    def test_site_owner_only(self):
        a = self.login(self.admin)
        self.assertEqual(a.get('/api/app/properties/import/').status_code, 403)
        self.assertEqual(a.get(f'/api/app/properties/import/template/?organization={self.org.pk}').status_code, 403)
        self.assertEqual(a.post('/api/app/properties/import/', {'action': 'check'}).status_code, 403)
        d = self.login(self.site).get('/api/app/properties/import/').json()
        org = {o['code']: o for o in d['organizations']}['IMPORG']
        self.assertEqual((org['attributes'], org['properties']), (3 + 14, 1))   # + the standard attributes every organization gets
        self.assertEqual(d['links']['back']['route'], '/properties/new')
        self.assertEqual(self.login(self.site).get('/api/app/properties/new/').json()['import']['route'], '/properties/import')

    def test_template_has_the_organizations_attribute_columns(self):
        s = self.login(self.site)
        ws = self.template(s, self.org)['Properties']
        header = [c.value for c in ws[1]]
        self.assertEqual(header[:3], ['Resort code *', 'Name', 'Code'])
        self.assertEqual(header[11:14], ['Brand Z', 'Managed Z', 'Opened Z'])  # after the 11 detail columns, by sort order
        self.assertIn('Booking.com ID', header)                    # a standard attribute
        self.assertNotIn('Region O', header)                      # another organization's attribute
        self.assertEqual(ws['A2'].value, 'IMPH1')                  # its existing property, pre-filled
        self.assertIsNone(self.template(s, self.org, existing=0)['Properties']['A2'].value)
        self.assertIn('Region O', [c.value for c in self.template(s, self.other)['Properties'][1]])
        self.assertEqual(s.get('/api/app/properties/import/template/').status_code, 400)

    def test_check_then_import_creates_and_updates(self):
        from apps.properties.core.models import Property, PropertyAttributeValue
        s = self.login(self.site)
        wb = self.template(s, self.org)
        ws = wb['Properties']
        header = [c.value for c in ws[1]]
        col = {h: i + 1 for i, h in enumerate(header)}
        ws.cell(2, col['Rooms'], 60)
        ws.cell(2, col['Brand Z'], 'tryp')                          # choice, any case
        for c, v in {'Resort code *': 'impn2', 'Name': 'New Import', 'Country': 'AE', 'Currency': 'AED', 'Rooms': 120,
                     'Cluster': 'JVC', 'Managed Z': 'Y', 'Opened Z': '2025-11-15'}.items():
            ws.cell(3, col[c], v)
        r = self.upload(s, wb, 'check', mappings='')
        self.assertEqual(r.status_code, 200, r.content)
        rep = r.json()['report']
        self.assertEqual((rep['created'], rep['updated'], rep['saved']), (1, 1, False))
        self.assertFalse(Property.objects.filter(resort='IMPN2').exists())     # check saves nothing
        r = self.upload(s, wb, 'load', mappings='')
        self.assertEqual(r.status_code, 200, r.content)
        new = Property.objects.get(resort='IMPN2')
        self.assertEqual((new.code, new.organization, new.timezone, new.cluster.name, new.total_rooms),
                         ('IMPN2', self.org, 'Asia/Dubai', 'JVC', 120))         # code = resort code, zone from the country
        vals = dict(PropertyAttributeValue.objects.filter(property=new).values_list('attribute__key', 'value'))
        self.assertEqual((vals['managed_z'], vals['opened_z']), ('true', '2025-11-15'))
        self.p1.refresh_from_db()
        self.assertEqual(self.p1.total_rooms, 60)
        self.assertEqual(self.p1.attribute_values.get(attribute=self.brand).value, 'Tryp')
        again = self.upload(s, self.template(s, self.org), 'load').json()['report']
        self.assertEqual((again['created'], again['updated'], again['unchanged']), (0, 0, 2))   # its own export changes nothing

    def test_all_or_nothing_and_refusals(self):
        from apps.properties.core.models import Property
        s = self.login(self.site)
        wb = self.template(s, self.org, existing=0)
        ws = wb['Properties']
        col = {c.value: i + 1 for i, c in enumerate(ws[1])}
        ws.cell(2, col['Resort code *'], 'GOOD1'); ws.cell(2, col['Name'], 'Good'); ws.cell(2, col['Country'], 'AE')
        ws.cell(2, col['Currency'], 'AED'); ws.cell(2, col['Rooms'], 10)
        ws.cell(3, col['Resort code *'], 'OTHH9'); ws.cell(3, col['Code'], 'oth9')  # another organization's property (by code)
        ws.cell(4, col['Resort code *'], 'BAD4'); ws.cell(4, col['Brand Z'], 'Hilton'); ws.cell(4, col['Name'], 'Bad')
        r = self.upload(s, wb, 'load')
        self.assertEqual(r.status_code, 400)
        errors = ' | '.join(r.json()['report']['errors'])
        self.assertIn('Row 3: oth9 belongs to OTHORG', errors)
        self.assertIn('Row 4: BAD4 Brand Z: choose one of Tryp, Ciel', errors)
        self.assertIn('Row 4: Country is required.', errors)
        self.assertFalse(Property.objects.filter(resort='GOOD1').exists())
        ws.cell(1, 1).value = 'Wrong'
        self.assertIn('the Resort code column is missing', self.upload(s, wb, 'check').json()['report']['errors'][-1])
        self.assertIn('not an Excel', self.upload(s, b'nonsense', 'check').json()['failure'])

    def test_a_resort_may_be_shared_but_not_a_code(self):
        from apps.properties.core.models import Property
        s = self.login(self.site)
        wb = self.template(s, self.org, existing=0)
        ws = wb['Properties']
        col = {c.value: i + 1 for i, c in enumerate(ws[1])}
        for row, code in ((2, 'SHR-A'), (3, 'SHR-B')):                              # same resort, two codes
            ws.cell(row, col['Resort code *'], 'SHR1'); ws.cell(row, col['Code'], code); ws.cell(row, col['Name'], f'Shared {code}')
            ws.cell(row, col['Country'], 'AE'); ws.cell(row, col['Currency'], 'AED'); ws.cell(row, col['Rooms'], 5)
        r = self.upload(s, wb, 'load')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(sorted(Property.objects.filter(resort='SHR1').values_list('code', flat=True)), ['SHR-A', 'SHR-B'])
        wb = self.template(s, self.org, existing=0)                                  # a code is still unique
        ws = wb['Properties']
        ws.cell(2, col['Resort code *'], 'SHR2'); ws.cell(2, col['Code'], 'OTH9'); ws.cell(2, col['Name'], 'Clash')
        ws.cell(2, col['Country'], 'AE'); ws.cell(2, col['Currency'], 'AED'); ws.cell(2, col['Rooms'], 5)
        errors = ' | '.join(self.upload(s, wb, 'check').json()['report']['errors'])
        self.assertIn('OTH9 belongs to OTHORG', errors)
        self.assertEqual(Property.by_ref('SHR1'), None)                              # shared resort: the code is needed
        self.assertEqual(Property.by_ref('shr-a').code, 'SHR-A')

    def test_csv_with_the_template_headers(self):
        from apps.properties.core.models import Property
        s = self.login(self.site)
        body = 'Resort code,Name,Country,Currency,Rooms,Brand Z,Opened Z\nCSV1,Csv Hotel,AE,AED,33,Ciel,11/15/2025\n'.encode()
        self.assertIn('Choose the organization', self.upload(s, body, 'load', name='p.csv').json()['failure'])
        r = self.upload(s, body, 'load', name='p.csv', organization=self.org.pk)
        self.assertEqual(r.status_code, 200, r.content)
        p = Property.objects.get(resort='CSV1')
        self.assertEqual(dict(p.attribute_values.values_list('attribute__key', 'value')),
                         {'brand_z': 'Ciel', 'opened_z': '2025-11-15'})
        bad = self.upload(s, 'Resort code,Colour\nX1,red\n'.encode(), 'check', name='p.csv', organization=self.org.pk)
        self.assertIn('column "Colour"', bad.json()['report']['errors'][0])


class InstallableAppTests(TestCase):
    """Installing the app (PWA): manifest, service worker and icons open without a session, with the right caching."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from apps.api.app import spa
        self.dist = Path(tempfile.mkdtemp())
        (self.dist / 'icons').mkdir()
        (self.dist / 'index.html').write_text('<html></html>')
        (self.dist / 'manifest.webmanifest').write_text('{"name": "Build name", "short_name": "Build name", "start_url": "/"}')
        for name in ('ngsw-worker.js', 'ngsw.json', 'safety-worker.js', 'main-OMHYWGQK.js', 'chunk-BRfHxb-H.js', 'icons/icon-192.png'):
            (self.dist / name).write_bytes(b'x')
        patcher = mock.patch.object(spa, 'DIST', self.dist)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_manifest_carries_the_site_name(self):
        from apps.core.siteinfo.services import get_site_info
        r = Client().get('/manifest.webmanifest')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/manifest+json')
        self.assertEqual(r['Cache-Control'], 'no-cache')
        data = r.json()
        self.assertEqual(data['name'], get_site_info().site_name)
        self.assertEqual(data['short_name'], data['name'])
        self.assertEqual(data['start_url'], '/')

    def test_worker_and_icons_revalidate_hashed_files_cache(self):
        c = Client()   # signed out: the browser fetches these without a session
        for path in ('ngsw-worker.js', 'ngsw.json', 'icons/icon-192.png'):
            r = c.get('/' + path)
            self.assertEqual(r.status_code, 200, path)
            self.assertEqual(r['Cache-Control'], 'no-cache', path)
        for path in ('main-OMHYWGQK.js', 'chunk-BRfHxb-H.js'):
            self.assertIn('immutable', c.get('/' + path)['Cache-Control'], path)

    def test_the_old_worker_is_retired(self):
        """Browsers that installed the app at /app/ update its worker from /app/ngsw-worker.js: the safety worker."""
        (self.dist / 'safety-worker.js').write_bytes(b'// safety')
        c = Client()
        r = c.get('/app/ngsw-worker.js')
        self.assertEqual((r.status_code, b''.join(r.streaming_content)), (200, b'// safety'))
        self.assertEqual(c.get('/app/ngsw.json').status_code, 404)
        self.assertEqual(c.get('/app/main-OMHYWGQK.js')['Location'], '/main-OMHYWGQK.js')


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppUsageApiTests(TestCase):
    """Usage report: Owners / Admins only, limited to the users they manage; the app records the pages it opens."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.properties.core.models import Organization, Property
        from apps.usermanagement.users.models import User, UserPropertyAccess
        org = Organization.objects.create(name='UG Org', slug='ug-org', code='UGORG')
        mine = Property.objects.create(organization=org, code='UG1', name='Mine', resort='UGH1')
        theirs = Property.objects.create(organization=org, code='UG2', name='Theirs', resort='UGH2')
        cls.site = User.objects.create_superuser(email='site@example.com', username='site', password='x')
        cls.admin = User.objects.create_user(email='admin@example.com', username='admin', password='x')
        cls.staff = User.objects.create_user(email='staff@example.com', username='staff', password='x')
        cls.outside = User.objects.create_user(email='outside@example.com', username='outside', password='x')
        cls.admin.groups.add(Group.objects.get_or_create(name='Admin')[0])
        cls.staff.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        cls.outside.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        for u, p in ((cls.admin, mine), (cls.staff, mine), (cls.outside, theirs)):
            UserPropertyAccess.objects.create(user=u, property=p)

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def test_access_and_scope(self):
        self.assertEqual(self.login(self.staff).get('/api/app/usage/').status_code, 403)
        self.assertFalse(self.login(self.staff).get('/api/app/bootstrap/').json()['can']['view_usage'])
        c = self.login(self.admin)
        self.assertTrue(c.get('/api/app/bootstrap/').json()['can']['view_usage'])
        d = c.get('/api/app/usage/').json()
        self.assertEqual(sorted(p['email'] for p in d['people']), ['admin@example.com', 'staff@example.com'])
        self.assertEqual(c.get(f'/api/app/usage/?user={self.outside.pk}').status_code, 403)
        site = self.login(self.site).get('/api/app/usage/?days=7').json()
        self.assertEqual(len(site['people']), 4)
        self.assertEqual(len(site['series']), 7)

    def test_app_page_views_and_sign_ins(self):
        from apps.usage.models import PageView, SignIn
        c = self.login(self.staff)
        self.assertEqual(c.post('/api/app/usage/view/', {'path': '/reports/groups/x?tab=1'}, content_type='application/json').status_code, 204)
        pv = PageView.objects.get(user=self.staff)
        self.assertEqual((pv.path, pv.view_name), ('/reports/groups/x', 'app:reports'))
        Client().post('/api/app/auth/login/', {'username': 'staff', 'password': 'wrong'}, content_type='application/json')
        self.assertTrue(SignIn.objects.filter(user=self.staff, success=False).exists())
        d = self.login(self.admin).get(f'/api/app/usage/?user={self.staff.pk}').json()
        self.assertEqual(d['totals']['views'], 1)
        self.assertEqual(d['areas'][0]['area'], 'Reports')
        self.assertEqual(d['totals']['failed'], 1)


@override_settings(ALLOWED_HOSTS=['testserver'])
class AppReportAdminApiTests(TestCase):
    """Reports & groups and Subscriptions: site owner only; organization subscriptions reach every property, new
    ones too, except properties left out; ending one removes it from all."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.properties.core.models import Organization, Property
        from apps.usermanagement.users.models import User
        cls.org = Organization.objects.create(name='RA Org', slug='ra-org', code='RAORG')
        cls.p1 = Property.objects.create(organization=cls.org, code='RA1', name='Alpha', resort='RAA1')
        cls.p2 = Property.objects.create(organization=cls.org, code='RA2', name='Beta', resort='RAB2')
        cls.site = User.objects.create_superuser(email='site@example.com', username='site', password='x')
        cls.admin = User.objects.create_user(email='admin@example.com', username='admin', password='x')
        cls.admin.groups.add(Group.objects.get_or_create(name='Admin')[0])

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c

    def test_site_owner_only(self):
        c = self.login(self.admin)
        for url in ('/api/app/report-admin/', '/api/app/subscriptions/'):
            self.assertEqual(c.get(url).status_code, 403)
        self.assertEqual(c.post('/api/app/report-admin/groups/', {'name': 'X'}, content_type='application/json').status_code, 403)

    def test_catalog_crud(self):
        from apps.powerbi.embedded.models import PowerBIReport
        c = self.login(self.site)
        g = c.post('/api/app/report-admin/groups/', {'name': 'Topline', 'color': 'sky', 'icon': '', 'sort_order': 1, 'is_active': True},
                   content_type='application/json').json()['id']
        draft = c.post('/api/app/report-admin/reports/', {'report_group': g, 'name': 'Draft', 'is_active': True}, content_type='application/json')
        self.assertEqual(draft.status_code, 200, draft.content)               # Power BI ids may come later
        self.assertEqual(PowerBIReport.objects.get(slug='draft').embed_url, '')
        r = c.post('/api/app/report-admin/reports/', {'report_group': g, 'name': 'Daily pickup', 'powerbi_report_id': 'rid',
                   'workspace_id': 'wid', 'allowed_roles': 'Admin', 'sort_order': 1, 'is_active': True}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        rep = PowerBIReport.objects.get(slug='daily-pickup')
        self.assertEqual(rep.embed_url, 'https://app.powerbi.com/reportEmbed?reportId=rid&groupId=wid')
        data = c.get('/api/app/report-admin/').json()
        self.assertEqual(sorted(x['name'] for x in data['groups'][0]['reports']), ['Daily pickup', 'Draft'])
        self.assertEqual(data['groups'][0]['icon'], 'fa-folder')
        self.assertEqual(c.delete(f'/api/app/report-admin/groups/{g}/').status_code, 200)
        self.assertFalse(PowerBIReport.objects.exists())

    def test_organization_subscription_and_left_out(self):
        from apps.powerbi.embedded.models import PropertyReportGroupSubscription as Sub, ReportGroup
        from apps.properties.core.models import Property
        g = ReportGroup.objects.create(name='Demand', slug='demand')
        c = self.login(self.site)
        c.post('/api/app/subscriptions/property/', {'property': self.p2.pk, 'group': g.pk, 'on': False}, content_type='application/json')
        r = c.post('/api/app/subscriptions/organization/', {'organization': self.org.pk, 'group': g.pk, 'on': True},
                   content_type='application/json').json()
        self.assertEqual((r['added'], r['left_out']), (1, 1))                      # Alpha added, Beta stays left out
        self.assertTrue(Sub.objects.get(property=self.p1, report_group=g).is_active)
        self.assertFalse(Sub.objects.get(property=self.p2, report_group=g).is_active)
        p3 = Property.objects.create(organization=self.org, code='RA3', name='Gamma', resort='RAC3')
        self.assertTrue(Sub.objects.get(property=p3, report_group=g).is_active)      # new property: subscribed at once
        d = c.get(f'/api/app/subscriptions/?organization={self.org.pk}').json()
        rows = {p['name']: p for p in d['properties']}
        self.assertEqual(rows['Beta']['left_out'], [g.pk])
        self.assertTrue(d['groups'][0]['org_on'])
        self.assertEqual(d['groups'][0]['org_count'], 2)
        r = c.post('/api/app/subscriptions/organization/', {'organization': self.org.pk, 'group': g.pk, 'on': False},
                   content_type='application/json').json()
        self.assertEqual(r['removed'], 2)
        self.assertFalse(Sub.objects.filter(report_group=g, is_active=True).exists())

    def test_seed_report_catalog(self):
        from io import StringIO
        from django.core.management import call_command
        from apps.powerbi.embedded.data.report_catalog import GROUPS
        from apps.powerbi.embedded.models import PowerBIReport, ReportGroup
        call_command('seed_report_catalog', stdout=StringIO())                 # dry run writes nothing
        self.assertFalse(ReportGroup.objects.exists())
        call_command('seed_report_catalog', '--commit', stdout=StringIO())
        self.assertEqual(ReportGroup.objects.count(), len(GROUPS))
        self.assertEqual(PowerBIReport.objects.count(), sum(len(g['reports']) for g in GROUPS))
        r = PowerBIReport.objects.get(slug='booking-pickup')
        PowerBIReport.objects.filter(pk=r.pk).update(powerbi_report_id='rid', workspace_id='wid', embed_url='https://x', description='old')
        out = StringIO()
        call_command('seed_report_catalog', '--commit', stdout=out)
        r.refresh_from_db()
        self.assertEqual((r.powerbi_report_id, r.workspace_id, r.embed_url), ('rid', 'wid', 'https://x'))   # ids kept
        self.assertNotEqual(r.description, 'old')                                                            # text refreshed
        self.assertIn('reports 0 new, 1 updated', out.getvalue())
        from apps.powerbi.embedded.models import PropertyReportGroupSubscription
        PropertyReportGroupSubscription.objects.bulk_create([PropertyReportGroupSubscription(property=self.p1, report_group=g)
                                                             for g in ReportGroup.objects.all()])
        page = self.login(self.site).get('/api/app/reports/').json()
        self.assertEqual([b['slug'] for b in page['ribbon']], ['strategy-activities'])      # a ribbon button, not a card
        self.assertNotIn('strategy-activities', [g['slug'] for g in page['groups']])
        self.assertEqual(len(page['groups']), len(GROUPS) - 1)
        PropertyReportGroupSubscription.objects.filter(report_group__slug='strategy-activities').delete()
        page = self.login(self.site).get('/api/app/reports/').json()
        self.assertEqual([b['slug'] for b in page['ribbon']], ['strategy-activities'])      # no subscription needed
        embed = self.login(self.site).get('/api/app/reports/reports/cutoff-watch/embed/')
        self.assertIn(embed.status_code, (200, 404))

    def test_property_all_default_none(self):
        from apps.powerbi.embedded.models import OrganizationReportGroupSubscription, PropertyReportGroupSubscription as Sub, ReportGroup
        g1 = ReportGroup.objects.create(name='One', slug='one')
        g2 = ReportGroup.objects.create(name='Two', slug='two')
        OrganizationReportGroupSubscription.objects.create(organization=self.org, report_group=g1)
        Sub.objects.create(property=self.p1, report_group=g1, is_active=False)          # left out
        c = self.login(self.site)
        post = lambda mode: c.post('/api/app/subscriptions/property-all/', {'property': self.p1.pk, 'mode': mode}, content_type='application/json')
        self.assertEqual(post('all').json()['on'], 2)
        self.assertEqual(set(Sub.objects.filter(property=self.p1, is_active=True).values_list('report_group__slug', flat=True)), {'one', 'two'})
        self.assertEqual(post('default').json()['on'], 1)                                # the organization's: One only
        self.assertEqual(list(Sub.objects.filter(property=self.p1, is_active=True).values_list('report_group__slug', flat=True)), ['one'])
        post('none')
        self.assertFalse(Sub.objects.filter(property=self.p1, is_active=True).exists())
        self.assertEqual(post('bogus').status_code, 400)
        self.assertEqual(self.login(self.admin).post('/api/app/subscriptions/property-all/', {'property': self.p1.pk, 'mode': 'all'},
                                                     content_type='application/json').status_code, 403)


@override_settings(ALLOWED_HOSTS=['testserver'], SITE_URL='https://portal.test',
                   EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class AppFinanceApiTests(TestCase):
    """Finance is the site owner's; Billing shows customers' Owners / Admins their own contracts and invoices."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.powerbi.embedded.models import PowerBIReport, ReportGroup
        from apps.properties.core.models import Organization, Property
        from apps.usermanagement.users.models import User, UserOrganizationAccess, UserPropertyAccess
        cls.site = User.objects.create_superuser(email='site@fin.test', username='finsite', password='x')
        cls.org = Organization.objects.create(name='Api Fin', slug='api-fin', code='APIFIN', contact_email='ap@apifin.test')
        cls.other_org = Organization.objects.create(name='Other Fin', slug='other-fin', code='OTHFIN')
        cls.p1 = Property.objects.create(organization=cls.org, code='AF1', name='Api One', resort='AF1')
        cls.p2 = Property.objects.create(organization=cls.org, code='AF2', name='Api Two', resort='AF2')
        cls.group = ReportGroup.objects.create(name='Revenue', slug='fin-revenue')
        other = ReportGroup.objects.create(name='Other', slug='fin-other')
        cls.report = PowerBIReport.objects.create(report_group=other, name='Single', slug='fin-single', powerbi_report_id='r',
                                                  workspace_id='w', embed_url='https://app.powerbi.com/x')
        cls.owner = User.objects.create_user(email='own@apifin.test', username='apifinowner', password='x')
        cls.owner.groups.add(Group.objects.get_or_create(name='Owner')[0])
        UserOrganizationAccess.objects.create(user=cls.owner, organization=cls.org)
        cls.prop_admin = User.objects.create_user(email='adm@apifin.test', username='apifinadmin', password='x')
        cls.prop_admin.groups.add(Group.objects.get_or_create(name='Admin')[0])
        UserPropertyAccess.objects.create(user=cls.prop_admin, property=cls.p2)
        cls.viewer = User.objects.create_user(email='view@apifin.test', username='apifinviewer', password='x')
        cls.viewer.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        UserOrganizationAccess.objects.create(user=cls.viewer, organization=cls.org)

    def client_for(self, user):
        c = Client()
        c.force_login(user)
        return c

    def test_only_the_site_owner_manages_finance(self):
        for user in (self.owner, self.viewer):
            c = self.client_for(user)
            for url in ('/api/app/finance/overview/', '/api/app/finance/plans/', '/api/app/finance/contracts/',
                        '/api/app/finance/invoices/', '/api/app/finance/settings/'):
                self.assertEqual(c.get(url).status_code, 403, url)
            self.assertEqual(c.post('/api/app/finance/run/', {}, content_type='application/json').status_code, 403)
        self.assertEqual(Client().get('/api/app/finance/overview/').status_code, 403)
        self.assertEqual(self.client_for(self.viewer).get('/api/app/billing/').status_code, 403)   # viewers: no billing
        boot = self.client_for(self.owner).get('/api/app/bootstrap/').json()['can']
        self.assertTrue(boot['view_billing'])
        self.assertFalse(boot['manage_finance'])
        self.assertTrue(self.client_for(self.site).get('/api/app/bootstrap/').json()['can']['manage_finance'])

    def test_document_logo(self):
        import shutil
        import tempfile
        from decimal import Decimal
        from io import BytesIO
        from django.core import mail
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from PIL import Image
        from apps.finance import pdf, services as S
        from apps.finance.models import BillingSettings, Plan
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        buf = BytesIO()
        Image.new('RGB', (300, 100), (200, 30, 30)).save(buf, 'PNG')
        with override_settings(MEDIA_ROOT=media):
            site = self.client_for(self.site)
            plan = Plan.objects.create(code='LG', name='Logo', price=Decimal('100'))
            con = S.new_contract(self.org, starts_on=S.today())
            S.add_line(con, plan=plan, property=self.p1)
            plain = pdf.contract_pdf(con)                              # the built-in mark
            self.assertEqual(site.get('/api/app/finance/settings/').json()['logo']['source'], 'The built-in mark')
            bad = site.post('/api/app/finance/settings/logo/', {'file': SimpleUploadedFile('x.png', b'not a picture')})
            self.assertEqual(bad.status_code, 400)
            self.assertEqual(site.post('/api/app/finance/settings/logo/', {'file': SimpleUploadedFile('x.svg', b'<svg/>')}).status_code, 400)
            self.assertEqual(self.client_for(self.owner).post('/api/app/finance/settings/logo/',
                             {'file': SimpleUploadedFile('l.png', buf.getvalue())}).status_code, 403)
            r = site.post('/api/app/finance/settings/logo/', {'file': SimpleUploadedFile('l.png', buf.getvalue())})
            self.assertEqual((r.status_code, r.json()['logo']['own']), (200, True))
            self.assertTrue(BillingSettings.get().logo.name.startswith('finance/document-logo'))
            # every document draws it: the contract PDF changes, other PDFs still render
            self.assertNotEqual(pdf.contract_pdf(con), plain)
            inv = S.create_invoice(self.org, lines=[S.Draft('Manual', Decimal('10'))])
            self.assertTrue(pdf.invoice_pdf(inv).startswith(b'%PDF'))
            with self.captureOnCommitCallbacks(execute=True):
                S.send_for_signature(con)
            page = self.client.get(f'/billing/contract/{con.public_token}/')
            self.assertContains(page, 'class="doc-logo" src="/media/finance/document-logo')
            self.assertTrue(any('/media/finance/document-logo' in alt[0] for m in mail.outbox for alt in m.alternatives))
            r = site.delete('/api/app/finance/settings/logo/')
            self.assertEqual(r.json()['logo']['own'], False)
            self.assertFalse(BillingSettings.get().logo)

    def test_draft_pdf_previews_for_the_site_team(self):
        from decimal import Decimal
        from apps.finance import services as S
        from apps.finance.models import Plan
        plan = Plan.objects.create(code='PRV', name='Preview', price=Decimal('100'))
        con = S.new_contract(self.org, starts_on=S.today())
        S.add_line(con, plan=plan, property=self.p1)
        inv = S.create_invoice(self.org)
        site = self.client_for(self.site)
        d = site.get(f'/api/app/finance/contracts/{con.pk}/').json()
        self.assertEqual(d['pdf_url'], f'/api/app/finance/contracts/{con.pk}/pdf/')
        r = site.get(d['pdf_url'])
        self.assertEqual((r.status_code, r['Content-Type']), (200, 'application/pdf'))
        self.assertTrue(r.content.startswith(b'%PDF'))
        self.assertEqual(self.client.get(f'/billing/contract/{con.public_token}/pdf/').status_code, 404)  # the customer link waits for sending
        self.assertEqual(site.get(f'/api/app/finance/invoices/{inv.pk}/pdf/').status_code, 200)
        for user in (self.owner, self.prop_admin, self.viewer):
            self.assertEqual(self.client_for(user).get(f'/api/app/finance/contracts/{con.pk}/pdf/').status_code, 403)

    def test_statements_exports_and_one_currency(self):
        from decimal import Decimal
        from apps.finance import services as S
        from apps.finance.models import BillingSettings, Plan
        from apps.planning.exchange.models import Currency, Rate, RateTable
        plan = Plan.objects.create(code='STD', name='Standard', price=Decimal('1000'), currency='AED')
        con = S.new_contract(self.org, starts_on=S.today(), invoice_per_property=True, currency='AED')
        S.add_line(con, plan=plan, property=self.p1)
        S.add_line(con, plan=plan, property=self.p2)
        S.sign_contract(con, name='Jane')
        owner, admin = self.client_for(self.owner), self.client_for(self.prop_admin)
        self.assertEqual(owner.get('/api/app/billing/').json()['organizations'], [{'id': self.org.pk, 'name': 'Api Fin'}])
        r = owner.get('/api/app/billing/statement/')
        self.assertEqual((r.status_code, r['Content-Type']), (200, 'application/pdf'))
        self.assertTrue(r.content.startswith(b'%PDF'))
        self.assertEqual(admin.get(f'/api/app/billing/statement/?organization={self.org.pk}').status_code, 200)   # p2's invoice
        self.assertEqual(admin.get(f'/api/app/billing/statement/?organization={self.other_org.pk}').status_code, 403)
        self.assertEqual(self.client_for(self.viewer).get('/api/app/billing/statement/').status_code, 403)
        for url in (f'/api/app/finance/statement/{self.org.pk}/', '/api/app/finance/export/'):
            self.assertEqual(owner.get(url).status_code, 403, url)
        site = self.client_for(self.site)
        r = site.get(f'/api/app/finance/statement/{self.org.pk}/?view=1')
        self.assertEqual((r.status_code, r['Content-Disposition'].split(';')[0]), (200, 'inline'))
        r = site.get(f'/api/app/finance/export/?organization={self.org.pk}')
        self.assertEqual(r.status_code, 200)
        self.assertIn('finance_APIFIN_', r['Content-Disposition'])
        # overview in one currency: a constant AED -> USD table
        usd, aed = Currency.objects.get_or_create(code='USD', defaults={'name': 'US dollar'})[0],             Currency.objects.get_or_create(code='AED', defaults={'name': 'UAE dirham'})[0]
        table = RateTable.objects.create(organization=self.org, name='Constant USD', target=usd, kind='constant', as_of=S.today())
        Rate.objects.create(table=table, source=aed, year=0, month=0, rate=Decimal('0.25'))
        self.assertIsNone(site.get('/api/app/finance/overview/').json()['converted'])
        settings_choices = site.get('/api/app/finance/settings/').json()['choices']['report_rate_table']
        self.assertEqual([c['value'] for c in settings_choices], [table.pk])
        r = site.post('/api/app/finance/settings/', {'report_rate_table': table.pk}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(BillingSettings.get().report_rate_table, table)
        ov = site.get('/api/app/finance/overview/').json()
        self.assertEqual((ov['converted']['currency'], ov['converted']['mrr'], ov['converted']['missing']), ('USD', '500.00', []))
        self.assertEqual(ov['mrr'], {'AED': '2000.00'})

    def test_full_flow(self):
        c = self.client_for(self.site)
        j = lambda url, body: c.post(url, body, content_type='application/json')   # noqa: E731
        self.assertEqual(j('/api/app/finance/settings/', {'company_name': 'Zyenos', 'tax_rate': '5', 'iban': 'AE07'}).status_code, 200)
        r = j('/api/app/finance/plans/', {'code': 'pro', 'name': 'Pro', 'billing_months': 3, 'price': '3000',
                                          'currency': 'AED', 'setup_fee': '1000', 'integration_fee': '0', 'trial_days': 0,
                                          'min_term_months': 12, 'is_active': True, 'groups': [self.group.pk],
                                          'reports': [self.report.pk]})
        self.assertEqual(r.status_code, 200, r.content)
        plan = r.json()['id']
        plans = c.get('/api/app/finance/plans/').json()['plans']
        self.assertEqual((plans[0]['code'], plans[0]['monthly'], len(plans[0]['items'])), ('PRO', '3000.00', 2))   # prices are a month
        r = j('/api/app/finance/fees/', {'code': 'invfee', 'name': 'Invoicing fee', 'kind': 'invoicing', 'billing': 'recurring',
                                         'amount': '10', 'currency': 'AED', 'taxable': True, 'per_property': True, 'is_active': True})
        fee = r.json()['id']
        cid = j('/api/app/finance/contracts/', {'organization': self.org.pk}).json()['id']
        base = f'/api/app/finance/contracts/{cid}/'
        self.assertEqual(j(base + 'action/', {'action': 'send'}).status_code, 400)   # no subscription yet
        r = j(base + 'lines/', {'plan': plan, 'all_properties': True})
        self.assertEqual(r.json()['message'], '2 subscriptions added.')
        self.assertEqual(j(base + 'charges/', {'fee': fee, 'each_property': True}).json()['message'], '2 fees saved.')
        detail = c.get(base).json()
        self.assertEqual(len(detail['lines']), 2)
        self.assertEqual(detail['preview']['net'], '18060.00')   # a quarter: (2 x 3000 + 2 x 10) x 3 months
        self.assertEqual(j(base + 'action/', {'action': 'send'}).status_code, 200)
        r = j(base + 'action/', {'action': 'sign', 'name': 'Jane Signer', 'title': 'GM'})
        self.assertEqual(r.status_code, 200, r.content)
        detail = c.get(base).json()
        self.assertEqual(detail['status'], 'active')
        self.assertEqual(sorted(i['kind'] for i in detail['invoices']), ['one_time', 'subscription'])
        self.assertTrue(j(base, {'currency': 'USD', 'billing_email': 'new@apifin.test'}).status_code == 200)
        self.assertEqual(c.get(base).json()['values']['currency'], 'AED')   # signed terms stay
        sub = next(i for i in detail['invoices'] if i['kind'] == 'subscription')
        self.assertEqual(sub['total'], '18963.00')
        inv = f'/api/app/finance/invoices/{sub["id"]}/'
        self.assertEqual(j(inv + 'lines/', {'description': 'x', 'quantity': 1, 'unit_price': 1}).status_code, 400)  # issued
        r = j(inv + 'payments/', {'amount': '18963', 'method': 'bank', 'reference': 'TT-1'})
        self.assertEqual(r.json()['message'], 'Paid in full.')
        self.assertEqual(j(inv + 'credit/', {'amount': '100', 'reason': 'Goodwill'}).status_code, 200)
        self.assertEqual(c.get(inv).json()['credit_notes'][0]['number'][:3], 'CN-')
        # manual invoice: draft lines, issue
        mid = j('/api/app/finance/invoices/', {'organization': self.org.pk, 'property': self.p2.pk}).json()['id']
        mbase = f'/api/app/finance/invoices/{mid}/'
        j(mbase + 'lines/', {'description': 'Custom report', 'quantity': 2, 'unit_price': '500', 'tax_rate': '5', 'discount_pct': '10'})
        self.assertEqual(c.get(mbase).json()['total'], '945.00')
        self.assertEqual(j(mbase + 'action/', {'action': 'issue'}).status_code, 200)
        listed = c.get('/api/app/finance/invoices/', {'status': 'open'}).json()['invoices']
        self.assertIn(mid, [i['id'] for i in listed])
        ov = c.get('/api/app/finance/overview/').json()
        self.assertEqual(ov['mrr']['AED'], '6020.00')   # 2 x 3000 + 2 x 10 a month
        self.assertTrue(j('/api/app/finance/run/', {'dry_run': True}).json()['dry_run'])
        # customers
        own = self.client_for(self.owner).get('/api/app/billing/').json()
        self.assertEqual(len(own['contracts']), 1)
        self.assertEqual(len(own['invoices']), 3)
        self.assertTrue(own['invoices'][0]['public_url'].startswith('https://portal.test/billing/invoice/'))
        adm = self.client_for(self.prop_admin).get('/api/app/billing/').json()
        self.assertEqual(adm['contracts'], [])                                  # holds a property, not the organization
        self.assertEqual([i['property'] for i in adm['invoices']], ['Api Two'])  # only that property's invoice
        self.assertEqual(c.delete(f'/api/app/finance/plans/{plan}/').status_code, 400)   # in use


@override_settings(ALLOWED_HOSTS=['testserver'])
class ReportIdsImportTests(TestCase):
    """Power BI ids from Excel (report-admin/ids/): site owner only, matched on slug, empty cells keep, ids already
    stored kept unless overwrite, all or nothing."""
    G1, G2, G3 = ('11111111-1111-1111-1111-111111111111', '22222222-2222-2222-2222-222222222222',
                  '33333333-3333-3333-3333-333333333333')

    @classmethod
    def setUpTestData(cls):
        from apps.powerbi.embedded.models import PowerBIReport, ReportGroup
        from apps.usermanagement.users.models import User
        cls.site = User.objects.create_superuser(email='idsite@example.com', username='idsite', password='x')
        cls.other = User.objects.create_user(email='idother@example.com', username='idother', password='x')
        g = ReportGroup.objects.create(name='Revenue', slug='revenue')
        cls.empty = PowerBIReport.objects.create(report_group=g, name='Daily', slug='daily', powerbi_report_id='',
                                                 workspace_id='', embed_url='')
        cls.done = PowerBIReport.objects.create(report_group=g, name='Pickup', slug='pickup', powerbi_report_id=cls.G1,
                                                workspace_id=cls.G2, dataset_id=cls.G3,
                                                embed_url=f'https://app.powerbi.com/reportEmbed?reportId={cls.G1}&groupId={cls.G2}')

    def client_for(self, user):
        c = Client()
        c.force_login(user)
        return c

    def sheet(self, rows, name='ids.xlsx'):
        """A filled sheet: the downloaded workbook with `rows` ({slug: {header: value}}) written in."""
        import io
        from django.core.files.uploadedfile import SimpleUploadedFile
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(self.client_for(self.site).get('/api/app/report-admin/ids/workbook/').content))
        ws = wb['Reports']
        head = [c.value for c in ws[1]]
        for r in range(2, ws.max_row + 1):
            values = rows.get(ws.cell(r, head.index('Slug') + 1).value, {})
            for header, v in values.items():
                ws.cell(r, head.index(header) + 1, v)
        for slug, values in rows.items():   # rows for slugs not in the catalog
            if slug not in {self.empty.slug, self.done.slug}:
                ws.append([values.get(h) if h != 'Slug' else slug for h in head])
        out = io.BytesIO()
        wb.save(out)
        return SimpleUploadedFile(name, out.getvalue())

    def post(self, file, action='check', **extra):
        return self.client_for(self.site).post('/api/app/report-admin/ids/', {'file': file, 'action': action, **extra})

    def test_site_owner_only(self):
        c = self.client_for(self.other)
        self.assertEqual(c.get('/api/app/report-admin/ids/workbook/').status_code, 403)
        self.assertEqual(c.post('/api/app/report-admin/ids/', {'action': 'check'}).status_code, 403)

    def test_workbook_lists_every_report_by_slug(self):
        import io
        from openpyxl import load_workbook
        r = self.client_for(self.site).get('/api/app/report-admin/ids/workbook/')
        self.assertEqual(r.status_code, 200)
        ws = load_workbook(io.BytesIO(r.content))['Reports']
        rows = {row[2]: row for row in ws.iter_rows(min_row=2, values_only=True)}
        self.assertEqual(set(rows), {'daily', 'pickup'})
        self.assertEqual(rows['pickup'][3:7], (self.G1, self.G2, self.G3, None))   # the standard embed URL is left out
        self.assertEqual(rows['daily'][7], 'To connect')

    def test_check_then_load(self):
        new_r, new_w = 'AAAAAAAA-0000-0000-0000-000000000001', '{bbbbbbbb-0000-0000-0000-000000000002}'
        rows = {'daily': {'Report id': new_r, 'Workspace id': new_w},
                'pickup': {'Report id': 'cccccccc-0000-0000-0000-000000000003'}}   # differs from the stored one
        r = self.post(self.sheet(rows))
        self.assertEqual(r.status_code, 200, r.content)
        rep = r.json()['report']
        self.assertEqual((rep['updated'], len(rep['kept']), rep['saved']), (1, 1, False))
        self.assertIn('no dataset id', ' '.join(rep['warnings']))
        self.empty.refresh_from_db()
        self.assertEqual(self.empty.powerbi_report_id, '')            # check saves nothing
        rep = self.post(self.sheet(rows), 'load').json()['report']
        self.assertTrue(rep['saved'])
        self.empty.refresh_from_db()
        self.done.refresh_from_db()
        self.assertEqual(self.empty.powerbi_report_id, new_r.lower())
        self.assertEqual(self.empty.workspace_id, 'bbbbbbbb-0000-0000-0000-000000000002')
        self.assertEqual(self.empty.embed_url, f'https://app.powerbi.com/reportEmbed?reportId={new_r.lower()}&groupId=bbbbbbbb-0000-0000-0000-000000000002')
        self.assertEqual(self.empty.updated_by, self.site)
        self.assertEqual(self.done.powerbi_report_id, self.G1)        # kept without overwrite
        # overwrite replaces it, and the standard embed URL follows; empty cells (dataset) keep
        rep = self.post(self.sheet(rows), 'load', overwrite='on').json()['report']
        self.done.refresh_from_db()
        self.assertEqual(self.done.powerbi_report_id, 'cccccccc-0000-0000-0000-000000000003')
        self.assertIn('reportId=cccccccc-0000-0000-0000-000000000003', self.done.embed_url)
        self.assertEqual(self.done.dataset_id, self.G3)

    def test_errors_save_nothing(self):
        rows = {'daily': {'Report id': self.G1},                         # no workspace id
                'pickup': {'Dataset id': 'not-a-guid'},
                'nope': {'Report id': self.G1, 'Workspace id': self.G2}}
        r = self.post(self.sheet(rows), 'load')
        self.assertEqual(r.status_code, 400)
        errors = ' | '.join(r.json()['report']['errors'])
        self.assertIn('(daily): the workspace id is missing', errors)
        self.assertIn('(pickup): the dataset id "not-a-guid" is not a GUID', errors)
        self.assertIn('(nope): no report with this slug', errors)
        self.empty.refresh_from_db()
        self.assertEqual(self.empty.powerbi_report_id, '')

    def test_csv_and_bad_files(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        csv = f'Slug,Report id,Workspace id,Dataset id\ndaily,{self.G1},{self.G2},{self.G3}\n'.encode()
        rep = self.post(SimpleUploadedFile('ids.csv', csv), 'load').json()['report']
        self.assertEqual(rep['updated'], 1)
        self.assertIn(self.G1, ' '.join(rep['warnings']))               # the same report id on daily and pickup
        r = self.post(SimpleUploadedFile('ids.csv', b'Name,Report id\nx,y\n'))
        self.assertIn('No "Slug" column', r.json()['failure'])
        self.assertEqual(self.post(SimpleUploadedFile('ids.txt', b'x')).status_code, 400)
