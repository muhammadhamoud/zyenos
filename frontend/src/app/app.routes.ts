import { Routes } from '@angular/router';
import { Shell } from './layout/shell';

/** Pages of the Angular app. Every section not listed here still opens its Django page (the menus link to it).
 *  When a section is ported, add its route here and its Django URL name to ANGULAR_ROUTES in
 *  apps/api/app/navigation.py, so the menus switch to it. */
export const routes: Routes = [
  {
    path: '',
    component: Shell,
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
      { path: 'dashboard', title: 'Dashboard', data: { heading: 'Dashboard' },
        loadComponent: () => import('./pages/dashboard/dashboard').then(m => m.DashboardPage) },
      { path: 'reports', title: 'Report Groups', data: { heading: 'Report Groups' },
        loadComponent: () => import('./pages/reports/report-groups').then(m => m.ReportGroupsPage) },
      { path: 'reports/groups/:slug', title: 'Reports', data: { heading: 'Reports' },
        loadComponent: () => import('./pages/reports/report-group').then(m => m.ReportGroupPage) },
      { path: 'reports/reports/:slug', title: 'Report', data: { heading: 'Report' },
        loadComponent: () => import('./pages/reports/report-view').then(m => m.ReportViewPage) },
      { path: 'notifications', title: 'Notifications', data: { heading: 'Notifications', subtitle: 'Alerts, report notices and operational messages.' },
        loadComponent: () => import('./pages/inbox/notifications').then(m => m.NotificationsPage) },
      { path: 'announcements', title: 'Announcements', data: { heading: 'Announcements', subtitle: 'Operational notices, release updates and management messages.' },
        loadComponent: () => import('./pages/inbox/announcements').then(m => m.AnnouncementsPage) },
      { path: 'help', title: 'Help center', data: { heading: 'Help center', subtitle: 'Guides, video tutorials, material, presentations and support.' },
        loadComponent: () => import('./pages/help/help-home').then(m => m.HelpHomePage) },
      { path: 'help/articles', title: 'Guides & tutorials', data: { heading: 'Guides & tutorials', subtitle: 'Guides, video tutorials, material, presentations and FAQs.' },
        loadComponent: () => import('./pages/help/help-articles').then(m => m.HelpArticlesPage) },
      { path: 'help/articles/:slug', title: 'Help', data: { heading: 'Help center' },
        loadComponent: () => import('./pages/help/help-article').then(m => m.HelpArticlePage) },
      { path: 'help/tickets', title: 'Support tickets', data: { heading: 'Support tickets', subtitle: 'Questions and problems sent to the support team.' },
        loadComponent: () => import('./pages/help/help-tickets').then(m => m.HelpTicketsPage) },
      { path: 'help/tickets/new', title: 'New ticket', data: { heading: 'New support ticket', subtitle: 'The support team is notified and answers here.' },
        loadComponent: () => import('./pages/help/help-ticket-new').then(m => m.HelpTicketNewPage) },
      { path: 'help/tickets/:id', title: 'Ticket', data: { heading: 'Support ticket' },
        loadComponent: () => import('./pages/help/help-ticket').then(m => m.HelpTicketPage) },
      { path: 'help/chat', title: 'Live chat', data: { heading: 'Live chat', subtitle: 'Coming soon.' },
        loadComponent: () => import('./pages/help/help-chat').then(m => m.HelpChatPage) },
      { path: 'dataops', title: 'Data Management', data: { heading: 'Data Management', subtitle: 'The daily PMS file of each property: received, loaded, missing and why.' },
        loadComponent: () => import('./pages/dataops/dataops-overview').then(m => m.DataOpsOverviewPage) },
      { path: 'dataops/days/:pk/:date', title: 'Data Management', data: { heading: 'Data Management' },
        loadComponent: () => import('./pages/dataops/dataops-day').then(m => m.DataOpsDayPage) },
      { path: 'dataops/requests', title: 'Reload requests', data: { heading: 'Reload requests', subtitle: 'Days an Owner or Admin asked the site team to load.' },
        loadComponent: () => import('./pages/dataops/dataops-requests').then(m => m.DataOpsRequestsPage) },
      { path: '**', title: 'Not found', data: { heading: 'Page not found' },
        loadComponent: () => import('./pages/not-found').then(m => m.NotFoundPage) },
    ],
  },
];
