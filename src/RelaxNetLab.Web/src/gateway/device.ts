import { Component, DestroyRef, inject, signal } from '@angular/core';
import { SimulationStore } from '../simulation/store';
import { Preferences } from '../shared/preferences';
import { GatewayStore } from './store';
import { Icon } from '../shared/icon';

interface Health {
  checkedAt:string;
  device:null|{host:string;kernel:string;loginMs:number;uptimeSeconds:number;load1:number;missing:string[]};
}

@Component({
  selector:'lab-device', imports:[Icon],
  template:`
    <section>
      <div class="row">
        <h2><lab-icon name="server"/>Ubuntu · 192.168.1.4</h2>
        <button [disabled]="pending()" (click)="check()"><lab-icon name="refresh"/>{{pending()?'检查中…':'检查连接'}}</button>
      </div>
      <p>{{native()?'通过 Ubuntu 本地套接字检查执行器。':'使用本机已配置的 SSH 凭据和主机密钥。'}}{{prefs.interval()?'此页可见时每 30 秒刷新。':'按需手动检查。'}}</p>
      @if(error()){<p role="alert">无法获取状态，请检查本机管理服务。</p>}
      @if(snapshot();as s){
        <div class="row"><b [class.success]="!!s.device">{{s.device?(native()?'本地执行器已连接':'SSH 验证成功'):'未能确认连接'}}</b>
        <small>采样时间 {{store.time(s.checkedAt)}}</small></div>
        @if(s.device;as d){
          <div class="metrics">
            <div><small>{{native()?'执行器响应耗时':'SSH 登录耗时'}}</small><strong>{{d.loginMs}} ms</strong></div>
            <div><small>运行时间</small><strong>{{hours(d.uptimeSeconds)}} 小时</strong></div>
            <div><small>1 分钟平均负载</small><strong>{{d.load1}}</strong></div>
          </div>
          <p>内核 · {{d.kernel}}</p>
          <h2>测试工具</h2>
          @for(tool of tools;track tool){
            <div class="row tool"><code>{{tool}}</code><span>{{d.missing.includes(tool)?'未找到':'已安装'}}</span></div>
          }
        } @else {<p>请检查执行器和管理服务配置。</p>}
      }
    </section>`,
  styles:`.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px;margin:18px 0}
    .metrics div{padding:16px;background:var(--canvas);border-radius:8px}
    strong{display:block;font-size:21px;margin-top:6px}
    .tool{border-top:1px solid var(--line);padding:10px 0;margin-top:8px}`
})
export class Device {
  readonly native = inject(SimulationStore).native;
  readonly store = inject(GatewayStore);
  readonly prefs = inject(Preferences);
  readonly snapshot = signal<Health|null>(null);
  readonly pending = signal(false);
  readonly error = signal(false);
  readonly tools = ['ip','tc','nft','systemd-run'];
  hours(seconds:number){return (seconds/3600).toFixed(1);}

  constructor(){
    if(this.prefs.interval()){
      if(!document.hidden) void this.check();
      const timer=setInterval(()=>{if(!document.hidden) void this.check();},30000);
      inject(DestroyRef).onDestroy(()=>clearInterval(timer));
    }
  }

  async check(){
    if(this.pending())return;
    this.pending.set(true);
    this.error.set(false);
    try{this.snapshot.set(await this.store.health());}
    catch{this.snapshot.set(null);this.error.set(true);}
    finally{this.pending.set(false);}
  }
}
