# Linux 隔离网络验证

[首页](../README.md) · [阶段计划](ROADMAP.md) · [场景定义](TEST-PLAN.md)

## 本阶段边界

Windows 测试脚本通过 SSH 向已核验的 Linux 网关提交短时任务。网关使用系统自带的 Python 3、iproute2、nftables、systemd 和 netem。该适配器可独立于 .NET 运行，也已接入 [Angular、ASP.NET Core 和 CLI](GATEWAY.md)。离线 CLI 的 run 命令仍然只模拟时间。网关不安装常驻服务。

```text
Windows 测试进程 ──SSH──> systemd 临时单元（私有网络与挂载）
                            ├─ 普通用户控制进程 ↔ Unix socketpair ↔ 临时 Agent
                            └─ client ↔ front / NAT / back ↔ server
                               192.0.2.2     .1 / .1     198.51.100.2
```

所有测试数据只在临时网络中流动。客户端对 192.0.2.1 的 48100 端口发送合成 TCP/UDP 回显请求。网关将目标映射到 198.51.100.2，服务端看到 198.51.100.1。front 出口为下行，back 出口为上行。测试前检查网络命名空间、空接口列表和独立 /run/netns 挂载。拒绝直接在宿主网络中执行。管理网卡、Docker 和其他业务不在数据路径中。

Agent 只接受 lab-01、1～10 个阶段、每段 1.5～40 秒、总长最多 40 秒的 0% 或 100% 丢包计划。启动器只发送仓库内置场景。预置分类后按单调时钟批量修改两个队列，分别记录计划值和批处理完成时间。两方向生效存在微小时间差。

## 准备与运行

Windows 端使用 PowerShell 7 和 Python 3，需安装 Paramiko。先通过可信渠道核对 SSH 主机密钥并保存到当前用户 known_hosts。登录用户需要有权以 sudo 启动临时 systemd 单元。只在受信任的测试机和审核过的工作副本使用此工具，脚本以管理员权限运行仓库中的 Linux 适配器。生产部署需另外设计最小权限边界。

本机根目录 .gateway.local.xml 已排除在版本控制之外。新建配置时以当前 Windows 用户执行以下命令，口令通过安全输入读取，导出的 SecureString 绑定本机用户。不要复制到其他设备或提交。数组首项为默认管理地址，第二项可选。

```powershell
$hostsForLab = @((Read-Host '主地址'), (Read-Host '备用地址'))
$login = Read-Host 'SSH 用户'
$secret = Read-Host 'SSH 口令' -AsSecureString
[pscustomobject]@{Hosts=$hostsForLab;User=$login;Secret=$secret} | Export-Clixml .gateway.local.xml
git check-ignore -v .gateway.local.xml
```

在项目根目录按需运行。成功报告位于 reports/relaxnetlab-check-运行编号/run.json。没有 SSH 登录信息和业务载荷。失败时检查退出状态和终端错误。命令执行完才输出汇总。

```powershell
./tests/gateway.ps1 baseline
./tests/gateway.ps1 N01 -HostIndex 1
./tests/gateway.ps1 N10
./tests/gateway.ps1 N11
./tests/gateway.ps1 calibrate
./tests/gateway.ps1 congestion
./tests/gateway.ps1 disconnect
./tests/gateway.ps1 crash
./tests/gateway.ps1 expiry
```

## 结果与口径（2026-12-12）

Ubuntu 26.04，内核 7.0.0-44。以下为单轮样例，不是正式的性能分位数。

| 用例 | 观察结果 |
| --- | --- |
| N01 | 三阶段 TCP 和 UDP 均可回显 |
| N10 | 12 秒时两种协议均超时，15 秒恢复后两种协议均可回显 |
| N11 | 断流阶段 TCP 正常，只有 UDP 超时，恢复阶段两种协议均通过 |
| calibrate | back 延迟 30 ms，front 延迟 20 ms。UDP 回显约 51.93 ms，TCP 建连加回显约 108.13 ms。上行配置 2 Mbit/s，估算 2.046 Mbit/s |
| congestion | 同一上行速率发送 200 个 1000 字节 UDP 负载。队列上限 12 包时丢 181 包，约 154 ms 排空。上限 300 包时未丢包，约 942 ms 排空 |
| disconnect | 模拟本机 Unix 控制进程在丢包阶段退出，Agent 清理队列并验证两种回显 |
| crash / expiry | 断流生效后分别强制结束 Agent 和等待 8 秒运行时限，检测 systemd 单元不再活动 |

每阶段只发起一次新 TCP 连接和一次 UDP 回显，超时阈值 400 ms，null 表示超时。限速估算按回包间隔和原始 IPv4/UDP 包长计算。排空用时含启动探针和轮询开销，队列统计可能包含邻居发现等开销。突发实验只覆盖 N12 的队列大小对照，尚未覆盖动态带宽和竞争流。不能据此推断 RelaxDesk 画面恢复、持续连接重传或 MSTSC 体验。

## 安全退出与剩余工作

临时单元最长运行 60 秒，退出时回收其控制组和私有命名空间。SSH 断开不等于 Unix 控制连接断开，仍以单元运行上限作为兜底。没有更改主机启动项。尚未进行真实主机重启、物理链路故障、真实网关转发或多用户权限验收。现场变更前仍须完成[拓扑预检](TOPOLOGY.md)。
