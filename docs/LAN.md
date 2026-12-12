# 局域网限时转发测试

Windows 192.168.1.2 → Ubuntu 192.168.1.4 → Server 192.168.1.3。只有显式连接 .4 的 IPv4 客户端进入测试。内置 N01、N11 转发以普通用户运行，按来源地址限制转发。源地址过滤无法认证用户，只在可信测试网使用。保留应用的证书验证和登录授权。服务器看到的来源为 .4。

## 预检

使用 [SSH 前置配置](LINUX-LAB.md)，从仓库根目录执行。分别运行，保持 .3 直连管理通道可用。

```powershell
./scripts/lan.ps1 -ProfileName desk -CheckOnly
./scripts/lan.ps1 -ProfileName rdp -CheckOnly
./scripts/lan.ps1 -Scenario N01
./scripts/lan.ps1 -Scenario N11
```

前两项分别从 Windows 经过 .4 建立到 .3 的 TCP 48200 和 3389 连接，随后关闭，不登录。后两项使用 .4 上的回环回显服务，TCP 48290、UDP 48291 和 48292。三阶段复用同一 TCP 连接和两个 UDP 映射，检查随机回显内容和双向丢弃计数。

## 应用测试

预先准备可在 12 秒内完成的授权测试登录。仅使用专用测试会话。每轮运行一条命令，看到首条 stage 后连接 .4。入口关闭会断开经它建立的会话。

```powershell
./scripts/lan.ps1 -ProfileName desk -Scenario N11
./scripts/lan.ps1 -ProfileName rdp -Scenario N11
```

- desk 转发 TCP 48200 和 UDP 48201～48202。测试 Host 进程启动前设置 RELAXDESK_QUIC_PORT_RANGE=48201-48202。确认实际协商的端口、恢复后的地址、ICE 候选及媒体协议，排除直连、IPv6 或中继绕行。
- rdp 转发 TCP 和 UDP 3389。使用与证书匹配且解析到 .4 的测试名称，确认实际启用了 UDP。不要忽略证书警告。
- N01 全程放行。N11 从入口就绪后第 12 秒到第 15 秒双向丢弃 UDP，TCP 保持转发。第 35 秒关闭监听和会话，远端 timeout 在 42 秒兜底。Ctrl+C 断开 SSH 后检查监听是否释放。
- reports/lan 下的 JSONL 记录阶段时间和累计计数。缺少双向 TCP、双向 UDP 或 N11 中断期丢弃证据时，脚本报错。计数不能证明所有视频都经过网关。需结合端点日志记录最后一帧、恢复首帧和第一次有效输入，才能比较两款应用。
- 用户态转发把 TCP 分成两段，不适合测量端到端 TCP 重传。全协议断流可使用下方的 N90 独立内核链路。可从「Linux 网关实测」选择测试路径，或独立运行 PowerShell。网页任务共用运行锁，独立脚本应单独运行。详见[画面恢复采样](RECOVERY.md)。

## 本轮结果

两条 Server TCP 预检均成功。N11 回显在 12010 ms 开始阻断、15004 ms 恢复。上下行各丢弃两包，TCP 三次回显完整。未进行桌面登录和画面恢复测量。

## N90 局域网包级测试

1. 在场景编辑器点击「载入局域网断流预设」，确认三个阶段为 12 秒放行、3 秒双向阻断、20 秒放行。保存计划。
2. 在 Linux 网关实测中先选择「局域网回显」，再选择已保存的计划。操作员启动后本机会自动验证原 TCP 连接和两路 UDP。
3. 如需测应用，先准备可断开的专用会话。选择 RelaxDesk 或 MSTSC，重新选择已保存计划，确认计划时间和协议后启动。就绪后从 .2 连接 .4 对应端口。保持测试期间有持续画面变化，核实实际协商与端点日志。计划结束或取消会关闭转发连接。
4. 接口为 POST /api/v1/gateway/custom/{profile}，profile 可选 probe、desk、rdp。请求体沿用 N90。计划可以限定 TCP、UDP 或全部协议。允许随机丢包、延迟、抖动、限速和队列容量，禁止主动生成突发流。自动回显另要求首尾阶段丢包率为零，中段为 0 或 100 且不超过 3 秒，末段至少 3 秒。自动回显通过后才有依据进一步做应用验证。

### 权限和测量范围

N90 使用已核验 SSH 主机和 sudo 启动临时 systemd 单元，55 秒超时。已在 Linux Python 3.14 上验证。监督进程用 os.unshare 建立独立网络命名空间，检查仅有 lo，再用 tc flower 分类，分别安装上行和下行 netem 队列。转发进程先降权到 UID/GID 65534，通过 Unix 套接字接收私有链路的套接字描述符，才打开限定来源的测试入口。每轮最多使用 32 条 TCP 内部连接和 64 个 UDP 映射。没有配置物理网卡队列、宿主转发策略、路由或防火墙。

每个阶段切换时会卸载上一组队列并重新配置，耗时计入实际时间戳。上行和下行分别累计 hopUp、hopDown 的 Packets、Drops、Qlen。Qlen 是切换前尚未发出的队列长度之和，未合并进内核丢弃计数。包数是私有链路内核计数，可能包含 TCP ACK 或分段合并。TCP 在两端代理处终止，内部 Linux TCP 连接参与重传，此实验不能代表原始 Windows 端到端 TCP 的拥塞控制和重传时序。

使用 pwsh -NoProfile -File tests/packet-api.ps1 验证角色、参数、TCP 和 UDP 断流与取消清理。tests/gateway-web.ps1 覆盖网页选择、LAN 回显及报告。现有 tools/recovery.py 仍只接受 N01、N11，不将 N90 自动计入应用基线。
