import { Component, inject, signal } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { Home } from './overview/home';
import { Topology } from './overview/topology';
import { Navigation } from './shared/navigation';
import { Reports } from './report-center/page';
import { GatewayPage } from './gateway/page';
import { SimulationPage } from './simulation/page';
import { SimulationStore } from './simulation/store';
import { Icon } from './shared/icon';

@Component({
  selector:'lab-root', imports:[Home, Topology, Reports, GatewayPage, SimulationPage, Icon],
  providers:[SimulationStore,Navigation], templateUrl:'./main.html'
})
class Lab {
  readonly sim = inject(SimulationStore);
  readonly nav = inject(Navigation);
  readonly dark = signal(localStorage.getItem('theme') === 'dark');

  toggleTheme() {
    this.dark.update(value => !value);
    localStorage.setItem('theme', this.dark() ? 'dark' : 'light');
  }
}
bootstrapApplication(Lab).catch(console.error);
