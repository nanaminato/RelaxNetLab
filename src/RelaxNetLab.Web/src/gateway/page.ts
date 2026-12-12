import { Component, inject, input } from '@angular/core';
import { SimulationStore } from '../simulation/store';
import { Device } from './device';
import { progress } from './metrics';
import { GatewayReport } from './report';
import { GatewayHistory } from './history';
import {PlanDetails} from '../shared/plan-details';
import { GatewayStore } from './store';
import { Scenarios } from '../shared/scenarios';
import { Icon } from '../shared/icon';

@Component({
  selector:'lab-gateway', templateUrl:'./page.html', styleUrl:'./page.css',
  imports:[PlanDetails, Device, Scenarios, Icon, GatewayReport, GatewayHistory], providers:[GatewayStore]
})
export class GatewayPage {
  readonly deviceOnly = input(false);
  readonly reportsOnly = input(false);
  readonly progress = progress;
  readonly native = inject(SimulationStore).native;
  readonly vm = inject(GatewayStore);
  readonly catalog = input.required<{id:string;name:string}[]>();
  login(field: HTMLInputElement) {
    const token = field.value;
    field.value = '';
    void this.vm.login(token);
  }
}
