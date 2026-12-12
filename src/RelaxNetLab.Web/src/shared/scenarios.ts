import { Component, input, output } from '@angular/core';

@Component({
  selector:'lab-scenarios',
  template:`
    @for (item of items(); track item.id) {
      <button class="option" [disabled]="disabled() || (lan() && item.id==='N10')"
        [attr.aria-pressed]="selected()===item.id" (click)="pick.emit(item.id)">
        <code>{{item.id}}</code>{{item.name}}<i></i>
      </button>
    }`
})
export class Scenarios {
  readonly items = input.required<{id:string;name:string}[]>();
  readonly selected = input.required<string>();
  readonly disabled = input(false);
  readonly lan = input(false);
  readonly pick = output<string>();
}
