import {Library, Plan, executable} from '../shared/library';
import { Injectable, signal, computed, DestroyRef, inject } from '@angular/core';
import {HubConnection, HubConnectionBuilder, HttpTransportType} from '@microsoft/signalr';

export interface Sample {
  plannedMs?:number; blockedMs?:number; extraWaitMs?:number; retransmissions?:number;
  counts?:Record<string,number>;
  sequence:number; kind:string; atMs:number|null; tcpMs:number|null; udpMs:number|null; lossPercent:number|null;
}
export interface Result {
  plan?:Plan; mode:string; runId:string; scenarioId:string; started:string; status:string; events:Sample[];
}

@Injectable()
export class GatewayStore {

  unlocked=signal(false);
  writable=signal(false);
  pending=signal(false);
  error=signal('');
  connected=signal(false);
  selected=signal('N11');
  profile=signal('');
  readonly library=inject(Library);
  readonly viewer=computed(()=>this.profile().startsWith('viewer-'));
  readonly eligible=computed(()=>this.viewer()?[]:this.library.items().filter(r=>executable(r.plan,this.profile())));
  readonly custom=computed(()=>this.eligible().find(r=>r.key===this.selected())?.plan);
  modes:Record<string,string>={'linux-isolated':'隔离回显','lan-probe':'局域网回显','viewer-auto':'RelaxDesk 自动回切','viewer-udp':'RelaxDesk 强制 UDP','lan-desk':'RelaxDesk','lan-rdp':'MSTSC'};
  choose(value:string){
    this.profile.set(value);
    if(!['N01','N11'].includes(this.selected())) this.selected.set('N11');
  }
  runs=signal<Result[]>([]);
  picked=signal('');
  current=computed(()=>this.runs().find(r=>r.runId===this.picked()) ?? this.runs()[0]);
  active=computed(()=>this.runs().find(r=>['running','cancelling'].includes(r.status)));
  labels:Record<string,string>={claimed:'Windows 已接单',timeout:'等待超时，请检查 Windows 助手及端口占用', 'not-started':'未启动 Viewer',running:'实测中',cancelling:'正在取消',cancelled:'已取消',completed:'已完成',
    failed:'失败',interrupted:'意外中止',baseline:'基线',restored:'恢复回显',cleanup:'清理已确认',
    'cancel-requested':'已请求取消','cleanup-unconfirmed':'清理未确认'};
  private token='';
  private hub?:HubConnection;
  private generation=0;
  private requestId=0;

  constructor(){
    const timer=setInterval(()=>{if(this.unlocked() && (!this.connected() || this.active())) void this.refresh();},3000);
    inject(DestroyRef).onDestroy(()=>{clearInterval(timer);this.lock();});
  }

  private async api(path:string,body?:object){
    const response=await fetch('/api/v1/gateway/'+path,{
      method:body?'POST':'GET', headers:{Authorization:'Bearer '+this.token,'Content-Type':'application/json'},
      body:body?JSON.stringify(body):undefined,redirect:'error'
    });
    if(!response.ok){
      if(response.status===401) this.lock();
      throw new Error(({401:'访问令牌无效，请重新输入。',403:'当前令牌为只读。',409:'已有实测任务在运行。'} as Record<number,string>)[response.status] ?? '请求失败，请检查本地服务。');
    }
    return response;
  }

  lock(){
    ++this.generation;
    ++this.requestId;
    this.token='';
    this.choose('');
    this.unlocked.set(false);
    this.connected.set(false);
    this.writable.set(false);
    this.runs.set([]);
    this.picked.set('');
    this.error.set('');
    void this.hub?.stop();
    this.hub=undefined;
  }

  async login(value:string){
    this.pending.set(true);
    this.token=value.trim();

    const generation=++this.generation;
    try {
      const access=await (await this.api('access')).json();
      if(generation!==this.generation) return;
      this.writable.set(access.execute);
      this.unlocked.set(true);
      const hub=this.hub=new HubConnectionBuilder().withUrl('/api/v1/gateway/events',{
        transport:HttpTransportType.LongPolling,accessTokenFactory:()=>this.token
      }).withAutomaticReconnect().build();
      hub.on('changed',()=>void this.refresh());
      hub.onreconnecting(()=>this.connected.set(false));
      hub.onclose(()=>{if(this.hub===hub)this.connected.set(false);});
      hub.onreconnected(()=>{this.connected.set(true);void this.refresh();});
      await this.refresh();
      if(this.hub!==hub)return;
      await hub.start().catch(()=>{});
      if(this.hub===hub){
        this.connected.set(hub.state==='Connected');
        await this.refresh();
      }
    }catch(e){this.error.set(String(e));}
    finally{this.pending.set(false);}
  }

  async health(){
    return (await this.api('health')).json();
  }

  async refresh(){
    const n=++this.requestId;
    try {
      const data:Result[]=await (await this.api('runs')).json();
      if(n===this.requestId){this.runs.set(data);this.error.set('');}
    }catch(e){this.error.set(String(e));}
  }

  async run(cancel?:Result){
    this.pending.set(true);
    try{
      const response=cancel?await this.api('runs/'+cancel.runId+'/cancel',{}):
        this.custom() ? await this.api(this.profile()?'custom/'+this.profile():'custom',this.custom()) :
        await this.api('runs',{scenarioId:this.selected(),profile:this.profile()||null});
      this.picked.set(cancel?.runId ?? (await response.json()).runId);
      await this.refresh();
    }catch(e){this.error.set(String(e));}
    finally{this.pending.set(false);}
  }

  async download(id:string){
    try{
      const file=await (await this.api('runs/'+id+'.csv')).blob();
      const link=document.createElement('a');
      link.href=URL.createObjectURL(file);
      link.download=id+'.csv';
      link.click();
      setTimeout(()=>URL.revokeObjectURL(link.href),1000);
    }catch(e){this.error.set(String(e));}
  }

  time(value:string){return new Date(value).toLocaleString('zh-CN',{hour12:false});}
}
