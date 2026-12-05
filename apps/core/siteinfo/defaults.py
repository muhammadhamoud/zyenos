"""
What the site shows when the Site information record is missing or a field is left empty.

Name, subtitle, company and logo come from settings (APP_NAME, APP_SLOGAN, APP_COMPANY, APP_LOGO), so a fresh
install looks as before. The texts may use the placeholders {company}, {site_name} and {year}.
"""

from django.conf import settings


def site_name() -> str:
    return getattr(settings, 'APP_NAME', '') or 'Zyenos'


def slogan() -> str:
    return getattr(settings, 'APP_SLOGAN', '')


def company_name(name: str | None = None) -> str:
    return getattr(settings, 'APP_COMPANY', '') or name or site_name()


def logo_static() -> str:
    """A static file path, or '' for the built-in mark (templates/partials/logo_mark.html)."""
    return getattr(settings, 'APP_LOGO_STATIC', '')


TEXTS = {
    'login_headline': 'Revenue clarity for every property.',
    'login_intro': 'Actuals, budget and forecast side by side, updated daily.',
    'sign_in_title': 'Sign in',
    'sign_in_text': 'Use your assigned credentials to access dashboards, analytics, and reports.',
    'security_notice': ('Passwords and security codes are personal: keep them confidential and never share them '
                        'with anyone.'),
    'legal_notice': (
        'The system you are accessing holds information and data that are confidential to {company} '
        'and its affiliates, and may be accessed only by employees and personnel {company} has '
        'authorised. This information and data may not be used, copied, distributed or disclosed except as '
        '{company} expressly allows. They must be protected in line with {company} policies and any agreement that '
        'sets out your obligations for confidential information. Failing to meet these obligations may lead to the '
        'loss of your access, the end of your relationship with {company}, and legal action.'),
    'monitoring_notice': (
        'To the extent permitted by applicable law, all activity on the system, and all information accessed, '
        'processed, stored, received or sent through it, may be examined, recorded, copied, used and disclosed to '
        'third parties. By signing in, you acknowledge that you and your activity on the system may be monitored at '
        'any time, in line with applicable law and {company} policies.'),
    'copyright_text': 'All rights reserved.',
}

# The built-in Terms of Use and Privacy Policy pages (/legal/terms/, /legal/privacy/) when no text or link is set in
# Django admin. Plain text: a line starting with "## " is a heading, a blank line starts a new paragraph.
# Have them reviewed before relying on them.
TEXTS['terms_text'] = '''These terms apply to everyone who uses {site_name}, the business intelligence portal of {company}. By signing in you accept them.

## Who may use it
{site_name} is for employees and authorised personnel of {company} and its affiliates. Your account is personal: use it only for your work, and only for the properties and information you have been given access to.

## Your account
Keep your password and any security codes confidential and do not share them with anyone. Tell your administrator at once if you think someone else knows your password or has used your account. You are responsible for what is done with your account.

## Information in the portal
The figures, reports, budgets, forecasts and mappings in {site_name} are confidential to {company}. Use them only for {company} business. Do not copy, download, forward or disclose them except as your role and {company} policies allow.

## Acceptable use
Do not try to reach information or functions you have not been given, to get around security controls, to disrupt the service, or to load anything harmful into it. Files you upload must be ones you are entitled to share for this purpose.

## Monitoring
Activity on {site_name} may be recorded and reviewed, as described in the Privacy Policy and the notices on the sign-in page.

## Availability and accuracy
{site_name} relies on data from property management and other systems. {company} works to keep it accurate and available, but figures can be delayed, revised or incomplete: check them before acting on them.

## Changes and ending access
{company} may change these terms, the portal and your access at any time. Access ends when your role no longer needs it or when these terms are not followed.

## Questions
Contact your {site_name} administrator.'''

TEXTS['privacy_text'] = '''This notice explains what {company} records about you when you use {site_name}, and why.

## What we record
- Your account: name, e-mail address, username, job title, role, the organizations, clusters and properties you can access, and your preferences (time zone, language, theme, notification choices).
- Sign-in and security: sign-in attempts, password resets and security events, with the time and IP address.
- Use of the portal: report views (with IP address and browser), file uploads and downloads, background jobs you start, and changes you make to budgets, forecasts, mappings and settings.
- Messages: notifications and announcements sent to you, and whether you have read them.

## Why
To give you access to the right properties and information, keep the portal secure, investigate problems and misuse, meet audit and legal obligations, and improve the service.

## Who sees it
Administrators of {company} who manage users and security, and service providers that host or support the portal for {company}, under confidentiality obligations. It is not sold or used for advertising.

## Business data
Hotel and reservation data shown in the portal comes from the property management systems of {company} properties and is handled under the data protection policies of {company}.

## How long
Account details are kept while you have an account and for a reasonable period afterwards. Security and audit records are kept as long as needed for security, audit and legal purposes.

## Cookies
{site_name} uses only the cookies it needs to work: your sign-in session (it ends after 8 hours or when you close the browser) and protection against forged requests. Your theme choice is kept in your browser.

## Your choices
You can update your profile and notification preferences in {site_name}. For a copy of your information, a correction or other questions, contact your {site_name} administrator.'''
