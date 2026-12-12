import { Injectable, signal, computed, DestroyRef, inject } from '@angular/core';

import type {Stage} from '../shared/impairment';
export interface Scenario {
  id:string; name:string; protocol:string; target:string;
  stages:Stage[];
}
export interface Run {
  runId:string; scenario:Scenario; status:string;
  events:{sequence:number; atMs:number; kind:string; lossPercent:number}[];
}

@Injectable()
export class SimulationStore {
  available=signal(false);
  native=signal(false);

  catalog = signal<Scenario[]>([]);
  runs = signal<Run[]>([]);
  selected = signal('N10');
  selectedRun = signal('');
  plan = computed(() => this.current()?.scenario ?? this.catalog().find(x => x.id === this.selected()));
  current = computed(() => this.runs().find(x => x.runId === this.selectedRun()));
  active = computed(() => this.runs().find(x => x.status === 'running'));
  error = signal('');
  busy = signal(false);
  labels:Record<string,string> = {running:'预演中', completed:'已完成', cancelled:'已取消', failed:'失败', restored:'已复原'};
  private serial = 0;

  featureState = signal<'loading'|'ready'|'error'>('loading');
  async loadFeatures() {
    this.featureState.set('loading');
    try {
      const features = await this.request<{gateway:boolean;native:boolean}>('features');
      this.native.set(features.native);
      this.available.set(features.gateway);
      this.featureState.set('ready');
    } catch {
      this.featureState.set('error');
    }
  }

  constructor() {
    void this.loadFeatures();
    void this.refresh();
    const timer = setInterval(() => { if (!this.busy() && (this.active() || this.error())) void this.refresh(); }, 350);
    inject(DestroyRef).onDestroy(() => clearInterval(timer));
  }

  private async request<T>(path:string, init?:RequestInit):Promise<T> {
    const response = await fetch('/api/v1/'+path, init);
    if (!response.ok) throw new Error(response.status === 409 ? '目标正在预演，请等待当前任务结束。' : '请求失败，请检查本地服务。');
    return response.json();
  }

  async refresh() {
    const n = ++this.serial;
    try {
      if (!this.catalog().length) this.catalog.set(await this.request<Scenario[]>('scenarios'));
      const runs = await this.request<Run[]>('runs');
      if (n !== this.serial) return;
      this.runs.set(runs);
      if (!this.selectedRun() && runs.length) this.show(runs[0]);
      this.error.set('');
    } catch { this.error.set('无法连接本地服务，正在重试…'); }
  }

  choose(id:string) { this.selected.set(id); this.selectedRun.set(''); }
  show(run:Run) { this.selected.set(run.scenario.id); this.selectedRun.set(run.runId); }

  async action(cancel?:Run, preview?:Scenario) {
    this.busy.set(true);
    ++this.serial;
    try {
      const run = cancel
        ? await this.request<Run>('runs/'+cancel.runId+'/cancel', {method:'POST',headers:{'X-Lab-Action':'cancel'}})
        : preview ? await this.request<Run>('preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(preview)})
        : await this.request<Run>('runs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({scenarioId:this.selected()})});
      this.show(run);
      await this.refresh();
      return run;
    } catch (e) { this.error.set(e instanceof Error ? e.message : '预演请求失败'); }
    finally { this.busy.set(false); }
  }
}
