"""Help center pages: home and search, articles (guides, tutorials, material guides, presentations, FAQs,
release notes), content management for the site owner, support tickets, and the live-chat preview."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import TemplateView

from apps.core.common.access import deny_access, get_current_property
from apps.core.common.mixins import BreadcrumbMixin
from apps.helpcenter import markdown, services as svc
from apps.helpcenter.forms import ArticleForm, CategoryForm, ReplyForm, TicketForm
from apps.helpcenter.models import ArticleFeedback, ChatWaitlist, HelpArticle, HelpCategory, SupportTicket

KIND_META = {   # icon and colour per kind (tiles, badges)
    'guide': ('fa-book-open', 'teal'), 'tutorial': ('fa-play-circle', 'rose'), 'material': ('fa-file-pdf', 'amber'),
    'presentation': ('fa-chalkboard-teacher', 'violet'), 'faq': ('fa-question-circle', 'sky'), 'release': ('fa-rocket', 'emerald'),
}


def crumbs(*tail):
    return [('Dashboard', reverse('analytics:metrics')), ('Help center', reverse('help:home') if tail else ''), *tail]


def decorate(articles):
    """Add the bits the cards need: icon, colour, video thumbnail, plain summary."""
    out = []
    for a in articles:
        a.icon, a.color = KIND_META.get(a.kind, ('fa-book', 'teal'))
        a.thumb = svc.youtube_thumb(a.video_url) if a.video_url else None
        a.teaser = a.summary or markdown.plain(a.body, 160)
        out.append(a)
    return out


class HelpMixin(LoginRequiredMixin, BreadcrumbMixin):
    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        ctx['can_manage'] = svc.can_manage_content(user)
        ctx['is_support'] = svc.is_support(user)
        return ctx


class ContentManagerMixin(HelpMixin):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not svc.can_manage_content(request.user):
            return deny_access(request, 'Only the site owner can change help content.')
        return super().dispatch(request, *args, **kwargs)


# --------------------------------------------------------------------------- browsing
class HomeView(HelpMixin, TemplateView):
    template_name = 'helpcenter/home.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        arts = svc.visible_articles(user)
        counts = dict(arts.values_list('kind').annotate(n=Count('id')))
        kinds = [{'key': k, 'label': lbl, 'icon': KIND_META[k][0], 'color': KIND_META[k][1], 'count': counts.get(k, 0)}
                 for k, lbl in HelpArticle.Kind.choices]
        cats = (HelpCategory.objects.filter(is_active=True)
                .annotate(n=Count('articles', filter=Q(articles__in=arts))).order_by('sort_order', 'name'))
        ctx.update(
            kinds=kinds, categories=cats,
            featured=decorate(arts.filter(is_featured=True)[:6]),
            tutorials=decorate(arts.filter(kind='tutorial').order_by('-published_at')[:4]),
            latest=decorate(arts.exclude(kind='tutorial').order_by('-published_at')[:5]),
            my_tickets=svc.visible_tickets(user).filter(status__in=SupportTicket.ACTIVE)[:4],
            on_waitlist=ChatWaitlist.objects.filter(user=user).exists(),
            breadcrumbs=crumbs(),
        )
        return ctx


class ArticleListView(HelpMixin, TemplateView):
    template_name = 'helpcenter/articles.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        g = self.request.GET
        q, kind, cat = g.get('q', '').strip(), g.get('kind', ''), g.get('category', '')
        qs = svc.visible_articles(self.request.user)
        if kind in HelpArticle.Kind.values:
            qs = qs.filter(kind=kind)
        category = HelpCategory.objects.filter(slug=cat, is_active=True).first() if cat else None
        if category:
            qs = qs.filter(category=category)
        for word in q.split()[:6]:
            qs = qs.filter(Q(title__icontains=word) | Q(summary__icontains=word) | Q(body__icontains=word) | Q(tags__icontains=word))
        page = Paginator(qs.order_by('-is_featured', 'sort_order', '-published_at'), 18).get_page(g.get('page'))
        decorate(page.object_list)
        ctx.update(page_obj=page, articles=page.object_list, q=q, kind=kind, category=category,
                   kinds=[(k, lbl, KIND_META[k][0]) for k, lbl in HelpArticle.Kind.choices],
                   categories=HelpCategory.objects.filter(is_active=True),
                   kind_label=dict(HelpArticle.Kind.choices).get(kind, ''),
                   breadcrumbs=crumbs(('Search' if q else (category.name if category else dict(HelpArticle.Kind.choices).get(kind, 'All articles')), '')))
        return ctx


class ArticleView(HelpMixin, TemplateView):
    template_name = 'helpcenter/article.html'

    def get_article(self):
        art = svc.visible_articles(self.request.user).filter(slug=self.kwargs['slug']).first()
        if art is None:
            raise Http404('Article not found.')
        return art

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        art = self.get_article()
        HelpArticle.objects.filter(pk=art.pk).update(views=F('views') + 1)
        body, toc = markdown.render(art.body)
        decorate([art])
        mine = ArticleFeedback.objects.filter(article=art, user=self.request.user).first()
        votes = art.feedback.aggregate(yes=Count('id', filter=Q(helpful=True)), no=Count('id', filter=Q(helpful=False)))
        related = svc.visible_articles(self.request.user).exclude(pk=art.pk)
        related = related.filter(category=art.category) if art.category_id else related.filter(kind=art.kind)
        name = art.attachment_name or (art.attachment.name.rsplit('/', 1)[-1] if art.attachment else '')
        ctype, inline = svc.file_disposition(name) if name else ('', False)
        ctx.update(
            article=art, body=body, toc=toc, video=svc.youtube_embed(art.video_url),
            slides=svc.presentation_embed(art.embed_url), file_name=name, file_is_pdf=name.lower().endswith('.pdf'),
            my_feedback=mine, votes=votes, related=decorate(related[:4]),
            breadcrumbs=crumbs((art.get_kind_display() + 's' if art.kind != 'faq' else 'FAQ', f"{reverse('help:articles')}?kind={art.kind}"), (art.title, '')),
        )
        return ctx

    def post(self, request, *args, **kwargs):
        """Was this helpful? One answer per user (a second click changes it)."""
        art = self.get_article()
        helpful = request.POST.get('helpful') == 'yes'
        ArticleFeedback.objects.update_or_create(article=art, user=request.user, defaults={
            'helpful': helpful, 'comment': request.POST.get('comment', '').strip()[:500]})
        messages.success(request, 'Thanks for the feedback.' + ('' if helpful else ' Need more help? Open a ticket and we will answer.'))
        return redirect(art.get_absolute_url() + '#feedback')


class ArticleFileView(LoginRequiredMixin, View):
    """The article's file, for users who may read the article (never a public URL)."""

    def get(self, request, slug):
        art = svc.visible_articles(request.user).filter(slug=slug).first()
        if art is None or not art.attachment:
            raise Http404('File not found.')
        name = art.attachment_name or art.attachment.name.rsplit('/', 1)[-1]
        ctype, inline = svc.file_disposition(name)
        return FileResponse(art.attachment.open('rb'), as_attachment=not inline or request.GET.get('download') == '1',
                            filename=name, content_type=ctype)


