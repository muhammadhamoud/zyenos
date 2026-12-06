"""
Help center for the Angular app (the Django pages help:*). Same services, forms and rules as apps/helpcenter/views.py:
articles, feedback, support tickets, the live-chat waiting list. Managing content stays on the Django pages (site owner).

    GET  /api/app/help/                              home: kinds, topics, featured, tutorials, latest, my open tickets
    GET  /api/app/help/articles/?q=&kind=&category=&page=
    GET  /api/app/help/articles/<slug>/               one article (body rendered by helpcenter.markdown: escaped, safe)
    POST /api/app/help/articles/<slug>/feedback/      {"helpful": true|false, "comment": ""}
    GET  /api/app/help/tickets/?state=active|done|all&mine=1&q=&page=
    GET  /api/app/help/tickets/new/?subject=&page=    what the new-ticket form needs (choices, properties, suggestions)
    POST /api/app/help/tickets/                       multipart: subject, category, priority, property, page_url, body, attachment
    GET  /api/app/help/tickets/<id>/                  one ticket, its thread (internal notes for support only)
    POST /api/app/help/tickets/<id>/reply/            multipart: body, internal, attachment
    POST /api/app/help/tickets/<id>/status/           {"status": "..."}
    POST /api/app/help/tickets/<id>/manage/           {"assignee": id|null, "priority": "..."} (support)
    POST /api/app/help/chat/                          join / leave the live-chat waiting list
Files (article files, ticket attachments) are downloaded from the Django URLs, which check access the same way.
"""

from django.conf import settings
from django.db.models import Count, F, Q
from django.urls import reverse
from rest_framework import status as http
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.api.app import navigation
from apps.api.app.paging import page_of
from apps.api.app.views import AppAPIView, _counts
from apps.helpcenter import markdown, services as svc
from apps.helpcenter.forms import ReplyForm, TicketForm
from apps.helpcenter.models import ArticleFeedback, ChatWaitlist, HelpArticle, HelpCategory, SupportTicket
from apps.helpcenter.views import KIND_META


def _person(u) -> dict | None:
    if u is None:
        return None
    avatar = getattr(getattr(u, 'profile', None), 'avatar', None)
    return {'id': u.pk, 'name': u.get_full_name() or u.email, 'email': u.email,
            'initials': ((u.first_name or u.email or '?')[:1] + (u.last_name or '')[:1]).upper(),
            'avatar_url': avatar.url if avatar else None}


def _kind_label(kind: str, label: str) -> str:
    return label if kind in ('faq', 'release') else f'{label}s'


def _article_card(a) -> dict:
    icon, color = KIND_META.get(a.kind, ('fa-book', 'teal'))
    return {'slug': a.slug, 'title': a.title, 'kind': a.kind, 'kind_label': a.get_kind_display(), 'icon': icon, 'color': color,
            'duration': a.duration, 'is_published': a.is_published,
            'thumb': svc.youtube_thumb(a.video_url) if a.video_url else None,
            'teaser': a.summary or markdown.plain(a.body, 160),
            'category': {'slug': a.category.slug, 'name': a.category.name} if a.category_id else None}


def _ticket_row(t, support: bool) -> dict:
    return {'id': t.pk, 'number': t.number, 'subject': t.subject, 'status': t.status, 'status_label': t.get_status_display(),
            'priority': t.priority, 'priority_label': t.get_priority_display(), 'category_label': t.get_category_display(),
            'property': t.property.name if t.property_id else None, 'last_activity_at': t.last_activity_at,
            'replies': getattr(t, 'replies', None),
            'requester': (t.requester.get_full_name() or t.requester.email) if support else None,
            'assignee': (t.assignee.get_full_name() or t.assignee.email) if support and t.assignee_id else None}


def _form_errors(form) -> dict:
    return {name: [str(e) for e in errors] for name, errors in form.errors.items()}


