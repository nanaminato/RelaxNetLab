import {Component, computed, inject, signal} from '@angular/core';
import {SimulationStore} from './store';
import {Navigation} from '../shared/navigation';
import {LossChart} from './loss-chart';
import {Icon} from '../shared/icon';

@Component({
  selector:'lab-editor', imports:[LossChart,Icon],
  template:`
    <h1>场景编辑器</h1>
    <p>自定义三阶段丢包计划。仅在本机以 10 倍速预演，不会下发到网关。</p>
    <div class="grid">
      <section>
        <h2><lab-icon name="list"/>阶段配置</h2>
        <label>协议<select [value]="protocol()" (change)="protocol.set($any($event.target).value)">
          <option value="all">TCP + UDP</option><option value="tcp">TCP</option><option value="udp">UDP</option>
        </select></label>
        <div class="fields"><small>阶段</small><small>时长（秒）</small><small>丢包率 %</small></div>
        @for(s of stages();track $index;let i=$index){
          <div class="fields"><b>{{i+1}}</b>
            <input type="number" min="1" max="120" [attr.aria-label]="'阶段 '+(i+1)+' 时长'" [value]="s.durationMs/1000" (input)="update(i,'durationMs',$any($event.target).valueAsNumber*1000)">
            <input type="number" min="0" max="100" [attr.aria-label]="'阶段 '+(i+1)+' 丢包率'" [value]="s.lossPercent" (input)="update(i,'lossPercent',$any($event.target).valueAsNumber)">
          </div>
        }
      </section>
      <section>
        <div class="row"><h2>丢包计划</h2>@if(valid()){<small>共 {{seconds()}} 秒</small>}</div>
        @if(valid()){<lab-loss-chart [phases]="stages()"/>}
        @else {<p role="alert">每阶段时长为 1～120 整秒，丢包率为 0～100 的整数。</p>}
        @if(sim.error()){<p role="alert">{{sim.error()}}</p>}
        <button class="start" [disabled]="!valid() || !!sim.active() || sim.busy()" (click)="run()">{{sim.active()?'已有预演在运行':'运行自定义预演'}}</button>
      </section>
    </div>`,
  styles:`.fields{display:grid;grid-template-columns:38px 1fr 1fr;gap:8px;align-items:center}
    input{min-width:0}label{display:block;margin:18px 0}`
})
export class Editor {
  readonly sim=inject(SimulationStore);
  readonly nav=inject(Navigation);
  readonly protocol=signal('all');
  readonly stages=signal([12000,3000,20000].map((durationMs,i)=>({durationMs,lossPercent:i===1?100:0})));
  readonly seconds=computed(()=>this.stages().reduce((n,s)=>n+s.durationMs/1000,0));
  readonly valid=computed(()=>this.stages().every(s=>Number.isInteger(s.durationMs/1000)&&s.durationMs>=1000&&s.durationMs<=120000&&Number.isInteger(s.lossPercent)&&s.lossPercent>=0&&s.lossPercent<=100));

  update(i:number,key:'durationMs'|'lossPercent',value:number){
    this.stages.update(stages=>stages.map((s,j)=>j===i?{...s,[key]:value}:s));
  }

  async run(){
    if(!this.valid())return;
    const run=await this.sim.action(undefined,{id:'N90',name:'自定义预演',protocol:this.protocol(),target:'lab-01',stages:this.stages()});
    if(run && this.nav.page()==='editor')this.nav.go('simulation');
  }
}
