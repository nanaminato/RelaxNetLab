import {Component, inject} from '@angular/core';
import {Preferences} from '../shared/preferences';

@Component({
  selector:'lab-settings',
  template:`
    <h1>系统设置</h1>
    <p>偏好保存在此浏览器中，只对当前管理站点生效。</p>
    <section>
      <div class="row">
        <div><h2>深色模式</h2><small>更改所有管理页面的配色。</small></div>
        <button role="switch" aria-label="深色模式" [attr.aria-checked]="prefs.dark()" (click)="prefs.toggleTheme()">{{prefs.dark()?'开':'关'}}</button>
      </div>
      <div class="row">
        <div><h2>自动检查网关</h2><small>仅在已登录的设备页可见时，每 30 秒发起一次只读 SSH 检查。</small></div>
        <button role="switch" aria-label="自动检查网关" [attr.aria-checked]="!!prefs.interval()" (click)="prefs.setPolling(!prefs.interval())">{{prefs.interval()?'开':'关'}}</button>
      </div>
    </section>`,
  styles:`.row+.row{border-top:1px solid var(--line);padding-top:20px;margin-top:20px}
    button{min-width:62px;border-radius:20px}button[aria-checked=true]{background:var(--primary);color:white}`
})
export class Settings { readonly prefs = inject(Preferences); }
