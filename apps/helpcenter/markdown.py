"""
A small, safe Markdown renderer for help articles (no extra package on the server).

Everything is HTML-escaped first, so no tag typed in an article reaches the page; then this subset becomes HTML:

    # / ## / ### headings      **bold**  *italic*  `code`      [text](https://… or /path)
    - or * bullet lists        1. numbered lists               > note (blockquote)
    ``` fenced code blocks     --- horizontal rule             ![alt](https://image) images
    blank line = new paragraph

Links and images accept only http(s), mailto and site-relative (/…) addresses; anything else is shown as text.
Headings get ids, so a guide can link to a section (#getting-started) and the page lists them as contents.
"""

from __future__ import annotations

import html
import re

from django.utils.safestring import mark_safe
from django.utils.text import slugify

SAFE_URL = re.compile(r'^(https?://|mailto:|/(?![/\\]))', re.I)   # not //host or /\host
_LINK = re.compile(r'\[([^\]]+)\]\(([^)\s]+)\)')
_IMG = re.compile(r'!\[([^\]]*)\]\(([^)\s]+)\)')
_CODE = re.compile(r'`([^`]+)`')
_BOLD = re.compile(r'\*\*(.+?)\*\*')
_ITALIC = re.compile(r'(?<![\*\w])\*(?!\s)(.+?)(?<!\s)\*(?![\*\w])')


def _inline(text: str) -> str:
    """Inline formatting on an already escaped line."""
    codes: list[str] = []

    def keep_code(m):
        codes.append(f'<code>{m.group(1)}</code>')
        return f'\x00{len(codes) - 1}\x00'

    text = _CODE.sub(keep_code, text)

    def img(m):
        alt, url = m.group(1), html.unescape(m.group(2))
        if not SAFE_URL.match(url):
            return m.group(0)
        return f'<img src="{html.escape(url)}" alt="{alt}" loading="lazy">'

    def link(m):
        label, url = m.group(1), html.unescape(m.group(2))
        if not SAFE_URL.match(url):
            return m.group(0)
        external = url.lower().startswith('http')
        rel = ' target="_blank" rel="noopener noreferrer"' if external else ''
        return f'<a href="{html.escape(url)}"{rel}>{label}</a>'

    text = _IMG.sub(img, text)
    text = _LINK.sub(link, text)
    text = _BOLD.sub(r'<strong>\1</strong>', text)
    text = _ITALIC.sub(r'<em>\1</em>', text)
    return re.sub('\x00(\\d+)\x00', lambda m: codes[int(m.group(1))], text)


def render(source: str) -> tuple[str, list[dict]]:
    """(html, contents): the article as HTML and its ## / ### headings as [{'id', 'title', 'level'}]."""
    lines = (source or '').replace('\r\n', '\n').split('\n')
    out: list[str] = []
    toc: list[dict] = []
    used: set[str] = set()
    para: list[str] = []
    list_tag = None
    in_code = False
    code: list[str] = []
    quote: list[str] = []

    def flush_para():
        if para:
            out.append('<p>' + _inline(' '.join(para)) + '</p>')
            para.clear()

    def close_list():
        nonlocal list_tag
        if list_tag:
            out.append(f'</{list_tag}>')
            list_tag = None

    def flush_quote():
        if quote:
            out.append('<blockquote>' + _inline(' '.join(quote)) + '</blockquote>')
            quote.clear()

    for raw in lines:
        if raw.strip().startswith('```'):
            if in_code:
                out.append('<pre><code>' + '\n'.join(code) + '</code></pre>')
                code.clear()
                in_code = False
            else:
                flush_para(); close_list(); flush_quote()
                in_code = True
            continue
        if in_code:
            code.append(html.escape(raw))
            continue

        line = html.escape(raw.rstrip())
        stripped = line.strip()
        if not stripped:
            flush_para(); close_list(); flush_quote()
            continue
        m = re.match(r'^(#{1,3})\s+(.*)$', stripped)
        if m:
            flush_para(); close_list(); flush_quote()
            level = max(2, len(m.group(1)))      # "#" and "##" are h2 (the page title is the h1), "###" h3
            title = m.group(2).strip()
            base = slugify(html.unescape(re.sub(r'<[^>]+>', '', title))) or 'section'
            hid, n = base, 2
            while hid in used:
                hid, n = f'{base}-{n}', n + 1
            used.add(hid)
            if level <= 3:
                toc.append({'id': hid, 'title': html.unescape(title), 'level': level})
            out.append(f'<h{level} id="{hid}">{_inline(title)}</h{level}>')
            continue
        if re.match(r'^(-{3,}|\*{3,})$', stripped):
            flush_para(); close_list(); flush_quote()
            out.append('<hr>')
            continue
        if stripped.startswith('&gt;'):
            flush_para(); close_list()
            quote.append(stripped[4:].strip())
            continue
        m = re.match(r'^([-*]|\d+[.)])\s+(.*)$', stripped)
        if m:
            flush_para(); flush_quote()
            tag = 'ol' if m.group(1)[0].isdigit() else 'ul'
            if list_tag != tag:
                close_list()
                out.append(f'<{tag}>')
                list_tag = tag
            out.append('<li>' + _inline(m.group(2)) + '</li>')
            continue
        close_list(); flush_quote()
        para.append(stripped)

    if in_code:
        out.append('<pre><code>' + '\n'.join(code) + '</code></pre>')
    flush_para(); close_list(); flush_quote()
    return mark_safe('\n'.join(out)), toc


def plain(source: str, limit: int = 220) -> str:
    """Text without Markdown marks, for summaries and search snippets."""
    text = re.sub(r'```.*?```', ' ', source or '', flags=re.S)
    text = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', text)
    text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'[#>*`_\-]+', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text if len(text) <= limit else text[:limit].rsplit(' ', 1)[0] + '…'
