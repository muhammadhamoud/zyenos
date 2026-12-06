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
        dashboard = [i for s in data['sidebar'] for i in s['items'] if i['label'] == 'Dashboard'][0]
        self.assertEqual(dashboard['route'], '/dashboard')        # ported: an Angular route
        others = [i for s in data['sidebar'] for i in s['items'] if i['label'] != 'Dashboard']
        self.assertTrue(others and all(i['href'] and not i['route'] for i in others))   # not ported: Django pages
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
