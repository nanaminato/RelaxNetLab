import {Component, computed, input, signal} from '@angular/core';
import {Icon} from '../shared/icon';

const paths = [
  {name:'RelaxDesk', tcp:'48200', udp:'动态协商或 48201–48202', target:'Windows Server', address:'192.168.1.3',
   note:'在测试 Host 上固定 QUIC 媒体端口范围。连接测试入口后，核实媒体流没有绕过网关。'},
  {name:'MSTSC', tcp:'3389', udp:'3389', target:'Windows Server', address:'192.168.1.3',
   note:'使用与证书匹配的测试名称，确认会话启用了 UDP。保留独立管理连接。'},
  {name:'局域网回显', tcp:'48290', udp:'48291–48292', target:'本机回显服务', address:'127.0.0.1',
   note:'回显服务运行在 Ubuntu 网关内部，此路径不经过 Windows Server。'}
];

@Component({
  selector:'lab-topology', imports:[Icon], templateUrl:'./topology.html',styleUrl:'./topology.css'
})
export class Topology {
  readonly compact = input(false);
  readonly paths = paths;
  readonly selected = signal(0);
  readonly path = computed(()=>paths[this.selected()]);
}
