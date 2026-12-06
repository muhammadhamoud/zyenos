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
        r = c.get('/app/dashboard')
        self.assertEqual(r.status_code, 302)
        self.assertIn('/accounts/login/?next=/app/dashboard', r['Location'])

    def test_bootstrap(self):
        c = self.client_for(self.owner)
        r = c.get('/api/app/bootstrap/')
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data['user']['email'], 'owner@example.com')
        self.assertTrue(data['user']['is_site_owner'])
        self.assertIn('csrftoken', c.cookies)
        from apps.api.app.navigation import ANGULAR_ROUTES
        items = [i for s in data['sidebar'] for i in s['items']]
        dashboard = [i for i in items if i['label'] == 'Dashboard'][0]
        self.assertEqual(dashboard['route'], '/dashboard')        # ported: an Angular route
        routed = {i['route'] for i in items if i['route']}
        self.assertTrue(routed <= {r for r in ANGULAR_ROUTES.values() if '{' not in r})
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
