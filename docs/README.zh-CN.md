# Proxy Recovery

可恢复、可迁移、可由 AI 操作的个人自建代理管理工具。

[English](../README.md) · [Español](README.es.md) · [简体中文](README.zh-CN.md)

[恢复手册](recovery.md) · [兼容范围](compatibility.md)

所有系统默认显示英文，不跟随系统语言自动切换。西班牙语使用 `--lang es`，
简体中文需显式选择 `--lang zh-CN`。附加语言列表先列西班牙语，再列简体中文。

**这是早期测试版，尚未达到生产成熟度。** 核心目标是：A 完全不可访问时，
仅凭保存在 A 之外的加密恢复包，在 B 重建服务，再验证客户端连接。
当前可做真实 sing-box 程序的本机隔离演练；公网 B、Linux systemd 和手机导入尚需独立验收。

## 快速开始

需要 Python 3.11+。先从 sing-box 官方发行页获取 **1.12.12** 版本，
核验下载来源和摘要，解压在本仓库之外。发行包不附带第三方代理程序。

```text
python -m pip install ".[mcp]"
vpnctl --lang zh-CN --help
vpnctl init --output service.json --protocol hysteria2
vpnctl keygen --output recovery.key
vpnctl bundle create --spec service.json --key recovery.key --output initial.prb --artifact windows-amd64 程序完整路径 预期SHA256
```

以上配置和密钥应存放在仓库之外的私密工作目录。复制
`examples/host.local.windows.json`，分别建立 a.json、b.json，修改 name 和
ports，使两个服务使用不同且空闲的端口。以下命令不修改系统服务或防火墙。

```text
vpnctl recover plan --bundle initial.prb --key recovery.key --host a.json --output plan-a.json
vpnctl recover apply --bundle initial.prb --key recovery.key --host a.json --plan plan-a.json --state state-a --allow-write
vpnctl client verify --bundle initial.prb --key recovery.key --host a.json --protocol hysteria2 --work probe-a
vpnctl backup --host a.json --state state-a --key recovery.key --output backup.prb
vpnctl lab stop --state state-a --allow-write
vpnctl recover plan --bundle backup.prb --key recovery.key --host b.json --output plan-b.json
vpnctl recover apply --bundle backup.prb --key recovery.key --host b.json --plan plan-b.json --state state-b --allow-write
vpnctl client verify --bundle backup.prb --key recovery.key --host b.json --protocol hysteria2 --work probe-b
vpnctl client export --bundle backup.prb --key recovery.key --host b.json --protocol hysteria2 --output client-b.json
vpnctl lab stop --state state-b --allow-write
```

`client verify` 默认请求 example.com 的 HTTPS；自动化测试使用本机 HTTPS 服务，
不访问公网。probe-a / probe-b 必须是尚不存在的新目录。

恢复密钥与恢复包分开保管，并确保换一台电脑也能找到它们。当前使用随机恢复密钥，
没有口令找回功能。导出的客户端配置、解密后的演练目录含明文凭据，Windows 上应自行
限制目录 ACL；chmod 并不等于建立 Windows 访问控制。

Hysteria2 导出配置会信任保存的自签证书，不关闭证书验证。证书一年有效；自动续期未实现，
到期需要轮换身份和客户端资料。VLESS/Reality 需要合适的 TLS 1.3 握手目标。

## CLI 与 AI

`--lang en` / `--lang zh-CN` 控制用户提示；`--json` 输出稳定英文键和错误码。
这两个全局参数放在子命令前。配置 JSON Schema 可通过 `vpnctl schema --output schema.json` 导出。

```text
vpnctl mcp serve --workspace 私密工作目录完整路径
```

默认只读；加入 `--allow-host b.json` 才能执行该配置对应的恢复。授权还绑定启动时的配置和
主机信任信息摘要，修改后需重新授权。工作目录应包含 recovery.key、恢复包和主机配置，
不能把它设为整个用户目录。MCP 工具不返回密钥或客户端秘密，也不提供任意 shell。

## 当前限制

- 本机双进程演练不等于跨 VPS、云防火墙或手机客户端验收。
- SSH 执行器仅适用于专用空白测试机，尚未完成实机验收；不要用于生产。
- 暂无配额管理、自动故障切换、稳定订阅、二维码、GUI、自动备份调度和证书续期。
- 客户端需手动导入新配置，不承诺无感切换；服务启动与客户端验证分开报告。
- 只管理自己生成的逻辑配置，不导入整机备份，不接管现有代理和其他业务。

安装、恢复、升级、卸载步骤见恢复手册；贡献前请阅读
[CONTRIBUTING](../CONTRIBUTING.md) 与 [SECURITY](../SECURITY.md)。
