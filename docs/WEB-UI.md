# Angular 管理端

入口在 src/RelaxNetLab.Web。管理页采用 Fluent 风格的自有 Angular 组件和内联 SVG。应用不依赖外部字体或图标服务。

## 组件与状态边界

| 目录 | 职责 | 生命周期 |
| --- | --- | --- |
| main.ts、main.html | 工作区导航、主题、服务状态、网关未配置提示 | 应用 |
| shared | 输入与输出驱动的场景选择器、线性图标 | 随页面 |
| simulation/store.ts | 加载能力与场景、预演任务、历史、轮询 | 应用，切换页面保留预演 |
| simulation/page、loss-chart | 组合操作和记录，按阶段持续时间计算 SVG 阶梯图 | 预演页 |
| gateway/store.ts | 令牌、访问权限、SignalR、快照、任务和导出 | 网关页，销毁时锁定并停止订阅 |
| gateway/page、report、history | 路径及场景配置、测量值、最近 50 条记录的筛选及分页 | 网关页 |

选择记录只改变详情，取消按钮始终指向正在执行的任务。锁定或离开页面不会取消服务端任务。需要中止时先取消并确认清理。访问令牌只保存在内存，主题偏好写入 localStorage。

## 界面约定

全局 style.css 定义语义色、导航、面板和控件。功能布局随组件封装。新增测量值时先扩展 gateway/store.ts 的返回类型，再由 report 解释单位和缺失值。保持网络回显、包计数与画面测量分开。新增操作必须保留 API 端授权验证。

桌面使用侧栏，940 像素及以下切换为顶部导航，720 像素及以下工作区变为单列。键盘焦点、当前导航、选择和禁用状态均由原生控件与 ARIA 属性表达。

## 回归

先按 [启动指南](GATEWAY.md) 构建前端和 API，再关闭运行中的 API。用独立 PowerShell 进程串行执行。

```powershell
pwsh -NoProfile -File tests/web.ps1
pwsh -NoProfile -File tests/gateway-web.ps1
```

第一项在未启用网关的环境检查主题持久化、图表比例、导航、五种视口宽度及离线流程，截图存入 reports/layout。第二项需要已配置的测试网关，覆盖只读和操作员权限、实测取消、实时刷新、筛选、导出和手机宽度。历史超过六条时还会检查翻页。

## 实测任务与对比

运行提示条显示服务端最近一次确认的阶段。浏览历史时，取消始终作用于提示条中的任务。点「返回当前实测」可以重新跟踪该任务。

gateway/metrics.ts 负责生成阶段指标和判断记录是否可比，gateway/summary 负责选择对照和绘制共用刻度的条形图。对比范围为最近 50 条记录中路径与场景相同的已完成任务。切换详情会重置对照记录。

隔离回显按阶段展示 TCP 和 UDP 耗时，超时保留文字。持续 TCP 连接实验对比放行后的等待时间。局域网实验对比上下行累计丢弃包数，流量大小会影响该计数。记录不包含应用版本匹配信息，画面连续性仍按 RECOVERY.md 单独验证。

tests/gateway-web.ps1 先运行真实网关回归，再通过浏览器内固定样本验证筛选条件、零值、超时、切换清空和窄屏布局。示例截图写入 reports/layout/gateway-example.png。

## 工作区导航

shared/navigation.ts 使用地址片段保留刷新位置和浏览器前进、后退记录。页面编号不携带令牌、搜索词或任务数据。

| 地址片段 | 内容 |
| --- | --- |
| #home | 默认首页。显示预演场景、当前服务的完成数量、网关功能开关和最近三次预演 |
| #simulation | 预演配置、时间线和临时记录 |
| #gateway | 登录后操作网关 |
| #topology | 在 RelaxDesk、MSTSC、局域网回显之间切换配置示意 |
| #reports | 筛选预演记录、返回详情或导出 CSV |
| #archive | 通过网关令牌访问受保护的实测记录、对比和导出，无任务操作按钮 |

overview/topology.ts 保存与 scripts/lan.py 和 Linux 转发脚本对应的静态路径说明。修改端口或地址时同步核对。首页的网关开关来自本机 features 接口，无法证明远端当前可达。离开网关前往预演报告会销毁网关组件并清空令牌。report-center 目录存放预演报告源码，根目录 reports 仅存放本机生成的数据。

tests/web.ps1 还会验证拓扑切换、浏览器后退及按场景返回预演详情，首页截图保存在 reports/layout/home.png。
