import { Component, computed, inject, linkedSignal, output, signal } from '@angular/core';
import { GatewayStore } from './store';
import { Icon } from '../shared/icon';

@Component({
  selector:'lab-history', imports:[Icon], templateUrl:'./history.html',
  styles:`
    :host{display:block;margin-top:20px}
    input{max-width:360px}
    .chosen{box-shadow:inset 3px 0 var(--accent);padding-left:10px;background:var(--soft)}
    .entry{padding-right:8px}
    footer{display:flex;align-items:center;justify-content:flex-end;gap:12px;margin-top:12px}
    footer small{margin-right:auto}
  `
})
export class GatewayHistory {
  readonly vm = inject(GatewayStore);
  readonly selected = output<void>();
  readonly query = signal('');
  readonly size = 6;
  readonly matches = computed(() => {
    const q = this.query().trim().toLowerCase();
    return this.vm.runs().filter(r => [
      r.runId, r.scenarioId, r.plan?.name, this.vm.modes[r.mode], this.vm.labels[r.status], this.vm.time(r.started)
    ].join(' ').toLowerCase().includes(q));
  });
  readonly pages = computed(() => Math.max(1, Math.ceil(this.matches().length / this.size)));
  readonly page = linkedSignal(() => {
    this.query();
    this.pages();
    return 1;
  });
  readonly visible = computed(() => this.matches().slice((this.page()-1)*this.size, this.page()*this.size));

  select(id:string) {
    this.vm.picked.set(id);
    this.selected.emit();
  }
}
