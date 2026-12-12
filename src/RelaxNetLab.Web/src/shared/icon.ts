import { Component, input } from '@angular/core';

const paths = {
  settings:'M3 6h5m4 0h9M3 12h10m4 0h4M3 18h3m4 0h11 M12 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M17 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M10 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  home:'M3 10l9-8 9 8v11h-7v-7h-4v7H3Z',
  route:'M3 4h6v6H3z M15 14h6v6h-6z M9 7h9v4 M15 17H6v-4',
  server:'M3 3h18v7H3z M3 14h18v7H3z M6 6.5h2 M6 17.5h2',
  plan:'M3 5h18v14H3z M6 14h3l2-6 3 8 2-5 2 3',
  network:'M9 3h6v5H9z M3 16h6v5H3z M15 16h6v5h-6z M12 8v4 M6 16v-4h12v4',
  moon:'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z',
  sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
  pc:'M3 4h18v13H3z M12 17v3m-5 0h10',
  play:'M6 4v16l14-8Z',stop:'M5 5h14v14H5z',
  clock:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 6v6l4 2',
  history:'M3 5v5h5 M3 10a9 9 0 1 1 1 7 M12 7v5l4 2',
  refresh:'M20 4v6h-6 M20 10a8 8 0 1 0 0 5',
  list:'M4 6h2m4 0h10M4 12h2m4 0h10M4 18h2m4 0h10',
  key:'M14 10a6 6 0 1 0-4 4l8 8 4-4-3-3-2 1-1-1 1-2Z M8 8h.1'
};
@Component({
  selector:'lab-icon',
  template:'<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path [attr.d]="paths[name()]"/></svg>'
})
export class Icon {
  readonly name = input.required<keyof typeof paths>();
  readonly paths = paths;
}
