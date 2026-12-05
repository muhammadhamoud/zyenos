from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView
from django.db.models import Q
from django.http import  JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.core.common.access import deny_access, can_manage_users, user_is_site_owner
from apps.core.common.http import safe_next_url
from apps.core.common.mixins import AuditFormMixin, BreadcrumbMixin
from apps.usermanagement.users.forms import TailwindAuthenticationForm, UserCreateForm, UserFilterForm, UserUpdateForm
from apps.usermanagement.users.emails import send_welcome_email
from apps.core.common.access import get_user_property_ids
from apps.usermanagement.users.selectors import users_with_access_q, get_manageable_users
from apps.usermanagement.users.services import suggest_username


class AuthLoginView(LoginView):
    template_name = 'registration/login.html'
    authentication_form = TailwindAuthenticationForm
    redirect_authenticated_user = True


class UserAccessRequiredMixin(LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if not can_manage_users(request.user):
            return deny_access(request, 'You do not have permission to manage users.')
        return super().dispatch(request, *args, **kwargs)


class UserListView(UserAccessRequiredMixin, BreadcrumbMixin, ListView):
    template_name = 'users/list.html'
    context_object_name = 'users'
    paginate_by = 25

    def get_queryset(self):
        queryset = get_manageable_users(self.request.user)
        self.filter_form = UserFilterForm(self.request.GET or None, actor=self.request.user)
        if self.filter_form.is_valid():
            q = self.filter_form.cleaned_data.get('q')
            role = self.filter_form.cleaned_data.get('role')
            property_obj = self.filter_form.cleaned_data.get('property')
            status = self.filter_form.cleaned_data.get('status')
            if q:
                queryset = queryset.filter(
                    Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q)
                )
            if role:
                queryset = queryset.filter(groups__name=role)
            if property_obj:
                queryset = queryset.filter(users_with_access_q([property_obj.pk]))
            if status == 'active':
                queryset = queryset.filter(is_active=True)
            elif status == 'inactive':
                queryset = queryset.filter(is_active=False)
        return queryset.distinct().order_by('email')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['filter_form'] = getattr(self, 'filter_form', UserFilterForm(actor=self.request.user))
        context['can_send_welcome'] = user_is_site_owner(self.request.user)
        context['breadcrumbs'] = [('Dashboard', reverse('analytics:metrics')), ('Users', '')]
        return context


class UserDetailView(UserAccessRequiredMixin, BreadcrumbMixin, DetailView):
    template_name = 'users/detail.html'
    context_object_name = 'managed_user'

    def get_queryset(self):
        return get_manageable_users(self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['breadcrumbs'] = [
            ('Dashboard', reverse('analytics:metrics')),
            ('Users', reverse('users:list')),
            (self.object.name_or_email, ''),
        ]
        context['accessible_count'] = len(get_user_property_ids(self.object))
        return context


class UserCreateView(UserAccessRequiredMixin, AuditFormMixin, BreadcrumbMixin, CreateView):
    template_name = 'users/form.html'
    form_class = UserCreateForm
    success_url = reverse_lazy('users:list')
    success_message = 'User created successfully.'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['actor'] = self.request.user
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        if form.cleaned_data.get('send_welcome_email'):
            if send_welcome_email(self.object, self.request, invited_by=self.request.user):
                messages.info(self.request, f'Welcome e-mail sent to {self.object.email}.')
            else:
                messages.warning(self.request, f'The user was created, but the welcome e-mail to {self.object.email} could not be sent.')
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = 'Create user'
        context['breadcrumbs'] = [('Dashboard', reverse('analytics:metrics')), ('Users', reverse('users:list')), ('Create', '')]
        return context


class UserUpdateView(UserAccessRequiredMixin, AuditFormMixin, BreadcrumbMixin, UpdateView):
    template_name = 'users/form.html'
    form_class = UserUpdateForm
    success_message = 'User updated successfully.'

    def get_queryset(self):
        return get_manageable_users(self.request.user)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['actor'] = self.request.user
        return kwargs

    def get_success_url(self):
        return reverse('users:detail', kwargs={'pk': self.object.pk})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = f'Edit {self.object.name_or_email}'
        context['breadcrumbs'] = [
            ('Dashboard', reverse('analytics:metrics')),
            ('Users', reverse('users:list')),
            (self.object.name_or_email, reverse('users:detail', kwargs={'pk': self.object.pk})),
            ('Edit', ''),
        ]
        return context


class UserToggleActiveView(UserAccessRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        user = get_object_or_404(get_manageable_users(request.user), pk=kwargs['pk'])
        user.is_active = not user.is_active
        user.save(update_fields=['is_active'])
        messages.success(request, f'User {"activated" if user.is_active else "deactivated"}.')
        return redirect('users:detail', pk=user.pk)


class UserSendWelcomeView(UserAccessRequiredMixin, View):
    """Site owner: send the welcome e-mail again (sign-in link, username, role, properties and a one-time link
    to choose a password). The user's current password keeps working until they choose a new one."""

    def post(self, request, *args, **kwargs):
        if not user_is_site_owner(request.user):
            return deny_access(request, 'Only the site owner can send the welcome e-mail again.')
        user = get_object_or_404(get_manageable_users(request.user), pk=kwargs['pk'])
        back = safe_next_url(request, 'users:list')
        if not user.is_active:
            messages.warning(request, f'{user.email} is inactive: activate the user first, then send the welcome e-mail.')
        elif send_welcome_email(user, request, invited_by=request.user):
            messages.success(request, f'Welcome e-mail sent again to {user.email}.')
        else:
            messages.error(request, f'The welcome e-mail to {user.email} could not be sent. Check the e-mail settings (EMAIL_* in .env).')
        return redirect(back)


class UsernameSuggestionView(UserAccessRequiredMixin, View):
    """GET ?email=...: a free username derived from the e-mail (used by the create-user form)."""

    def get(self, request, *args, **kwargs):
        return JsonResponse({'username': suggest_username(request.GET.get('email', ''))})
