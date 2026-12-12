import {Component, computed, inject, signal} from '@angular/core';
import {SimulationStore} from './store';
import {Navigation} from '../shared/navigation';
import {LossChart} from './loss-chart';
import {Icon} from '../shared/icon';
import {Library, Plan, executable, normalize} from '../shared/library';

import {controls,Stage} from '../shared/impairment';
const initial:Plan={version:1,id:'N90',target:'lab-01',name:'自定义预演',protocol:'all',
  stages:[12000,3000,20000].map((durationMs,i)=>({durationMs,lossPercent:i===1?100:0}))};

@Component({
  selector:'lab-editor', imports:[LossChart,Icon],templateUrl:'./editor.html',
  styles:`.tuning{display:grid;grid-template-columns:minmax(115px,1.6fr) repeat(3,minmax(0,1fr));gap:6px;align-items:center;font-size:13px}
    .tuning input{padding:7px 4px} .tuning small{display:block;font-size:11px}
    @media(max-width:400px){.tuning{grid-template-columns:98px repeat(3,minmax(0,1fr))}}
    .fields{display:grid;grid-template-columns:38px 1fr 1fr;gap:8px;align-items:center}
    input{min-width:0}input[hidden]{display:none}label{display:block;margin:14px 0}
    .actions,.record{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
    .record{justify-content:space-between;padding:12px 0;border-top:1px solid var(--line);overflow-wrap:anywhere}
    .record small,button+small{display:block;margin-top:6px}`
})
export class Editor {
  readonly controls=controls;
  packetPreset(){
    this.load({...initial,name:'局域网双向断流',protocol:'all'});
  }
  preset(){
    this.load({...initial,name:'UDP 弱网与突发排队',protocol:'udp',stages:[
      {durationMs:3000,lossPercent:20,delayMs:25,jitterMs:5},
      {durationMs:3000,lossPercent:0,rateMbps:2,burstPackets:96,queuePackets:128},
      {durationMs:3000,lossPercent:0,rateMbps:2,burstPackets:96,queuePackets:12}
    ]});
  }
  readonly sim=inject(SimulationStore);
  readonly nav=inject(Navigation);
  readonly library=inject(Library);
  readonly key=signal('');
  readonly name=signal(initial.name);
  readonly protocol=signal(initial.protocol);
  readonly stages=signal(initial.stages);
  readonly message=signal('');
  readonly canRun=executable;
  readonly seconds=computed(()=>this.stages().reduce((n,s)=>n+s.durationMs/1000,0));
  readonly draft=computed<Plan>(()=>({...initial,name:this.name(),protocol:this.protocol(),stages:this.stages()}));
  readonly valid=computed(()=>{try{normalize(this.draft());return true;}catch{return false;}});
  readonly eligible=computed(()=>this.valid() && executable(this.draft()));

  update(i:number,key:keyof Stage,value:number){
    this.stages.update(stages=>stages.map((s,j)=>j===i?{...s,[key]:value}:s));
  }

  load(plan:Plan,key=''){
    this.key.set(key);
    this.name.set(plan.name);
    this.protocol.set(plan.protocol);
    this.stages.set(plan.stages);
    this.message.set('');
    window.scrollTo(0,0);
  }

  reset(){this.load(initial);}

  save(){
    try{
      const plan=normalize(this.draft());
      this.load(plan,this.library.save(this.key(),plan));
      this.message.set('已保存 · '+plan.name);
    }catch(e){this.message.set(String(e));}
  }

  copy(plan:Plan){
    this.load({...plan,name:plan.name.slice(0,58)+' 副本'});
    this.message.set('已复制到编辑器，保存后创建独立场景。');
  }

  remove(key:string){
    if(!confirm('删除当前浏览器中的这条场景？已生成的报告会保留。'))return;
    try{
      this.library.remove(key);
      if(key===this.key())this.reset();
      this.message.set('已删除场景');
    }catch(e){this.message.set(String(e));}
  }

  async importFile(input:HTMLInputElement){
    const file=input.files?.[0];
    input.value='';
    if(!file)return;
    try{
      if(file.size>65536)throw new Error('文件不能超过 64 KiB');
      this.load(normalize(JSON.parse(await file.text())));
      this.message.set('已导入草稿，保存后加入场景库。');
    }catch(e){this.message.set(e instanceof SyntaxError?'JSON 格式无效':String(e));}
  }

  download(){
    const link=document.createElement('a');
    link.href=URL.createObjectURL(new Blob([JSON.stringify(normalize(this.draft()),null,2)],{type:'application/json'}));
    link.download='N90.json';
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  }

  async run(){
    if(!this.valid())return;
    const run=await this.sim.action(undefined,normalize(this.draft()));
    if(run && this.nav.page()==='editor')this.nav.go('simulation');
  }
}
