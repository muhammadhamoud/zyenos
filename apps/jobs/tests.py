"""Job files (apps/jobs/files.py): deleted when their notification is read, after Open's download, after 24 hours."""

import os
import shutil
import tempfile
import time
from pathlib import Path

from django.core.cache import cache
from django.test import Client, TestCase, override_settings

from apps.jobs import files
from apps.jobs.models import BackgroundJob


class JobFilesTests(TestCase):
    def setUp(self):
        from apps.notifications.inbox.models import Notification
        from apps.usermanagement.users.models import User
        self.media = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        patcher = override_settings(MEDIA_ROOT=self.media)
        patcher.enable()
        self.addCleanup(patcher.disable)
        cache.delete('jobs:files:sweep')
        self.user = User.objects.create_user(email='u@example.com', username='u', password='x')
        self.c = Client()
        self.c.force_login(self.user)
        self.jobs, self.notes = [], []
        for i in range(2):
            job = BackgroundJob.objects.create(kind='mappings_export', title=f'Export {i}', created_by=self.user,
                                               status=BackgroundJob.Status.DONE)
            folder = self.media / 'exports' / 'mappings' / str(job.pk)
            folder.mkdir(parents=True)
            (folder / f'export{i}.xlsx').write_bytes(b'PK-data')
            job.result = {'file': f'exports/mappings/{job.pk}/export{i}.xlsx', 'filename': f'export{i}.xlsx'}
            job.link_url = f'/jobs/{job.pk}/file/'
            job.save()
            self.jobs.append(job)
            self.notes.append(Notification.objects.create(recipient=self.user, title=f'Export {i} finished',
                                                          link_url=job.link_url))

    def folder(self, i):
        return self.media / 'exports' / 'mappings' / str(self.jobs[i].pk)

    def test_link_points_to_its_job(self):
        self.assertEqual(files.job_id_for_link(f'/jobs/{self.jobs[0].pk}/file/'), self.jobs[0].pk)
        self.assertEqual(files.job_id_for_link('/planning/budget/template/jobs/7/file/'), 7)
        self.assertIsNone(files.job_id_for_link('/app/dashboard'))
        self.assertIsNone(files.job_id_for_link(''))

    def test_marking_one_read_deletes_its_file_only(self):
        r = self.c.post(f'/api/app/notifications/{self.notes[0].pk}/read/')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(self.folder(0).exists())
        self.assertTrue(self.folder(1).exists())

    def test_mark_all_read_deletes_every_file(self):
        self.assertEqual(self.c.post('/api/app/notifications/read-all/').status_code, 200)
        self.assertFalse(self.folder(0).exists())
        self.assertFalse(self.folder(1).exists())

    def test_django_mark_read_deletes_too(self):
        self.c.post(f'/notifications/{self.notes[1].pk}/read/')
        self.assertFalse(self.folder(1).exists())

    def test_open_downloads_then_deletes(self):
        r = self.c.get(f'/notifications/{self.notes[0].pk}/open/')
        self.assertRedirects(r, f'/jobs/{self.jobs[0].pk}/file/', fetch_redirect_response=False)
        self.assertTrue(self.folder(0).exists())                 # still there for the download
        r = self.c.get(f'/jobs/{self.jobs[0].pk}/file/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, b'PK-data')
        self.assertIn('export0.xlsx', r['Content-Disposition'])
        self.assertFalse(self.folder(0).exists())                # gone once sent
        self.assertEqual(self.c.get(f'/jobs/{self.jobs[0].pk}/file/').status_code, 302)   # "no longer there"

    def test_download_before_reading_keeps_the_file(self):
        r = self.c.get(f'/jobs/{self.jobs[1].pk}/file/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b''.join(r.streaming_content), b'PK-data')
        r.close()
        self.assertTrue(self.folder(1).exists())

    def test_sweep_removes_files_older_than_a_day(self):
        old = time.time() - (files.KEEP_HOURS + 1) * 3600
        os.utime(self.folder(0), (old, old))
        self.assertEqual(files.sweep(), 1)
        self.assertFalse(self.folder(0).exists())
        self.assertTrue(self.folder(1).exists())
        os.utime(self.folder(1), (old, old))
        self.assertEqual(files.sweep(), 0)                       # throttled: at most every 30 minutes
        self.assertEqual(files.sweep(force=True), 1)
