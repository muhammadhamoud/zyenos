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
      { path: '**', title: 'Not found', data: { heading: 'Page not found' },
        loadComponent: () => import('./pages/not-found').then(m => m.NotFoundPage) },
    ],
  },
];
