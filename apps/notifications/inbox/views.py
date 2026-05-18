from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, ListView, UpdateView

from apps.core.common.access import user_is_admin
from apps.core.common.mixins import AuditFormMixin
from apps.core.common.mixins import BreadcrumbMixin
from apps.notifications.inbox.forms import NotificationForm
from apps.notifications.inbox.models import Notification


class NotificationListView(LoginRequiredMixin, BreadcrumbMixin, ListView):
    template_name = 'notifications/inbox_list.html'
    context_object_name = 'notifications'
    paginate_by = 25

    def get_queryset(self):
        queryset = Notification.objects.select_related('recipient').order_by('-created_at')
        if user_is_admin(self.request.user):
            return queryset
        return queryset.filter(recipient=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['breadcrumbs'] = [('Dashboard', reverse('dashboard:home')), ('Notifications', '')]
        context['can_manage'] = user_is_admin(self.request.user)
        return context


class NotificationAdminRequiredMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if not user_is_admin(request.user):
            return HttpResponseForbidden('Only admins can manage notifications.')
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
        context['breadcrumbs'] = [('Dashboard', reverse('dashboard:home')), ('Notifications', reverse('notifications:list')), ('Create', '')]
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
        context['breadcrumbs'] = [('Dashboard', reverse('dashboard:home')), ('Notifications', reverse('notifications:list')), ('Edit', '')]
        return context


class NotificationMarkReadView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        notification = get_object_or_404(Notification, recipient=request.user, pk=kwargs['pk'])
        if not notification.read_at:
            notification.read_at = timezone.now()
            notification.save(update_fields=['read_at'])
        return redirect(request.POST.get('next') or 'notifications:list')


class NotificationMarkAllReadView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        Notification.objects.filter(recipient=request.user, read_at__isnull=True).update(read_at=timezone.now())
        messages.success(request, 'All notifications marked as read.')
        return redirect(request.POST.get('next') or 'notifications:list')
