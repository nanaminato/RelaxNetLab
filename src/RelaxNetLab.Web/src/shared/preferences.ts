import {Injectable, signal} from '@angular/core';

@Injectable()
export class Preferences {
  readonly dark = signal(localStorage.getItem('theme')==='dark');
  readonly interval = signal(Number(localStorage.getItem('healthSeconds'))===30 ? 30 : 0);

  toggleTheme(){
    this.dark.update(value=>!value);
    localStorage.setItem('theme',this.dark()?'dark':'light');
  }

  setPolling(enabled:boolean){
    this.interval.set(enabled?30:0);
    localStorage.setItem('healthSeconds',String(this.interval()));
  }
}
