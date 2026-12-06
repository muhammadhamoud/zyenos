"""Navbar help menu (templates/partials/nav_items/help.html): how many tickets are still active.

Support (the site owner) sees every active ticket; anyone else the tickets they can see (their own, an admin also
their organisation's). One count query per page, only for signed-in users.
"""
from .models import SupportTicket
from . import services as svc


def help_menu(request):
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {}
    try:
        n = svc.visible_tickets(user).filter(status__in=SupportTicket.ACTIVE).count()
    except Exception:   # e.g. before the help center migration ran: the page still renders
        n = 0
    return {'help_open_tickets': n}
