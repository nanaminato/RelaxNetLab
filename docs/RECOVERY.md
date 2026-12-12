# 比较可见画面恢复

此方法适用于 Windows Viewer 与 MSTSC。浏览器标记每 100 ms 变换一次。采样记录标记变化和失效时间，不保存桌面图片。请使用专门授权的测试桌面。测试结束时转发连接会关闭。

1. 完成 [LAN 预检](LAN.md)，按 [启动指南](GATEWAY.md) 构建并启动 API。先在「Linux 网关实测」里选择局域网回显跑完 N11。
2. 让对应的 Server 会话在浏览器打开 [marker.html](../tools/marker.html)，保持前台。MSTSC 和共享桌面可能处于不同会话，分别确认。建议预先固定窗口尺寸、缩放和位置。
3. 在启动 API 的 Windows 终端执行下方示例。两个数字是本机物理像素坐标，指向四格标记整体的中心。step 是单格显示宽度。示例适合标记居中的 1920×1080 屏幕且实际单格宽度为 80 像素。

```powershell
python tools/recovery.py 960 540 --step 80 --build "viewer版本-host版本-编码-分辨率"
```

4. 采样持续 75 秒。请在前 20 秒内用网页选择 RelaxDesk 或 MSTSC 和 N01 或 N11，启动局域网实测。入口就绪后立即从 .2 连接 .4，确保第 10 秒前标记已正常变化。不要遮挡标记或移动窗口。浏览器可在另一屏操作。
5. 采样结束后，从网页该次记录的「画面采样编号」复制完整 UUID 输入终端。工具用本机只读令牌或操作令牌获取事件。结果写入 reports/lan 下同编号的 .recovery.json 文件。

| 指标 | 含义 |
|---|---|
| firstChangeAfterRestoreMs | Windows API 收到恢复通知至下一次可见变化的时间 |
| maxChangeGapMs | 中断前最后一次变化到恢复后首次变化之间的最大相邻间隔 |
| changesDuringBlock | 阻断期间观察到的变化次数，可用于判断画面是否持续更新 |

以 API 的 observedUtc 对齐本机采样。SSH 通知延迟、浏览器计时、编码与约 20 ms 的采样间隔都引入误差。四种状态每 400 ms 循环，同一颜色可能漏掉更新。视觉变化可以来自缓存帧。该值不能直接作为网络恢复耗时、精确首帧耗时或输入响应时间。

仅接受完成的应用 N01、N11 记录。中断前两秒不足五次变化、标记丢失、采样间隔超过 150 ms 或恢复通知后 18 秒内没有变化时应检查环境并记录无效原因。超出窗口的长卡顿单独计数，避免只报告成功样本。

回归命令为 python tests/recovery_checks.py 和 pwsh -NoProfile -File tests/gateway-web.ps1。前者使用合成时间线，后者验证 Edge 中标记的四种状态以及 LAN 操作。两者均无法代替真实远程桌面验证。

## 当前版本基线

先跑无损 N01，记录完整编号。随后用相同的 --build 标签在采样命令末尾增加 --baseline 和 N01 的 UUID，再启动 N11。标签由测试者填写，需包含实际应用版本和配置。MSTSC 与 RelaxDesk 各自使用自己的基线。

两轮都取入口就绪后约第 12～15 秒为对照窗口。N01 没有阻断，changesDuringBlock 代表窗口内的变化次数，firstChangeAfterRestoreMs 表示窗口结束至下次变化的间隔。maxGapDeltaMs 为 N11 最大变化间隔减去 N01 最大变化间隔，windowChangeDelta 为变化次数之差。中断期间持续更新时，窗口结束后的首次变化不代表用户经历了卡顿。约 100 ms 的标记周期限制了可分辨的短暂停顿。
