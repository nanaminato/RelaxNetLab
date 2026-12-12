import { Injectable, signal, DestroyRef, inject } from '@angular/core';

export const pages = [
  {id:'home', label:'概览', icon:'home'},
  {id:'simulation', label:'场景预演', icon:'plan'},
  {id:'editor', label:'场景编辑器', icon:'list'},
  {id:'device', label:'网关设备', icon:'server'},
  {id:'gateway', label:'Linux 网关实测', icon:'network'},
  {id:'topology', label:'网络拓扑', icon:'route'},
  {id:'reports', label:'报告中心', icon:'history'},
  {id:'settings', label:'系统设置', icon:'settings'},
] as const;

type Page = typeof pages[number]['id'] | 'archive';

@Injectable()
export class Navigation {
  readonly pages = pages;
  readonly page = signal<Page>(this.read());

  constructor() {
    const update = () => {
      this.page.set(this.read());
      window.scrollTo(0,0);
    };
    window.addEventListener('hashchange', update);
    inject(DestroyRef).onDestroy(()=>window.removeEventListener('hashchange',update));
  }

  go(page:Page) { location.hash = page; }

  private read():Page {
    const value = location.hash.slice(1);
    return value==='archive' ? value : pages.find(p=>p.id===value)?.id ?? 'home';
  }
}
