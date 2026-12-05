"""The built-in Terms of Use and Privacy Policy pages (open to everyone, signed in or not)."""

from django.shortcuts import redirect
from django.views.generic import TemplateView

from apps.core.siteinfo.services import get_site_info

PAGES = {
    'terms': ('Terms of Use', 'terms_url', 'terms_text', 'fa-file-contract'),
    'privacy': ('Privacy Policy', 'privacy_url', 'privacy_text', 'fa-user-shield'),
}


def blocks(text: str) -> list[dict]:
    """Plain text to headings, bullet lists and paragraphs: "## " starts a heading, "- " a bullet, a blank line a
    new paragraph. Escaped by the template, so the text cannot carry HTML."""
    out = []
    for chunk in (text or '').replace('\r\n', '\n').split('\n\n'):
        lines = [line.rstrip() for line in chunk.strip().split('\n') if line.strip()]
        para = []
        for line in lines:
            if line.startswith('## '):
                if para:
                    out.append({'type': 'p', 'lines': para})
                    para = []
                out.append({'type': 'h', 'text': line[3:].strip()})
            elif line.startswith('- '):
                if para:
                    out.append({'type': 'p', 'lines': para})
                    para = []
                if out and out[-1]['type'] == 'ul':
                    out[-1]['items'].append(line[2:].strip())
                else:
                    out.append({'type': 'ul', 'items': [line[2:].strip()]})
            else:
                para.append(line)
        if para:
            out.append({'type': 'p', 'lines': para})
    return out


class LegalPageView(TemplateView):
    template_name = 'siteinfo/legal.html'
    kind = 'terms'

    def get(self, request, *args, **kwargs):
        title, url_field, text_field, icon = PAGES[self.kind]
        site = get_site_info()
        if getattr(site, url_field):            # an own page is set in admin: go there
            return redirect(getattr(site, url_field))
        self.page = {'title': title, 'icon': icon, 'blocks': blocks(getattr(site, text_field)), 'kind': self.kind}
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return {**super().get_context_data(**kwargs), 'page': self.page}
