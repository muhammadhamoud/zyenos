import { Component, inject } from '@angular/core';
import { RouterOutlet } from '@angular/router';
import { SnackbarHost } from './shared/snackbar';
import { AppUpdates, InstallBanner } from './shared/install';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, SnackbarHost, InstallBanner],
  template: '<router-outlet /><app-snackbars /><app-install-banner />',
})
export class App {
  constructor() { inject(AppUpdates); }   // loads a new build at the next page change
}
