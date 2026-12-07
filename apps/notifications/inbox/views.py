from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, ListView, UpdateView

from apps.core.common.access import deny_access, user_is_site_owner
from apps.core.common.http import safe_next_url
from apps.core.common.mixins import AuditFormMixin
from apps.core.common.mixins import BreadcrumbMixin
from apps.notifications.inbox.forms import NotificationForm
from apps.notifications.inbox.models import Notification


class NotificationListView(LoginRequiredMixin, BreadcrumbMixin, ListView):
    template_name = 'notifications/inbox_list.html'
    context_object_name = 'notifications'
    paginate_by = 25

    def get_queryset(self):
        from apps.jobs import files
        files.sweep()                  # job files older than 24 hours (at most every 30 minutes)
        queryset = Notification.objects.select_related('recipient').order_by('-created_at')
        if user_is_site_owner(self.request.user):
            return queryset
        return queryset.filter(recipient=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['breadcrumbs'] = [('Dashboard', reverse('analytics:metrics')), ('Notifications', '')]
        context['can_manage'] = user_is_site_owner(self.request.user)
        return context


class NotificationAdminRequiredMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if not user_is_site_owner(request.user):
            return deny_access(request, 'Only the site owner can manage notifications.')
        return super().dispatch(request, *args, **kwargs)


class NotificationCreateView(NotificationAdminRequiredMixin, AuditFormMixin, BreadcrumbMixin, CreateView):
    template_name = 'notifications/form.html'
    form_class = NotificationForm
    success_url = reverse_lazy('notifications:list')
    success_message = 'Notification created successfully.'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['actor'] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = 'Create notification'
        context['breadcrumbs'] = [('Dashboard', reverse('analytics:metrics')), ('Notifications', reverse('notifications:list')), ('Create', '')]
        return context


class NotificationUpdateView(NotificationAdminRequiredMixin, AuditFormMixin, BreadcrumbMixin, UpdateView):
    template_name = 'notifications/form.html'
    form_class = NotificationForm
    queryset = Notification.objects.select_related('recipient')
    success_url = reverse_lazy('notifications:list')
    success_message = 'Notification updated successfully.'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['actor'] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = f'Edit {self.object.title}'
        context['breadcrumbs'] = [('Dashboard', reverse('analytics:metrics')), ('Notifications', reverse('notifications:list')), ('Edit', '')]
        return context


class NotificationMarkReadView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        notification = get_object_or_404(Notification, recipient=request.user, pk=kwargs['pk'])
        if not notification.read_at:
            notification.read_at = timezone.now()
            notification.save(update_fields=['read_at'])
        from apps.jobs import files
        files.discard_for_notifications([notification])
        return redirect(safe_next_url(request, 'notifications:list', use_referer=False))


class NotificationOpenView(LoginRequiredMixin, View):
    """Open a notification from the bell: mark it read and go to its page (or the list when it has none)."""

    def get(self, request, *args, **kwargs):
        from django.utils.http import url_has_allowed_host_and_scheme
        notification = get_object_or_404(Notification, recipient=request.user, pk=kwargs['pk'])
        if not notification.read_at:
            notification.read_at = timezone.now()
            notification.save(update_fields=['read_at'])
        target = notification.link_url
        if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            return redirect(target)
        return redirect('notifications:list')


class NotificationMarkAllReadView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        from apps.jobs import files
        unread = Notification.objects.filter(recipient=request.user, read_at__isnull=True)
        files.discard_for_notifications(unread.exclude(link_url='').only('link_url'))
        unread.update(read_at=timezone.now())
        messages.success(request, 'All notifications marked as read.')
        return redirect(safe_next_url(request, 'notifications:list', use_referer=False))
