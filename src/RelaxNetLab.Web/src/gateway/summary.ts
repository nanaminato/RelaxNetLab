import {Component, computed, input, linkedSignal} from '@angular/core';
import {comparable, metrics} from './metrics';
import type {Result} from './store';

@Component({
  selector:'lab-summary', templateUrl:'./summary.html', styleUrl:'./summary.css'
})
export class GatewaySummary {
  readonly run = input.required<Result>();
  readonly history = input.required<Result[]>();
  readonly choices = computed(()=>this.history().filter(r=>comparable(this.run(),r)));
  readonly runId = computed(()=>this.run().runId);
  readonly selected = linkedSignal(()=>{ this.runId(); return ''; });
  readonly other = computed(()=>this.choices().find(r=>r.runId===this.selected()));
  readonly series = computed(()=>{
    const reference = this.other();
    return reference ? [metrics(this.run()),metrics(reference)] : [metrics(this.run())];
  });
  readonly max = computed(()=>Math.max(0.01,...this.series().flatMap(s=>s.points.map(p=>p.value??0))));
  time(value:string){return new Date(value).toLocaleString('zh-CN',{hour12:false});}
}
