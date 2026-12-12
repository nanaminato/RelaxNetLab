# Ubuntu 独立管理端

当前入口为 https://nanami.tail70150.ts.net:8443/ 。使用已连接 Tailscale 的设备和与网关相同的用户身份。手机与平板也使用此地址。普通同一 Wi-Fi 连接不提供访问权限。不要将 8443 配置成公网入口。旧 192.168.1.4:5187 预演服务已经停止。

## 在 Windows 上访问

在项目根目录使用 PowerShell 7。专用 Edge 配置单独直连，不修改系统代理。无参数只打开页面。加 -CopyToken 后会将指定角色的令牌复制到系统剪贴板，请注意剪贴板历史和同步，登录后及时清除。

```powershell
./scripts/open-ubuntu.ps1
./scripts/open-ubuntu.ps1 -CopyToken reader
./scripts/open-ubuntu.ps1 -CopyToken operator
```

在「网关设备」或「Linux 网关实测」中粘贴访问令牌。Windows 副本位于 reports/deploy/ubuntu-reader.xml 和 ubuntu-operator.xml，仅供创建它们的 Windows 用户通过 DPAPI 解密。不要将 SSH 密码填入页面。Windows 电脑离线不影响 Ubuntu 运行。手机端需要通过安全渠道单独取得对应令牌，优先只读。

## 运行边界

- Tailscale Serve 的 8443 端口负责 HTTPS，代理到 127.0.0.1:5188。检查 Host、Origin 和 Tailscale-User-Login。保留原 443 的其他服务。网关查询需要令牌，启动、取消需要操作员权限。预演和场景编辑面向已获准访问站点的用户。
- relaxnetlab.service 使用专用低权限账户，systemd LoadCredential 从 /etc/relaxnetlab/operator 和 reader 提供令牌。/etc/relaxnetlab/site 保存外部主机名和允许的 Tailscale 用户。令牌文件仅 root 可读，轮换后重启 API 并更新客户端副本。
- /run/relaxnetlab-agent.sock 属于 root:relaxnetlab，权限 0660。每个请求由 systemd 激活独立的 Python 执行器。固定操作、协议、阶段范围和端口，使用文件锁串行执行。隔离实验使用 PrivateNetwork，LAN 包级测试只在独立网络命名空间配置 netem。任务单元最长 60 秒。管理 API 不运行 sudo、PowerShell 或 SSH。
- Ubuntu 的局域网回显是从网关自身发起的自检。真正的桌面测试仍需 Windows 客户端显式连接 .4，转发至 .3。控制端可独立使用手机，测试流量来源仍仅限 .2。不要让 Windows 管理端和 Ubuntu 同时控制同一测试入口，两端没有共享锁。
- SQLite 位于 /var/lib/relaxnetlab/reports/gateway.db。预演历史仅在内存中，浏览器场景库按站点保存。旧站点的场景可通过 JSON 导入，旧 Windows 数据库仍在原位置。

## 打包与安装

使用 .NET 11 SDK 和项目 Node 工具链在项目根目录执行 ./scripts/package-linux.ps1。脚本生成 linux-x64 自包含 API、CLI、执行器及服务单元，不包含凭据。目标机已验证 Python 3.14、systemd、iproute2、nftables、OpenSSL、curl 以及已登录且支持 HTTPS 的 Tailscale。预留本机 5188 和 Tailscale 8443，安装前查看 tailscale serve status，避免覆盖现有映射。

通过已验证主机密钥的 SSH 上传发布包，核对 SHA-256。解压到 root 控制的专用目录，检查 install.sh 和服务文件，确认无运行中的测试后执行 sudo bash install.sh。安装脚本写入 /opt/relaxnetlab、/etc/relaxnetlab 和 systemd 单元，创建首次令牌，启用开机启动并设置 8443 映射。首次安装需从服务器受保护的凭据文件安全分发令牌。更新时保留凭据和 SQLite 数据。

```bash
systemctl status relaxnetlab.service relaxnetlab-agent.socket
tailscale serve status
RELAXNETLAB_SERVER=native /opt/relaxnetlab/cli/RelaxNetLab.Cli local list
```

远程 CLI 使用 RELAXNETLAB_SERVER=https://nanami.tail70150.ts.net:8443，本机 Linux CLI 使用 native。gateway 子命令还需 RELAXNETLAB_READ_TOKEN 或 RELAXNETLAB_TOKEN。使用 ./tests/native-https.ps1 验证当前部署的 HTTPS、鉴权、设备与历史。停用时先等待任务清理，再执行 sudo tailscale serve --https=8443 off 和 sudo systemctl disable --now relaxnetlab.service relaxnetlab-agent.socket，不要重置其他 Serve 映射。
