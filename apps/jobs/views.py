from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import DetailView, ListView

from apps.core.common.access import user_is_site_owner
from apps.core.common.http import safe_next_url

from .models import BackgroundJob
from .runner import mark_stale


def visible_jobs(user):
    """Everyone sees the jobs they started; the site owner sees all."""
    qs = BackgroundJob.objects.select_related('created_by')
    return qs if user_is_site_owner(user) else qs.filter(created_by=user)


class JobListView(LoginRequiredMixin, ListView):
    template_name = 'jobs/job_list.html'
    context_object_name = 'jobs'
    paginate_by = 30

    def get_queryset(self):
        mark_stale()
        return visible_jobs(self.request.user)


class JobDetailView(LoginRequiredMixin, DetailView):
    template_name = 'jobs/job_detail.html'
    context_object_name = 'job'

    def get_queryset(self):
        return visible_jobs(self.request.user)

    def get_template_names(self):
        if self.request.headers.get('HX-Request'):
            return ['jobs/partials/job_card.html']
        return [self.template_name]


class ActiveJobsView(LoginRequiredMixin, View):
    """htmx: the user's running jobs, plus one that finished in the last minute (so whoever watched it sees
    the end). Older results stay in the bell notification and under Jobs, not on the page."""

    RECENT_SECONDS = 60

    def get(self, request):
        from datetime import timedelta
        from django.db.models import Q
        from django.utils import timezone
        kind = request.GET.get('kind', '')
        recent = timezone.now() - timedelta(seconds=self.RECENT_SECONDS)
        qs = BackgroundJob.objects.filter(created_by=request.user).filter(
            Q(status__in=BackgroundJob.ACTIVE) | Q(finished_at__gte=recent))
        if kind:
            qs = qs.filter(kind__in=kind.split(','))
        jobs = list(qs.order_by('-created_at')[:5])
        return render(request, 'jobs/partials/active.html', {
            'jobs': jobs, 'any_active': any(j.is_active for j in jobs), 'kind': kind,
        })


class JobCancelView(LoginRequiredMixin, View):
    def post(self, request, pk):
        job = get_object_or_404(visible_jobs(request.user), pk=pk)
        if job.status == BackgroundJob.Status.QUEUED:
            job.status = BackgroundJob.Status.CANCELLED
            job.message = 'Cancelled before it started.'
            job.save(update_fields=['status', 'message'])
        elif job.status == BackgroundJob.Status.RUNNING:
            BackgroundJob.objects.filter(pk=job.pk).update(cancel_requested=True)
            messages.info(request, 'Stopping after the current property; finished properties are kept.')
        else:
            raise Http404
        if request.POST.get('next'):
            return redirect(safe_next_url(request, 'jobs:list'))
        return redirect('jobs:detail', pk=job.pk)


class JobFeedView(LoginRequiredMixin, View):
    """JSON for the progress cards in the corner of every page (static/js/job_toasts.js): the user's queued and
    running jobs, those that ended in the last RECENT_SECONDS, and any asked for by id."""

    RECENT_SECONDS = 120
    STOPPABLE = {'opera_sync', 'standard_apply', 'forecast_system', 'plan_template', 'mappings_export'}
    RELOAD = {'plan_upload', 'plan_publish', 'mappings_import'}   # the page that started it shows the outcome: reload it

    def get(self, request):
        from datetime import timedelta
        from django.db.models import Q
        from django.http import JsonResponse
        from django.urls import reverse
        from django.utils import timezone
        ids = [int(x) for x in (request.GET.get('ids') or '').split(',') if x.isdigit()][:20]
        recent = timezone.now() - timedelta(seconds=self.RECENT_SECONDS)
        qs = BackgroundJob.objects.filter(created_by=request.user).filter(
            Q(status__in=BackgroundJob.ACTIVE) | Q(finished_at__gte=recent) | Q(pk__in=ids))
        out = []
        for j in qs.order_by('created_at')[:10]:
            download = ''
            if j.kind == 'plan_template' and j.status == BackgroundJob.Status.DONE:
                from apps.planning.budget import template_job
                if template_job.file_path(j):
                    download = j.link_url
            elif j.status == BackgroundJob.Status.DONE and job_file(j):
                download = reverse('jobs:file', args=[j.pk])
            out.append({
                'id': j.pk, 'kind': j.kind, 'title': j.title, 'status': j.status, 'active': j.is_active,
                'done': j.progress_done, 'total': j.progress_total, 'percent': j.percent, 'message': j.message,
                'link': j.link_url or reverse('jobs:detail', args=[j.pk]), 'detail': reverse('jobs:detail', args=[j.pk]),
                'download': download, 'reload': j.kind in self.RELOAD,
                'stoppable': j.is_active and not j.cancel_requested and (j.status == 'queued' or j.kind in self.STOPPABLE),
                'stopping': j.cancel_requested and j.is_active,
                'cancel': reverse('jobs:cancel', args=[j.pk]),
            })
        return JsonResponse({'jobs': out})


def job_file(job):
    """The file a finished job left (result['file'], relative to MEDIA_ROOT), if it is still there."""
    from pathlib import Path
    from django.conf import settings
    rel = (job.result or {}).get('file')
    if not rel or job.status != BackgroundJob.Status.DONE:
        return None
    root = Path(settings.MEDIA_ROOT).resolve()
    path = (root / rel).resolve()
    if root not in path.parents or not path.is_file():
        return None
    return path


class JobFileView(LoginRequiredMixin, View):
    """Download what a job produced (e.g. a mappings export): only for whoever started it."""

    def get(self, request, pk):
        job = get_object_or_404(BackgroundJob, pk=pk, created_by=request.user)
        path = job_file(job)
        if not path:
            messages.error(request, 'That file is no longer there (it is deleted once its notification is read, and after 24 hours at the latest) or not ready yet. Export it again.')
            return redirect('jobs:detail', pk=job.pk)
        from apps.jobs import files
        return files.serve_once(path, (job.result or {}).get('filename') or path.name, job.pk, request.user)
