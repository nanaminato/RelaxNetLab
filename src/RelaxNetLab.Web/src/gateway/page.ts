import { Component, inject, input } from '@angular/core';
import { GatewayStore } from './store';
import { Scenarios } from '../shared/scenarios';
import { Icon } from '../shared/icon';

@Component({
  selector:'lab-gateway', templateUrl:'./page.html', styleUrl:'./page.css',
  imports:[Scenarios, Icon], providers:[GatewayStore]
})
export class GatewayPage {
  readonly vm = inject(GatewayStore);
  readonly catalog = input.required<{id:string;name:string}[]>();
  login(field: HTMLInputElement) {
    const token = field.value;
    field.value = '';
    void this.vm.login(token);
  }
}
