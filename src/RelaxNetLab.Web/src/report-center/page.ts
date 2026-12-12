import {Component, computed, inject, signal} from '@angular/core';
import {SimulationStore} from '../simulation/store';
import {Navigation} from '../shared/navigation';
import {Icon} from '../shared/icon';

@Component({
  selector:'lab-reports', imports:[Icon], templateUrl:'./page.html'
})
export class Reports {
  readonly sim = inject(SimulationStore);
  readonly nav = inject(Navigation);
  readonly query = signal('');
  readonly matches = computed(()=>this.sim.runs().filter(r=>
    [r.runId,r.scenario.id,r.scenario.name,this.sim.labels[r.status]].join(' ')
      .toLowerCase().includes(this.query().trim().toLowerCase())
  ));
}
