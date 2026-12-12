import {Component,input} from '@angular/core';
import {describe,Stage} from './impairment';

@Component({
  selector:'lab-plan-details',
  template:`@for(s of stages();track $index){<small>{{$index+1}} · {{describe(s)}}</small>}`,
  styles:`small{display:block;padding:5px 0} :host{display:block;margin:10px 0}`
})
export class PlanDetails {
  readonly describe=describe;
  readonly stages=input.required<Stage[]>();
}
