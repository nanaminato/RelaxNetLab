# 从 Windows 控制 Linux 隔离实验

先按 [Linux 环境说明](LINUX-LAB.md) 配置 SSH 主机密钥、依赖和本机加密凭据。只在可信工作副本运行。API 会用当前 Windows 用户身份调用仓库脚本。默认在临时私有网络中发起合成回显。选择 [LAN 路径](LAN.md) 后会在 .4 开启限时转发。

## 启动

在仓库根目录的 PowerShell 7.2+ 中运行。首次安装前端依赖需要联网。

```powershell
npm --prefix src/RelaxNetLab.Web ci
npm --prefix src/RelaxNetLab.Web run build
dotnet build src/RelaxNetLab.Api
dotnet build src/RelaxNetLab.Cli
$env:RELAXNETLAB_TOKEN = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$env:RELAXNETLAB_READ_TOKEN = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$api = ./scripts/start-gateway.ps1
```

仅启动一个实例。访问 http://127.0.0.1:5187 的「Linux 网关实测」。用对应环境变量中的令牌登录。操作令牌可启动与取消，只读令牌可查询、订阅和导出。刷新页面需重新输入。不要输入 SSH 密码。避免把令牌写进日志、URL 或仓库。仅限本机，未提供跨设备登录或个人账户审计。

## 在同一终端操作

```powershell
$cli = 'src/RelaxNetLab.Cli/bin/Debug/net11.0/RelaxNetLab.Cli.dll'
$job = dotnet $cli gateway start N11 | ConvertFrom-Json
dotnet $cli gateway list
dotnet $cli gateway get $job.runId
# 如需提前停止
dotnet $cli gateway cancel $job.runId
```

隔离模式支持 N01、N10、N11，同时只运行一个任务。取消受理后继续观察，等报告出现 restored 和 cleanup 并进入终态后再执行 `Stop-Process -Id $api.Id`，然后关闭当前终端以移除临时环境变量。强制结束进程可能无法确认清理。远端临时单元限时 60 秒，发生异常时检查 systemd 单元和命名空间再重试。

## 数据和验证

带 Bearer 令牌访问 /api/v1/gateway/runs。GET 返回最近 50 条，追加 /{id} 或 /{id}.csv 获取单次记录。POST 提交 {"scenarioId":"N11"}，POST /{id}/cancel 请求取消。未认证、只读写入、任务冲突分别返回 401、403、409。SignalR 通过 /api/v1/gateway/events 通知变更，客户端再获取快照。SQLite 文件 reports/gateway.db 保留历史，未设置自动过期。

N11 在第 12～15 秒仅阻断 UDP。lossPercent 是配置值，tcpMs 和 udpMs 是每阶段单次采样，超时显示为空。不能用它估计视频停顿时长。

关闭已有 API 后，在根目录依次执行下列实机测试。最后一项还会重启 API 核对持久记录。

```powershell
pwsh -NoProfile -File tests/managed-cancel.ps1
pwsh -NoProfile -File tests/gateway-api.ps1
pwsh -NoProfile -File tests/gateway-web.ps1
pwsh -NoProfile -File tests/gateway-cli.ps1
```

POST 请求可增加 profile 字段。probe、desk、rdp 分别对应局域网回显、RelaxDesk 和 MSTSC，仅接受 N01、N11。省略字段即使用隔离模式。局域网任务报告含累计计数和本机收到事件的 UTC 时间。可用 pwsh -NoProfile -File tests/lan-api.ps1 回归验证。

## 持续 TCP 连接恢复实验

选择隔离回显路径和「TCP 持续连接恢复」，或执行 ./tests/gateway.ps1 tcp-recovery。在线 CLI 使用 gateway start tcp-recovery。该场景仅可在临时私有网络运行。回归用例为 pwsh -NoProfile -File tests/tcp-recovery.ps1。

三轮分别计划阻断 TCP 1、3、5 秒。每轮单独建立连接，完成首次回显后双向丢弃 TCP 包，同时验证 UDP 回显。放行后检查原连接上的阻断期数据和后续数据。blocked_ms 为设置阻断的命令完成至恢复命令完成的间隔，含命令开销。extra_wait_ms 从恢复命令完成计至原连接收到回显。retransmissions 是隔离客户端命名空间内 RetransSegs 的增量，测量时仅此一条 TCP 连接。

一次 Ubuntu 回归中三轮额外等待分别为 636.97、272.97、1575.89 ms，重传分别为 4、5、6 次。该实验用于观察 Linux TCP 的恢复行为。应用画面指标单独按[当前版本基线](RECOVERY.md)测量。

## 自定义隔离计划

先在场景编辑器保存计划。用操作员令牌进入 Linux 网关实测，选隔离回显，在已保存的场景中选择并核对阶段后启动。这里使用真实 Ubuntu 的私有命名空间，不支持向 LAN 转发路径下发自定义计划。

POST /api/v1/gateway/custom 接受 v1 场景 JSON，编号 N90、目标 lab-01、协议 all、udp 或 tcp。只接受三个阶段，每阶段至少 2 整秒，总计不超过 40 秒。单次回显只能验证放行或完全阻断，故实测丢包率限定为 0 或 100。其余合法丢包率可离线预演。只读令牌不能启动任务。

服务端保存计划快照及运行结果。名称可搜索，比较 N90 还要求协议、各段时长和丢包率一致。运行 pwsh -NoProfile -File tests/custom-api.ps1 可验证权限、非法参数拒绝、UDP 阻断、TCP 对照和最终清理。