class HelpHomeView(AppAPIView):
    def get(self, request):
        user = request.user
        arts = svc.visible_articles(user)
        counts = dict(arts.values_list('kind').annotate(n=Count('id')))
        cats = (HelpCategory.objects.filter(is_active=True)
                .annotate(n=Count('articles', filter=Q(articles__in=arts))).order_by('sort_order', 'name'))
        on_list = ChatWaitlist.objects.filter(user=user).exists()
        return Response({
            'can_manage': svc.can_manage_content(user),
            'manage_url': reverse('help:manage'),
            'kinds': [{'key': k, 'label': _kind_label(k, lbl), 'icon': KIND_META[k][0], 'color': KIND_META[k][1], 'count': counts.get(k, 0)}
                      for k, lbl in HelpArticle.Kind.choices],
            'categories': [{'slug': c.slug, 'name': c.name, 'description': c.description, 'icon': c.icon, 'color': c.color, 'count': c.n}
                           for c in cats],
            'featured': [_article_card(a) for a in arts.filter(is_featured=True).select_related('category')[:6]],
            'tutorials': [_article_card(a) for a in arts.filter(kind='tutorial').select_related('category').order_by('-published_at')[:4]],
            'latest': [_article_card(a) for a in arts.exclude(kind='tutorial').select_related('category').order_by('-published_at')[:5]],
            'my_tickets': [_ticket_row(t, False) for t in svc.visible_tickets(user).filter(status__in=SupportTicket.ACTIVE)[:4]],
            'on_waitlist': on_list,
        })


class HelpArticlesView(AppAPIView):
    def get(self, request):
        g = request.GET
        q, kind, cat = (g.get('q') or '').strip(), g.get('kind') or '', g.get('category') or ''
        qs = svc.visible_articles(request.user).select_related('category')
        if kind in HelpArticle.Kind.values:
            qs = qs.filter(kind=kind)
        else:
            kind = ''
        category = HelpCategory.objects.filter(slug=cat, is_active=True).first() if cat else None
        if category:
            qs = qs.filter(category=category)
        for word in q.split()[:6]:
            qs = qs.filter(Q(title__icontains=word) | Q(summary__icontains=word) | Q(body__icontains=word) | Q(tags__icontains=word))
        rows, page = page_of(qs.order_by('-is_featured', 'sort_order', '-published_at'), request, 18)
        return Response({
            'q': q, 'kind': kind, 'category': {'slug': category.slug, 'name': category.name} if category else None,
            'kinds': [{'key': k, 'label': _kind_label(k, lbl), 'icon': KIND_META[k][0]} for k, lbl in HelpArticle.Kind.choices],
            'categories': [{'slug': c.slug, 'name': c.name} for c in HelpCategory.objects.filter(is_active=True)],
            'can_manage': svc.can_manage_content(request.user),
            'new_url': reverse('help:article-new') + (f'?kind={kind}' if kind else ''),
            'page': page,
            'items': [_article_card(a) for a in rows],
        })


class HelpArticleView(AppAPIView):
    def get_article(self, request, slug):
        return svc.visible_articles(request.user).select_related('category').filter(slug=slug).first()

    def get(self, request, slug):
        art = self.get_article(request, slug)
        if art is None:
            return Response({'detail': 'Article not found.'}, status=http.HTTP_404_NOT_FOUND)
        HelpArticle.objects.filter(pk=art.pk).update(views=F('views') + 1)
        body, toc = markdown.render(art.body)
        mine = ArticleFeedback.objects.filter(article=art, user=request.user).first()
        votes = art.feedback.aggregate(yes=Count('id', filter=Q(helpful=True)), no=Count('id', filter=Q(helpful=False)))
        related = svc.visible_articles(request.user).exclude(pk=art.pk).select_related('category')
        related = related.filter(category=art.category) if art.category_id else related.filter(kind=art.kind)
        name = art.attachment_name or (art.attachment.name.rsplit('/', 1)[-1] if art.attachment else '')
        manage = svc.can_manage_content(request.user)
        file_url = reverse('help:article-file', args=[art.slug]) if name else None
        return Response({
            **_article_card(art),
            'summary': art.summary, 'updated_at': art.updated_at, 'views': art.views + 1,
            'body_html': str(body) if body else '',      # markdown.render escapes the text and allows a safe subset only
            'toc': [{'id': h['id'], 'title': h['title'], 'level': h['level']} for h in toc],
            'video_url': svc.youtube_embed(art.video_url), 'slides_url': svc.presentation_embed(art.embed_url),
            'file': {'name': name, 'url': file_url, 'download_url': f'{file_url}?download=1',
                     'is_pdf': name.lower().endswith('.pdf')} if name else None,
            'show_pdf_inline': bool(name.lower().endswith('.pdf') and art.kind in ('presentation', 'material')),
            'my_feedback': mine.helpful if mine else None,
            'votes': votes if manage else None,
            'edit_url': reverse('help:article-edit', args=[art.pk]) if manage else None,
            'related': [_article_card(a) for a in related[:4]],
        })


