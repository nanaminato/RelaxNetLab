import {Library} from './shared/library';
import {Preferences} from './shared/preferences';
import {Editor} from './simulation/editor';
import {Settings} from './settings/page';
import { Component, inject } from '@angular/core';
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
  selector:'lab-root', imports:[Editor, Settings, Home, Topology, Reports, GatewayPage, SimulationPage, Icon],
  providers:[Library,Preferences,SimulationStore,Navigation], templateUrl:'./main.html'
})
class Lab {
  readonly host = location.host;
  readonly sim = inject(SimulationStore);
  readonly nav = inject(Navigation);
  readonly prefs = inject(Preferences);
}
bootstrapApplication(Lab).catch(console.error);
