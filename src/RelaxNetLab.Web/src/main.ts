import { Component, inject, signal } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { GatewayPage } from './gateway/page';
import { SimulationPage } from './simulation/page';
import { SimulationStore } from './simulation/store';
import { Icon } from './shared/icon';

@Component({
  selector:'lab-root', imports:[GatewayPage, SimulationPage, Icon],
  providers:[SimulationStore], templateUrl:'./main.html'
})
class Lab {
  readonly sim = inject(SimulationStore);
  readonly online = signal(false);
  readonly dark = signal(localStorage.getItem('theme') === 'dark');

  toggleTheme() {
    this.dark.update(value => !value);
    localStorage.setItem('theme', this.dark() ? 'dark' : 'light');
  }
}
bootstrapApplication(Lab).catch(console.error);
