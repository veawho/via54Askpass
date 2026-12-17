# GitHub 同类项目调研与对比

调研时间：2026-12-17。方法：`gh search repos` 多轮关键词检索（`askpass`、`password prompt`、`credential dialog`、`agent secret prompt`、`sudo askpass agent`、`mcp credential prompt`、`human in the loop secret input`），再逐个拉取元数据与 README 核对能力，不采信搜索摘要。

## 一、结论先说

GitHub 上**没有**与本项目完全对位的项目。现存工具基本活在两个旧世界里：SSH 的 `SSH_ASKPASS` 单点适配，或某个操作系统的原生输入框补丁。交集之外的空白正是本项目的位置：

| 维度 | 现状（同类项目） | askpass-agent |
|---|---|---|
| 进程契约 | 各自为政：有的只认 `SSH_ASKPASS`，有的只做 GUI helper，有的要求走本地 HTTP 服务 | 统一：`stdout` 单行取值 + 固定退出码 0/1/2/3/4/5 |
| 输入模式 | 单一（多数只有 secret；少数只做 allow/deny 确认） | 三种：`secret` / `totp` / `confirm` |
| 平台 | 多数单平台（macOS 或 Linux 或 Windows） | Windows / macOS / Linux 全覆盖，含 `tty` 兜底 |
| 依赖 | 常见 Go/Rust/C++/C#，需编译或装机 | 单文件 Python，零第三方依赖 |
| 界面 | 系统默认控件或无界面 | 统一品牌微弹窗（via54Lab v5.0 令牌），可 `--ui classic` 回退 |
| 面向对象 | 多数面向 SSH 用户或 sudo 用户 | 面向 AI agent（含 system prompt 说明与示例） |

## 二、候选项目对比

| 项目 | ★ | 技术栈 / 许可 | 最近提交 | 核心能力 | 关键缺口 |
|---|---:|---|---|---|---|
| `theseal/ssh-askpass` | 228 | AppleScript | 2024-12-11 | macOS 上给 SSH 做确认对话（校验密钥指纹） | 只做确认，不取值；仅 macOS |
| `r-lib/askpass` | 88 | R | 2024-10-04 | R 生态里的密码输入入口，跨平台 | 绑定 R；无 TOTP / confirm 语义；无进程契约文档 |
| `lukesampson/askpass` | 14 | C# / BSD-2 | 2017-01-28 | Windows 密码输入小工具 | 十年未更新；仅 Windows；无跨平台协议 |
| `Seldaek/hidden-input` | 79 | C++ | 2021-02-02 | 终端里不回显地读一行 | 只在终端内，无 GUI；无 TOTP / confirm |
| `jdx/password-prompt` | 22 | JavaScript | 已归档 | Node 侧密码提示 | 已归档；无跨平台 GUI |
| `GlassOnTin/secure-askpass` | 29 | Python / MIT | 2026-02-02 | 加密保存 sudo 密码供 askpass 使用 | 偏凭据存储，需加密库依赖；仅 sudo 场景 |
| `lxqt/lxqt-openssh-askpass` | 22 | C++ / LGPL-2.1 | 2026-11-05 | LXQt 桌面里的 SSH askpass 对话框 | 绑定 LXQt 桌面；单一用途 |
| `patdx/sido-askpass` | 1 | Go / MIT | 2026-09-28 | 给 headless agent 的 `SUDO_ASKPASS` shim | 只覆盖 sudo；无 TOTP / confirm；需自行分发二进制 |
| `svanichkin/Secrets-service` | 1 | Go / MIT | 2025-07-11 | 本地服务处理 GUI 确认/密码请求 | 引入常驻服务与端口，攻击面更大；非命令行契约 |
| `moltenkaizen/sudo-for-ai-agents` | 0 | Shell / MIT | 2026-04-24 | macOS 上给 AI agent 的 sudo 审批 helper | 仅 macOS；仅 sudo 审批循环 |
| `ookii-dialogs/ookii-dialogs-wpf` | 1344 | C# / BSD-3 | 2026-01-23 | WPF 通用对话框库（含凭据框） | 是 UI 库不是 agent 工具；仅 Windows |
| `ethrgeist/git-credential-1password` | 120 | Go / MIT | 2026-11-12 | Git 凭据走 1Password | 依赖 1Password；仅 git 凭据场景 |

## 三、从竞品吸收并已落地的改动

1. **来源标识 `--source`**（来自 `moltenkaizen/sudo-for-ai-agents`、`patdx/sido-askpass` 的启发）：弹窗必须告诉人「是谁在要这个值」。实现在 header 右上输出 `来源 · <requestor>`。
2. **待批准命令 `--command`**（来自 sudo 审批类工具的启发）：`confirm` 模式把命令原文以灰底色块逐字展示，避免「盲点确认」。
3. **askpass 协议 drop-in**：支持 `ASKPASS_PROTOCOL=1`，或把可执行文件命名为 `ssh-askpass` / `sudo-askpass` / `git-askpass` 时，接受单个裸参数提示语，按 `secret` 处理，从而直接替换 ssh / sudo / git 的 askpass 实现。未知子命令仍按原契约以 `2` 退出，不吞错。

## 四、明确不采纳

| 能力 | 不采纳理由 |
|---|---|
| 凭据持久化存储（如 `GlassOnTin/secure-askpass`、`svanichkin/Secrets-service`） | 本项目定位是「输入通道」，存储属于 Keychain / DPAPI / Credential Manager / Vault / sops 的职责，混进来会让攻击面和安全审计边界失控 |
| 常驻本地服务 + 端口 | 端口即攻击面，进程内弹窗无监听套接字，符合最小暴露原则 |
| TOTP 生成器 | 本工具只负责「把用户手上的码安全送进管道」，生成算法属于认证器职责 |
| 编译型重写（Go/Rust） | 单文件 Python 才能在任意已装 Python 的机器零成本落地，代价用「退出码契约 + 冒烟测试」补齐 |

## 五、复现调研

```powershell
gh search repos askpass --limit 40 --json fullName,stargazersCount,language,license,updatedAt,description
gh search repos "password prompt" --limit 30 --json fullName,stargazersCount,language,updatedAt
gh search repos "agent secret prompt" --limit 30 --json fullName,stargazersCount,language,updatedAt
```

星数与提交时间会变，结论以能力矩阵为准，不以热度为准。
