import { Component, inject } from '@angular/core';
import { SimulationStore } from './store';
import { Icon } from '../shared/icon';
import { Scenarios } from '../shared/scenarios';
import { LossChart } from './loss-chart';

@Component({
  selector:'lab-simulation', templateUrl:'./page.html',
  imports:[Icon, Scenarios, LossChart]
})
export class SimulationPage {
  readonly vm = inject(SimulationStore);
}
