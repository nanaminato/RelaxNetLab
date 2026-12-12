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