# --------------------------------------------------------------------------- content management (site owner)
class ManageView(ContentManagerMixin, TemplateView):
    template_name = 'helpcenter/manage.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        kind = self.request.GET.get('kind', '')
        qs = HelpArticle.objects.select_related('category').annotate(
            yes=Count('feedback', filter=Q(feedback__helpful=True)), no=Count('feedback', filter=Q(feedback__helpful=False)))
        if kind in HelpArticle.Kind.values:
            qs = qs.filter(kind=kind)
        ctx.update(articles=qs.order_by('kind', 'sort_order', '-published_at'), kind=kind, kinds=HelpArticle.Kind.choices,
                   categories=HelpCategory.objects.annotate(n=Count('articles')),
                   category_form=CategoryForm(prefix='cat'), waitlist=ChatWaitlist.objects.count(),
                   breadcrumbs=crumbs(('Manage content', '')))
        return ctx

    def post(self, request):
        """Add or change a category (edit: cat-id)."""
        inst = HelpCategory.objects.filter(pk=request.POST.get('cat-id') or 0).first()
        form = CategoryForm(request.POST, instance=inst, prefix='cat')
        if form.is_valid():
            c = form.save()
            messages.success(request, f'Category "{c.name}" saved.')
        else:
            messages.error(request, 'Category not saved: ' + '; '.join(f'{k}: {v[0]}' for k, v in form.errors.items()))
        return redirect('help:manage')


SIDE_FIELDS = ('kind', 'category', 'duration', 'tags', 'audience_roles', 'sort_order', 'published_at', 'slug')   # editor's side panel


