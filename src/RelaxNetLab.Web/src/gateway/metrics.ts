import {controls} from '../shared/impairment';
import type { Result } from './store';

interface Point {
  label: string;
  value: number | null;
}

export function metrics(run: Result): {title:string; unit:string; points:Point[]} {
  if (run.scenarioId === 'tcp-recovery') {
    return {
      title:'恢复后的额外等待', unit:'ms',
      points:run.events.filter(e=>e.kind==='tcp-recovery').map(e=>({
        label:'断流 '+(e.plannedMs! / 1000)+' 秒', value:e.extraWaitMs ?? null
      }))
    };
  }
  if (run.mode !== 'linux-isolated') {
    const counts = run.events.filter(e=>e.counts && (e.kind==='stage'||e.kind==='totals')).at(-1)?.counts;
    if(run.scenarioId==='N90')return {
      title:'内核链路累计丢弃量',unit:'包',
      points:counts?.['hopUpDrops']!==undefined ? [
        {label:'上行',value:counts['hopUpDrops']},
        {label:'下行',value:counts['hopDownDrops']}
      ]:[]
    };
    return {
      title:'累计 UDP 丢弃量', unit:'包',
      points:counts ? [
        {label:'上行', value:counts['udpUpDropped'] ?? 0},
        {label:'下行', value:counts['udpDownDropped'] ?? 0}
      ] : []
    };
  }
  const stages = run.events.filter(e=>e.kind==='stage');
  return {
    title:'各阶段回显耗时', unit:'ms',
    points:stages.flatMap((e,i)=>[
      {label:(i+1)+' · TCP', value:e.tcpMs},
      {label:(i+1)+' · UDP', value:e.udpMs}
    ])
  };
}

export function comparable(a:Result,b:Result) {
  return a.status==='completed' && b.status==='completed' && a.runId!==b.runId &&
    a.mode===b.mode && a.scenarioId===b.scenarioId &&
    (a.scenarioId!=='N90' || (!!a.plan && !!b.plan && a.plan.protocol===b.plan.protocol &&
      a.plan.stages.length===b.plan.stages.length && a.plan.stages.every((s,i)=>
        s.durationMs===b.plan!.stages[i].durationMs && s.lossPercent===b.plan!.stages[i].lossPercent &&
        controls.every(c=>(s[c.key]??0)===(b.plan!.stages[i][c.key]??0)))));
}

export function lossScope(run:Result) {
  const protocol = run.plan?.protocol.toUpperCase();
  if (protocol === 'TCP' || protocol === 'UDP') return protocol;
  return run.scenarioId === 'N11' ? 'UDP' : 'TCP + UDP';
}

export function progress(run:Result) {
  const tcp = run.scenarioId==='tcp-recovery';
  const stages = run.events.filter(e=>e.kind===(tcp?'tcp-recovery':'stage'));
  const current = stages.at(-1);
  if (run.status==='cancelling') return '等待网关确认清理';
  if (run.events.at(-1)?.kind==='restored') return '正在清理';
  if (run.mode.startsWith('viewer-') && !current)
    return run.events.length ? 'Windows 已接单，正在连接' : '等待 Windows 助手接单';
  if (!current) return '正在准备测试';
  if (tcp) return '已完成 '+stages.length+' / 3 轮';
  return '阶段 '+stages.length+' / 3 · '+(current.lossPercent===100 ? '正在阻断 '+lossScope(run) : current.lossPercent ? lossScope(run)+' 计划丢包 '+current.lossPercent+'%' : current.counts && run.scenarioId==='N90' ? '弱网采样' : '正常放行');
}
