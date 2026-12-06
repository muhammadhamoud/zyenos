"""Page numbers for the Angular app's lists: ?page=N, the same page sizes as the Django pages."""

from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator


def page_of(queryset, request, per_page: int):
    """(objects of the page, {'page', 'pages', 'count', 'start', 'end'}). A page out of range gives the last one."""
    paginator = Paginator(queryset, per_page)
    try:
        page = paginator.page(request.GET.get('page') or 1)
    except PageNotAnInteger:
        page = paginator.page(1)
    except EmptyPage:
        page = paginator.page(paginator.num_pages)
    return list(page.object_list), {'page': page.number, 'pages': paginator.num_pages, 'count': paginator.count,
                                    'start': page.start_index(), 'end': page.end_index()}