class ArticleEditView(ContentManagerMixin, TemplateView):
    template_name = 'helpcenter/article_form.html'

    def get_object(self):
        pk = self.kwargs.get('pk')
        return get_object_or_404(HelpArticle, pk=pk) if pk else None

    def get_context_data(self, form=None, **kwargs):
        ctx = super().get_context_data(**kwargs)
        obj = self.get_object()
        initial = {'kind': self.request.GET.get('kind')} if not obj and self.request.GET.get('kind') in HelpArticle.Kind.values else None
        form = form or ArticleForm(instance=obj, initial=initial)
        ctx.update(form=form, object=obj, side_fields=[form[n] for n in SIDE_FIELDS],
                   breadcrumbs=crumbs(('Manage content', reverse('help:manage')), (obj.title if obj else 'New article', '')))
        return ctx

    def post(self, request, pk=None):
        obj = self.get_object()
        form = ArticleForm(request.POST, request.FILES, instance=obj)
        if request.POST.get('action') == 'delete' and obj:
            title = obj.title
            if obj.attachment:
                obj.attachment.delete(save=False)
            obj.delete()
            messages.success(request, f'"{title}" deleted.')
            return redirect('help:manage')
        if not form.is_valid():
            messages.error(request, 'Not saved: check the highlighted fields.')
            return self.render_to_response(self.get_context_data(form=form))
        art = form.save(commit=False)
        art.slug = form.cleaned_data['slug']
        upload = request.FILES.get('attachment')
        if upload:
            art.attachment_name = upload.name.rsplit('/', 1)[-1][:200]
        elif form.cleaned_data.get('remove_attachment') and art.attachment:
            art.attachment.delete(save=False)
            art.attachment, art.attachment_name = '', ''
        art.updated_by = request.user
        if not obj:
            art.created_by = request.user
        art.save()
        messages.success(request, f'"{art.title}" saved{"" if art.is_published else " as a draft (not published)"}.')
        if request.POST.get('action') == 'save_continue':
            return redirect('help:article-edit', pk=art.pk)
        return redirect(art.get_absolute_url())


class PreviewView(ContentManagerMixin, View):
    """POST body → rendered HTML, for the editor's preview tab."""

    def post(self, request):
        from django.http import HttpResponse
        body, _toc = markdown.render(request.POST.get('body', ''))
        return HttpResponse(body or '<p class="help-muted">Nothing to preview yet.</p>')


# --------------------------------------------------------------------------- tickets
class TicketListView(HelpMixin, TemplateView):
    template_name = 'helpcenter/tickets.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user, g = self.request.user, self.request.GET
        state = g.get('state', 'active')
        qs = svc.visible_tickets(user).annotate(replies=Count('messages', filter=Q(messages__is_event=False, messages__is_internal=False)))
        if state == 'active':
            qs = qs.filter(status__in=SupportTicket.ACTIVE)
        elif state == 'done':
            qs = qs.exclude(status__in=SupportTicket.ACTIVE)
        if g.get('mine') == '1' and ctx['is_support']:
            qs = qs.filter(assignee=user)
        q = g.get('q', '').strip()
        if q:
            num = q.upper().removeprefix('HC-').lstrip('0')
            qs = qs.filter(Q(subject__icontains=q) | Q(requester__email__icontains=q) | (Q(pk=int(num)) if num.isdigit() else Q()))
        page = Paginator(qs.order_by('-last_activity_at', '-pk'), 25).get_page(g.get('page'))
        base = svc.visible_tickets(user)
        ctx.update(page_obj=page, tickets=page.object_list, state=state, q=q, mine=g.get('mine') == '1',
                   counts={'active': base.filter(status__in=SupportTicket.ACTIVE).count(),
                           'done': base.exclude(status__in=SupportTicket.ACTIVE).count(), 'all': base.count()},
                   breadcrumbs=crumbs(('Support tickets', '')))
        return ctx


class TicketCreateView(HelpMixin, TemplateView):
    template_name = 'helpcenter/ticket_form.html'

    def get_context_data(self, form=None, **kwargs):
        ctx = super().get_context_data(**kwargs)
        g = self.request.GET
        prop = get_current_property(self.request, self.request.user)
        initial = {'subject': g.get('subject', '')[:160], 'page_url': g.get('page', '')[:300],
                   'category': g.get('category') if g.get('category') in SupportTicket.Category.values else 'question',
                   'property': prop.pk if prop else None}
        q = initial['subject']
        suggestions = decorate(svc.visible_articles(self.request.user).filter(
            Q(title__icontains=q) | Q(tags__icontains=q))[:3]) if len(q) >= 3 else []
        ctx.update(form=form or TicketForm(initial=initial, user=self.request.user), suggestions=suggestions,
                   breadcrumbs=crumbs(('Support tickets', reverse('help:tickets')), ('New ticket', '')))
        return ctx

    def post(self, request):
        form = TicketForm(request.POST, request.FILES, user=request.user)
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(form=form))
        t = form.save(commit=False)
        t.requester = request.user
        t.organization_id = t.property.organization_id if t.property_id else (
            next(iter(svc.user_org_ids(request.user)), None))
        t.save()
        svc.add_message(t, request.user, form.cleaned_data['body'], upload=form.cleaned_data.get('attachment'))
        svc.after_create(t)
        messages.success(request, f'Ticket {t.number} sent. The support team is notified and you will see replies here and in the bell.')
        return redirect(t.get_absolute_url())


