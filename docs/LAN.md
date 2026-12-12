# 局域网限时转发测试

Windows 192.168.1.2 → Ubuntu 192.168.1.4 → Server 192.168.1.3。只有显式连接 .4 的 IPv4 客户端进入测试。Linux 以普通用户运行，按来源地址限制转发。源地址过滤无法认证用户，只在可信测试网使用。保留应用的证书验证和登录授权。服务器看到的来源为 .4。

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
- 用户态转发把 TCP 分成两段，不适合测量端到端 TCP 重传。N10 全协议断流须使用独立的包级损伤环境。可从「Linux 网关实测」选择测试路径，或独立运行 PowerShell。网页任务共用运行锁，独立脚本应单独运行。详见[画面恢复采样](RECOVERY.md)。

## 本轮结果

两条 Server TCP 预检均成功。N11 回显在 12010 ms 开始阻断、15004 ms 恢复。上下行各丢弃两包，TCP 三次回显完整。未进行桌面登录和画面恢复测量。
