import { Component, computed, input } from '@angular/core';

@Component({
  selector:'lab-loss-chart', styleUrl:'./loss-chart.css',
  template:`
  <div class="chart">
    @for(tick of [100,50,0]; track tick){
      <div class="axis" [style.bottom.%]="tick"><span>{{tick}}%</span></div>
    }
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      <polygon [attr.points]="'0,100 '+points()+' 100,100'" fill="var(--soft)"/>
      <polyline [attr.points]="points()" fill="none" stroke="var(--accent)" stroke-width="2.5" vector-effect="non-scaling-stroke"/>
    </svg>
    @for(p of segments();track $index){
      <div class="segment" [class.hit]="p.lossPercent>0" [class.live]="active()===$index"
        [style.left.%]="p.x" [style.width.%]="p.width">
        @if($index===0 || (p.x>16 && p.x<84 && p.x-segments()[$index-1].x>5)){
          <span [class.early]="p.width<14 && $index>0 && p.x>24"
                [class.late]="$index>0 && segments()[$index-1].width<14 && p.x<76">{{p.start/1000}}s</span>
        }
      </div>
    }
    <span class="end">{{total()/1000}}s</span>
  </div>
  <div class="legend">
  @for(p of segments();track $index){
    <span [class.live]="active()===$index">{{p.durationMs/1000}} 秒 · {{p.lossPercent}}% 丢包</span>
  }
  </div>`
})
export class LossChart {
  readonly phases = input.required<{durationMs:number;lossPercent:number}[]>();
  readonly active = input(-1);
  readonly total = computed(() => this.phases().reduce((sum,p)=>sum+p.durationMs,0));
  readonly segments = computed(() => {
    let elapsed = 0;
    return this.phases().map(p => {
      const start = elapsed;
      elapsed += p.durationMs;
      return {...p, start, x:start*100/this.total(), width:p.durationMs*100/this.total()};
    });
  });
  readonly points = computed(() => this.segments().map(p =>
    [p.x, p.x+p.width].map(x=>x+','+(100-p.lossPercent)).join(' ')).join(' '));
}
