from django.contrib.auth.views import LogoutView, PasswordResetCompleteView, PasswordResetConfirmView, PasswordResetDoneView, PasswordResetView
from django.urls import path, reverse_lazy

from apps.usermanagement.users.forms import TailwindPasswordResetForm, TailwindSetPasswordForm
from apps.usermanagement.users.views import AuthLoginView


class SitePasswordResetView(PasswordResetView):
    """The reset e-mail carries the site's current name and subtitle (Django admin > Site information)."""

    def form_valid(self, form):
        from apps.core.siteinfo.services import get_site_info
        site = get_site_info()
        self.extra_email_context = {'app_name': site.site_name, 'app_slogan': site.slogan, 'site': site}
        return super().form_valid(form)


urlpatterns = [
    path('login/', AuthLoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(template_name='registration/logged_out.html'), name='logout'),
    path(
        'password-reset/',
        SitePasswordResetView.as_view(
            form_class=TailwindPasswordResetForm,
            template_name='registration/password_reset_form.html',
            email_template_name='registration/password_reset_email.html',
            html_email_template_name='registration/password_reset_email_html.html',
            subject_template_name='registration/password_reset_subject.txt',
            success_url=reverse_lazy('password_reset_done'),
        ),
        name='password_reset',
    ),
    path('password-reset/done/', PasswordResetDoneView.as_view(template_name='registration/password_reset_done.html'), name='password_reset_done'),
    path(
        'reset/<uidb64>/<token>/',
        PasswordResetConfirmView.as_view(
            form_class=TailwindSetPasswordForm,
            template_name='registration/password_reset_confirm.html',
            success_url=reverse_lazy('password_reset_complete'),
        ),
        name='password_reset_confirm',
    ),
    path('reset/complete/', PasswordResetCompleteView.as_view(template_name='registration/password_reset_complete.html'), name='password_reset_complete'),
]