class HelpArticleFeedbackView(HelpArticleView):
    def get(self, request, slug):   # POST only
        return Response(status=http.HTTP_405_METHOD_NOT_ALLOWED)

    def post(self, request, slug):
        art = self.get_article(request, slug)
        if art is None:
            return Response({'detail': 'Article not found.'}, status=http.HTTP_404_NOT_FOUND)
        helpful = request.data.get('helpful') in (True, 'true', 'yes', '1', 1)
        ArticleFeedback.objects.update_or_create(article=art, user=request.user, defaults={
            'helpful': helpful, 'comment': str(request.data.get('comment') or '').strip()[:500]})
        return Response({'my_feedback': helpful})


class HelpTicketsView(AppAPIView):
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        user, g = request.user, request.GET
        support = svc.is_support(user)
        state = g.get('state') if g.get('state') in ('active', 'done', 'all') else 'active'
        qs = (svc.visible_tickets(user).select_related('requester', 'assignee', 'property')
              .annotate(replies=Count('messages', filter=Q(messages__is_event=False, messages__is_internal=False))))
        if state == 'active':
            qs = qs.filter(status__in=SupportTicket.ACTIVE)
        elif state == 'done':
            qs = qs.exclude(status__in=SupportTicket.ACTIVE)
        mine = g.get('mine') == '1' and support
        if mine:
            qs = qs.filter(assignee=user)
        q = (g.get('q') or '').strip()
        if q:
            num = q.upper().removeprefix('HC-').lstrip('0')
            qs = qs.filter(Q(subject__icontains=q) | Q(requester__email__icontains=q) | (Q(pk=int(num)) if num.isdigit() else Q()))
        rows, page = page_of(qs.order_by('-last_activity_at', '-pk'), request, 25)
        base = svc.visible_tickets(user)
        return Response({
            'state': state, 'q': q, 'mine': mine, 'is_support': support, 'page': page,
            'counts': {'active': base.filter(status__in=SupportTicket.ACTIVE).count(),
                       'done': base.exclude(status__in=SupportTicket.ACTIVE).count(), 'all': base.count()},
            'items': [_ticket_row(t, support) for t in rows],
        })

    def post(self, request):
        """A new ticket: the Django TicketForm validates it (subject, choices, the user's own properties, upload)."""
        form = TicketForm(request.data, request.FILES, user=request.user)
        if not form.is_valid():
            return Response({'errors': _form_errors(form)}, status=http.HTTP_400_BAD_REQUEST)
        t = svc.create_ticket(form, request.user)
        return Response({'id': t.pk, 'number': t.number, 'counts': _counts(request.user)}, status=http.HTTP_201_CREATED)


class HelpTicketNewView(AppAPIView):
    def get(self, request):
        from apps.core.common.access import get_accessible_properties, get_current_property
        g = request.GET
        q = (g.get('subject') or '')[:160]
        prop = get_current_property(request._request, request.user)
        suggestions = (svc.visible_articles(request.user).filter(Q(title__icontains=q) | Q(tags__icontains=q)).select_related('category')[:3]
                       if len(q) >= 3 else [])
        return Response({
            'initial': {'subject': q, 'page_url': (g.get('page') or '')[:300],
                        'category': g.get('category') if g.get('category') in SupportTicket.Category.values else 'question',
                        'priority': SupportTicket.Priority.NORMAL, 'property': prop.pk if prop else None},
            'categories': [{'value': v, 'label': l} for v, l in SupportTicket.Category.choices],
            'priorities': [{'value': v, 'label': l} for v, l in SupportTicket.Priority.choices],
            'properties': [{'value': p.pk, 'label': p.name} for p in get_accessible_properties(request.user).order_by('name')[:500]],
            'suggestions': [_article_card(a) for a in suggestions],
            'max_upload_mb': getattr(settings, 'HELP_MAX_UPLOAD_MB', 25),
        })


