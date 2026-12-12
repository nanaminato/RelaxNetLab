import { lossScope } from './metrics';
import { Component, inject, input } from '@angular/core';
import { GatewaySummary } from './summary';
import {PlanDetails} from '../shared/plan-details';
import { GatewayStore, Result } from './store';

@Component({
  selector:'lab-report', imports:[PlanDetails, GatewaySummary], templateUrl:'./report.html', styleUrl:'./report.css'
})
export class GatewayReport {
  readonly lossScope = lossScope;
  readonly result = input.required<Result | undefined>();
  private readonly store = inject(GatewayStore);
  readonly history = this.store.runs;
  readonly modes = this.store.modes;
  readonly labels = this.store.labels;
  readonly time = this.store.time;
  count(e:Result["events"][number],pattern:RegExp){
    return Object.entries(e.counts??{}).reduce((n,[k,v])=>n+(pattern.test(k)?v:0),0);
  }
  up=/^udp\d+Up$/;
  down=/^udp\d+Down$/;
  echo(ms:number|null){return ms===null?'超时':ms+' ms';}
}
