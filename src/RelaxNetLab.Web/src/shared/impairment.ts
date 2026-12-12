export const controls = [
  {key:'delayMs',label:'单向延迟 (ms)',max:60},
  {key:'jitterMs',label:'抖动 (ms)',max:30},
  {key:'rateMbps',label:'限速 (Mbit/s)',max:100},
  {key:'burstPackets',label:'UDP 突发 (包)',max:96},
  {key:'queuePackets',label:'队列上限 (包)',max:256}
] as const;

export type Stage = {durationMs:number;lossPercent:number} &
  Partial<Record<typeof controls[number]['key'],number>>;

export function advanced(stage:Stage) {
  return (stage.lossPercent>0 && stage.lossPercent<100) || controls.some(c=>!!stage[c.key]);
}

export function validOptions(stage:Stage,protocol:string) {
  return controls.every(c=>{
    const value=stage[c.key]===undefined?0:stage[c.key];
    return typeof value==='number' && Number.isInteger(value) && value>=0 && value<=c.max;
  }) && (stage.jitterMs??0)<=(stage.delayMs??0) && !(protocol==='tcp' && stage.burstPackets);
}

export function options(stage:Stage){
  return Object.fromEntries(controls.map(c=>[c.key,stage[c.key]??0]));
}

export function describe(s:Stage){
  return [s.durationMs/1000+' 秒',s.lossPercent+'% 丢包',
    s.delayMs && s.delayMs+' ± '+(s.jitterMs||0)+' ms',
    s.rateMbps && s.rateMbps+' Mbit/s',s.burstPackets && '突发 '+s.burstPackets+' 包',
    s.queuePackets && '队列 '+s.queuePackets+' 包'].filter(Boolean).join(' · ');
}
