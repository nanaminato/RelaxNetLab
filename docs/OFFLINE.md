# 离线预演使用说明

[隔离网关实测](GATEWAY.md)已支持 Windows 本机控制、实时事件、只读权限、取消清理和 SQLite 历史。Linux 同机部署和现场业务验收仍待完成。

在仓库根目录运行。已验证 .NET SDK 11.0.100、Node.js 26.10、npm 11.19、Windows 11 和 Edge。首次构建需要还原依赖。预演不需要管理员权限，不接触真实网卡、Linux Agent 或远程主机。

## 命令行直接运行

```powershell
dotnet run --project src/RelaxNetLab.Cli -- list
dotnet run --project src/RelaxNetLab.Cli -- validate scenarios/N10.json
dotnet run --project src/RelaxNetLab.Cli -- run N10
```

run 也接受单个场景文件路径。默认写入 reports/运行编号/，含 run.json、events.jsonl 和 summary.csv。第三个参数可指定其他报告根目录。CLI 直接运行时跳过真实等待，结果仅表示计划时间和模拟状态，不能作为网络测量值。

| 场景 | 模拟目标 | 0～12 秒 | 12～15 秒 | 15～35 秒 |
| --- | --- | --- | --- | --- |
| N01 | 全部协议 | 无损 | 无损 | 无损 |
| N10 | 全部协议 | 无损 | 双向 100% 丢包 | 无损 |
| N11 | 仅 UDP | 无损 | 双向 100% 丢包 | 无损 |

场景 v1 使用小写开头的逻辑目标名，支持英文字母小写、数字和短横线，最长 32 字符。协议为 all、tcp 或 udp。每个阶段设 durationMs（1～120000）和 lossPercent（0～100），最多 100 段，总长不超过 600000 ms。单文件上限 64 KiB。参见 [N11 样例](../scenarios/N11.json)。

## 启动管理页

```powershell
Push-Location src/RelaxNetLab.Web
npm ci
npm run build
Pop-Location
dotnet run --project src/RelaxNetLab.Api
```

在本机打开 [管理页](http://127.0.0.1:5187)。先构建 Web，再构建或运行 API，确保静态资源复制到输出目录。场景以 10 倍速预演，35 秒计划约 3.5 秒完成。网页可取消、查看时间线、导出 CSV。其他入口启动任务后点「刷新」查看。服务仅在内存保留最近 50 次运行，Ctrl+C 停止服务。页面关闭不会停止已提交的预演。

另开终端用 CLI 操作同一服务。先构建，避免短预演在编译期间结束。

```powershell
dotnet build src/RelaxNetLab.Cli
$cli = 'src/RelaxNetLab.Cli/bin/Debug/net11.0/RelaxNetLab.Cli.dll'
$run = dotnet $cli local start N11 | ConvertFrom-Json
dotnet $cli local get $run.runId
dotnet $cli local cancel $run.runId
dotnet $cli local list
```

## 当前 API 契约

本机 HTTP 原型，使用 /api/v1 前缀。尚无用户认证，不应转发到局域网。仅接受内置场景编号。后续的 HTTPS、授权、幂等键、持久化、SignalR 和真实网络操作见[设计](DESIGN.md)。

| 方法及路径 | 行为 |
| --- | --- |
| GET /scenarios | 内置场景 |
| POST /runs | JSON 请求体 {"scenarioId":"N10"}。202 返回运行快照，未知编号 400，同目标冲突 409 |
| GET /runs | 历史快照 |
| GET /runs/{id} | 单次快照，未知编号 404 |
| POST /runs/{id}/cancel | 携带 X-Lab-Action: cancel，等待模拟复原后返回快照 |
| GET /runs/{id}.csv | 当前事件 CSV |

运行编号为 UUID。events 中 sequence 从 1 连续递增，atMs 表示已完成阶段的累计虚拟时间。取消时停留在当前阶段起点。restored 只表示模拟丢包已归零。独立 CLI 进程不共享目标锁，需要跨客户端互斥时统一使用 local 模式。

## 验证

先关闭已运行的 API，测试脚本会短暂启动本地服务，结束后回收进程。浏览器用例需要安装 Edge。

```powershell
dotnet run --project tests/RelaxNetLab.Checks
./tests/api.ps1
./tests/web.ps1
```
