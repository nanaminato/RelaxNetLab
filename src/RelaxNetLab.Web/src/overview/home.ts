import { Component, computed, inject } from '@angular/core';
import { SimulationStore } from '../simulation/store';
import { Navigation } from '../shared/navigation';
import { Icon } from '../shared/icon';
import { Topology } from './topology';

@Component({
  selector:'lab-home', imports:[Topology,Icon],templateUrl:'./home.html',
  styles:`
    .cards{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-bottom:20px}
    .cards section{display:grid;gap:9px}
    .cards strong{font-size:24px;font-weight:600}
    .cards h2{font-size:14px;color:var(--muted)}
    .recent{margin-top:20px}
    @media(max-width:720px){
      .cards{grid-template-columns:1fr 1fr;gap:10px}
      .cards section{padding:12px}
      .cards section:last-child{grid-column:1/-1;display:flex;align-items:center;flex-wrap:wrap;justify-content:space-between}
      .cards strong{font-size:20px}
    }`
})
export class Home {
  readonly sim = inject(SimulationStore);
  readonly nav = inject(Navigation);
  readonly completed = computed(()=>this.sim.runs().filter(r=>r.status==='completed').length);
}
