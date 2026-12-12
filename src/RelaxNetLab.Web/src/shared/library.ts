import {Injectable,signal} from '@angular/core';
import type {Scenario} from '../simulation/store';

import {advanced,options,validOptions} from './impairment';
export type Plan = Scenario & {version:1};
interface Entry {key:string; plan:Plan}
// LAN HTTP previews do not expose the secure-context randomUUID method.
function entryKey(){
  const bytes=crypto.getRandomValues(new Uint8Array(16));
  bytes[6]=(bytes[6]&15)|64;
  bytes[8]=(bytes[8]&63)|128;
  const hex=Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');
  return [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join('-');
}
const storageKey='relaxnetlab.plans.v1';

export function normalize(value:unknown):Plan {
  const p=value as Plan;
  if(!p || p.version!==1 || !/^N[0-9]{2}$/.test(p.id) || p.target!=='lab-01' ||
     typeof p.name!=='string' || !p.name.trim() || p.name.length>64 || /[\x00-\x1f\x7f-\x9f]/.test(p.name) ||
     !['tcp','udp','all'].includes(p.protocol) || !Array.isArray(p.stages) || p.stages.length!==3 ||
     p.stages.some(s=>!s || !validOptions(s,p.protocol) || !Number.isInteger(s.durationMs) || s.durationMs%1000!==0 ||
       s.durationMs<1000 || s.durationMs>120000 || !Number.isInteger(s.lossPercent) || s.lossPercent<0 || s.lossPercent>100))
    throw new Error('需要有效的 v1 三阶段计划，目标为 lab-01，每阶段 1～120 整秒。');
  return {version:1,id:'N90',target:'lab-01',name:p.name.trim(),protocol:p.protocol,
    stages:p.stages.map(s=>({durationMs:s.durationMs,lossPercent:s.lossPercent,...options(s)}))};
}

export function executable(plan:Plan, profile='') {
  if(profile && plan.stages.some(s=>s.burstPackets))return false;
  const [first,middle,last]=plan.stages;
  if(profile==='probe' && (first.lossPercent!==0 || last.lossPercent!==0 ||
      ![0,100].includes(middle.lossPercent) || middle.durationMs>3000 || last.durationMs<3000))return false;
  return plan.stages.every(s=>s.durationMs>=(advanced(s)?3000:2000))
    && plan.stages.reduce((total,s)=>total+s.durationMs,0)<=40000;
}

@Injectable()
export class Library {
  readonly items=signal<Entry[]>([]);
  readonly error=signal('');
  private raw:string|null=null;

  constructor(){
    try{
      this.raw=localStorage.getItem(storageKey);
      const records:Entry[]=JSON.parse(this.raw??'[]');
      this.items.set(records.map(r=>({key:r.key,plan:normalize(r.plan)})));
    }catch{this.error.set('场景库读取失败，请检查浏览器存储。');}
  }

  save(key:string, draft:Plan){
    const plan=normalize(draft);
    if(this.items().some(r=>r.key!==key && r.plan.name===plan.name))
      throw new Error('同名场景已存在，请更换名称。');
    const entry={key:key||entryKey(),plan};
    this.commit([entry,...this.items().filter(r=>r.key!==key)]);
    return entry.key;
  }

  remove(key:string){this.commit(this.items().filter(r=>r.key!==key));}

  private commit(entries:Entry[]){
    if(this.error() || localStorage.getItem(storageKey)!==this.raw)
      throw new Error('场景库已变更或不可用，请导出草稿后刷新。');
    const data=JSON.stringify(entries);
    localStorage.setItem(storageKey,data);
    this.raw=data;
    this.items.set(entries);
  }
}