class TicketView(HelpMixin, TemplateView):
    template_name = 'helpcenter/ticket.html'

    def get_ticket(self):
        t = svc.visible_tickets(self.request.user).filter(pk=self.kwargs['pk']).first()
        if t is None:
            raise Http404('Ticket not found.')
        return t

    def get_context_data(self, form=None, **kwargs):
        ctx = super().get_context_data(**kwargs)
        t = self.get_ticket()
        ctx.update(ticket=t, thread=svc.visible_messages(t, self.request.user), form=form or ReplyForm(),
                   statuses=SupportTicket.Status.choices, priorities=SupportTicket.Priority.choices,
                   team=svc.support_team().order_by('first_name', 'email'),
                   can_reply=t.status != SupportTicket.Status.CLOSED or ctx['is_support'],
                   breadcrumbs=crumbs(('Support tickets', reverse('help:tickets')), (t.number, '')))
        return ctx

    def post(self, request, pk):
        t = self.get_ticket()
        user = request.user
        support = svc.is_support(user)
        action = request.POST.get('action', 'reply')
        if action == 'status':
            status = request.POST.get('status')
            if not support and status not in ('resolved', 'open'):   # a requester may close or reopen only
                return deny_access(request, 'Only the support team can set that status.')
            if svc.change_status(t, user, status):
                messages.success(request, f'{t.number} is now {t.get_status_display().lower()}.')
            return redirect(t.get_absolute_url())
        if action == 'manage' and support:
            changes = []
            assignee = svc.support_team().filter(pk=request.POST.get('assignee') or 0).first()
            if (assignee.pk if assignee else None) != t.assignee_id:
                t.assignee = assignee
                changes.append(f'Assigned to {assignee.get_full_name() or assignee.email}' if assignee else 'Unassigned')
            prio = request.POST.get('priority')
            if prio in SupportTicket.Priority.values and prio != t.priority:
                t.priority = prio
                changes.append(f'Priority: {t.get_priority_display()}')
            if changes:
                t.save(update_fields=['assignee', 'priority', 'updated_at'])
                svc.add_message(t, user, ' · '.join(changes), event=True)
                if assignee and assignee.pk != user.pk and 'Assigned' in changes[0]:
                    svc.notify([assignee], title=f'{t.number} assigned to you', message=t.subject, link=t.get_absolute_url())
                messages.success(request, 'Ticket updated.')
            return redirect(t.get_absolute_url())
        form = ReplyForm(request.POST, request.FILES)
        if not form.is_valid():
            messages.error(request, 'Reply not sent: ' + '; '.join(v[0] for v in form.errors.values()))
            return self.render_to_response(self.get_context_data(form=form))
        if t.status == SupportTicket.Status.CLOSED and not support:
            messages.error(request, 'This ticket is closed: open a new one.')
            return redirect(t.get_absolute_url())
        internal = support and form.cleaned_data.get('internal')
        svc.add_message(t, user, form.cleaned_data['body'], internal=internal, upload=form.cleaned_data.get('attachment'))
        if not internal:
            if support and user.pk != t.requester_id and t.status in ('open', 'in_progress'):
                svc.change_status(t, user, 'waiting', quiet=True)
            elif not support and t.status in ('waiting', 'resolved'):
                svc.change_status(t, user, 'open', quiet=True)
        svc.after_reply(t, user, internal)
        messages.success(request, 'Internal note added.' if internal else 'Reply sent.')
        return redirect(t.get_absolute_url() + '#latest')


class TicketFileView(LoginRequiredMixin, View):
    def get(self, request, pk, msg):
        t = svc.visible_tickets(request.user).filter(pk=pk).first()
        m = svc.visible_messages(t, request.user).filter(pk=msg).first() if t else None
        if m is None or not m.attachment:
            raise Http404('File not found.')
        name = m.attachment_name or m.attachment.name.rsplit('/', 1)[-1]
        ctype, inline = svc.file_disposition(name)
        return FileResponse(m.attachment.open('rb'), as_attachment=not inline, filename=name, content_type=ctype)


# --------------------------------------------------------------------------- live chat (coming soon)
class ChatView(HelpMixin, TemplateView):
    template_name = 'helpcenter/chat.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(on_waitlist=ChatWaitlist.objects.filter(user=self.request.user).exists(),
                   breadcrumbs=crumbs(('Live chat', '')))
        return ctx

    def post(self, request):
        row = ChatWaitlist.objects.filter(user=request.user).first()
        if row:
            row.delete()
            messages.info(request, 'You will not get a notice when live chat opens.')
        else:
            ChatWaitlist.objects.create(user=request.user)
            messages.success(request, 'Done: you will get a notice in the bell when live chat opens.')
        nxt = request.POST.get('next') or ''
        return redirect(nxt if nxt.startswith('/help/') and '\\' not in nxt else 'help:chat')