class HelpTicketView(AppAPIView):
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_ticket(self, request, pk):
        return svc.visible_tickets(request.user).select_related('requester', 'assignee', 'property').filter(pk=pk).first()

    def get(self, request, pk):
        t = self.get_ticket(request, pk)
        if t is None:
            return Response({'detail': 'Ticket not found.'}, status=http.HTTP_404_NOT_FOUND)
        user = request.user
        support = svc.is_support(user)
        thread = svc.visible_messages(t, user).select_related('author')
        page_link = navigation.link_for_url(t.page_url) if t.page_url else None
        return Response({
            'ticket': {**_ticket_row(t, True), 'requester': _person(t.requester), 'assignee': _person(t.assignee),
                       'assignee_id': t.assignee_id, 'created_at': t.created_at,
                       'page_url': t.page_url or None, 'page_link': page_link},
            'is_support': support,
            'can_reply': t.status != SupportTicket.Status.CLOSED or support,
            'thread': [{
                'id': m.pk, 'body': m.body, 'is_event': m.is_event, 'is_internal': m.is_internal, 'created_at': m.created_at,
                'author': _person(m.author), 'from_requester': m.author_id == t.requester_id,
                'file': ({'name': m.attachment_name, 'url': reverse('help:ticket-file', args=[t.pk, m.pk])} if m.attachment else None),
            } for m in thread],
            'statuses': [{'value': v, 'label': l} for v, l in SupportTicket.Status.choices],
            'priorities': [{'value': v, 'label': l} for v, l in SupportTicket.Priority.choices],
            'team': ([{'value': u.pk, 'label': (u.get_full_name() or u.email) + (' (me)' if u.pk == user.pk else '')}
                      for u in svc.support_team().order_by('first_name', 'email')] if support else []),
        })


class HelpTicketReplyView(HelpTicketView):
    def post(self, request, pk):
        t = self.get_ticket(request, pk)
        if t is None:
            return Response({'detail': 'Ticket not found.'}, status=http.HTTP_404_NOT_FOUND)
        form = ReplyForm(request.data, request.FILES)
        if not form.is_valid():
            return Response({'errors': _form_errors(form)}, status=http.HTTP_400_BAD_REQUEST)
        error = svc.reply(t, request.user, form.cleaned_data['body'], internal=form.cleaned_data.get('internal'),
                          upload=form.cleaned_data.get('attachment'))
        if error:
            return Response({'detail': error}, status=http.HTTP_400_BAD_REQUEST)
        return Response({'ok': True})


class HelpTicketStatusView(HelpTicketView):
    def post(self, request, pk):
        t = self.get_ticket(request, pk)
        if t is None:
            return Response({'detail': 'Ticket not found.'}, status=http.HTTP_404_NOT_FOUND)
        error = svc.set_status(t, request.user, str(request.data.get('status') or ''))
        if error:
            return Response({'detail': error}, status=http.HTTP_403_FORBIDDEN)
        return Response({'status': t.status, 'counts': _counts(request.user)})


class HelpTicketManageView(HelpTicketView):
    def post(self, request, pk):
        t = self.get_ticket(request, pk)
        if t is None:
            return Response({'detail': 'Ticket not found.'}, status=http.HTTP_404_NOT_FOUND)
        error = svc.assign_and_prioritise(t, request.user, request.data.get('assignee'), str(request.data.get('priority') or ''))
        if error:
            return Response({'detail': error}, status=http.HTTP_403_FORBIDDEN)
        return Response({'ok': True})


class HelpChatView(AppAPIView):
    def post(self, request):
        return Response({'on_waitlist': svc.toggle_chat_waitlist(request.user)})
