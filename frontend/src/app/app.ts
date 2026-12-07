import { Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';
import { SnackbarHost } from './shared/snackbar';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, SnackbarHost],
  template: '<router-outlet /><app-snackbars />',
})
export class App {}
