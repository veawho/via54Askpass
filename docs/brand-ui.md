# via54Lab 品牌界面落地说明

本文说明 `askpass_brand.py` 如何把 via54Lab 的 BIS/CIS 规范落成一个 520/390 px 微弹窗，以及哪些部分是硬约束、哪些是平台妥协。

## 一、依据来源

| 类型 | 位置 |
|---|---|
| 品牌手册 | `D:\agent\ai\projects\via54Brand\docs\via54Lab_BIS_CIS_品牌识别手册_v5.0.pdf`（v3/v4 已归档） |
| 设计令牌 | `D:\agent\ai\projects\via54Brand\tokens\via54lab-tokens.json`（v5.0.0） |
| 标志资源 | `via54Brand\logos\`、`via54Brand\icons\`（Tier 2 navbar lockup、mark、mark-squircle） |

手册要求桌面端 Web/App 改动必须做冷启动或截图校验，因此本仓库保留 `tools/shot.py` 作为视觉回归入口。

## 二、令牌映射（实现即规范）

| 语义 | 令牌键 | 浅色 | 深色 |
|---|---|---|---|
| 画布 | `canvas` | `#F2F6FD` | `#040D24` |
| 弹窗表面 | `surface` | `#FFFFFF` | `#091536` |
| 次级表面（色块/命令行） | `surface_alt` | `#F8FAFD` | `#0F204B` |
| 输入槽 | `surface_sunken` | `#E8F0FC` | `#162B61` |
| 描边 | `border` / `border_strong` | `#D9E8FF` / `#B8D4FF` | `#162B61` / `#1E3A7B` |
| 主文字 | `text` | `#071842`（Deep Navy） | `#EAF2FF` |
| 次级文字 | `text_muted` / `text_faint` | `#5A6B8C` / `#8A9AB5` | `#9DB0D4` / `#6E82A8` |
| 主操作 | `primary` | `#0866FF` | `#1E88FF` |
| 主操作悬停/按下 | `primary_hover` / `primary_press` | `#1E88FF` / `#0047D6` | `#4D97FF` / `#0866FF` |
| 状态胶囊 | `pill_bg` / `pill_fg` | `#EEF5FF` / `#0047D6` | `#0F204B` / `#85B8FF` |
| 语义色 | `success` / `warning` / `danger` | `#059669` / `#D97706` / `#DC2626` | `#34D399` / `#FBBF24` / `#F87171` |

其它硬约束：

- 间距 8pt 阶：`4 / 8 / 12 / 16 / 24 / 32 / 48 / 64`
- 圆角：`8`（输入控件）/ `14`（弹窗卡片）/ `20`（大容器）/ `999`（胶囊）
- 字号：12（辅助）/ 14（正文）/ 16（标题），字重 400 / 500 / 600
- 微弹窗宽度：`520 px`（secret / TOTP）、`390 px`（confirm）
- 标题行高度：`44 px`，内嵌 Tier 2 navbar 单行 lockup（`Logo + via54Lab` 单行锁定组合，不拆散、不加副标题）
- 窗口图标：使用 `mark`，不放大尺寸替代 lockup

## 三、界面结构

```
┌─ 44px header ───────────────────────────────┐
│ [lockup]              [状态胶囊]        [×] │
├─ 倒计时 rail（超时 > 0 时）─────────────────┤
├─ content ───────────────────────────────────┤
│ 标题 / 说明（note）/ 提示（prompt）          │
│ 输入区：单行掩码输入 or TOTP 六格分段输入    │
│ 辅助行：长度 / 强度 / 仅数字 / 回车提示      │
│ 命令色块（confirm 模式下展示待批准命令）     │
│ 错误区（危险色软底）                         │
├─ footer ────────────────────────────────────┤
│ 自动关闭倒计时            [取消]  [确认]     │
└─────────────────────────────────────────────┘
```

- 无系统标题栏装饰，header 可拖拽移动窗口；Windows 11 上自绘 squircle 圆角。
- 关闭按钮、Esc、取消统一映射到退出码 1；超时映射到 4。
- 状态胶囊文案：`安全输入` / `确认请求`，中文界面下与英文 `SECURE INPUT` / `CONFIRM` 对应。
- `--source` 把请求方写进 header 右上（`来源 · Claude Code`）；`confirm --command` 用 `surface_alt` 色块逐字渲染命令，避免用户在不看命令的情况下点确认。

## 四、主题解析

`resolve_theme()` 支持 `auto / light / dark`：

- Windows：读注册表 `AppsUseLightTheme`
- macOS：`defaults read -g AppleInterfaceStyle`
- Linux：读 `gsettings org.gnome.desktop.interface color-scheme`，缺失则落 light

`askpass.py check` 会输出实际生效值，例如 `brand ui : via54 Askpass 1.2.1 (dark, branded)`，
`check --json` 同时给出 `theme.preference / theme.effective`。

## 四之二、语言解析

`resolve_language()` 只认 `zh / en`，`auto` 时按固定链条取第一个命中项：

| 顺序 | 来源 | 说明 |
|---|---|---|
| 1 | `--lang zh\|en` | 调用方显式指定，最高优先级 |
| 2 | `ASKPASS_LANG` | 环境变量，按 shell / 运行时生效 |
| 3 | `LC_ALL` → `LC_MESSAGES` → `LANG` → `LANGUAGE` | POSIX 约定，首个非空且可识别者 |
| 4 | `GetUserDefaultUILanguage()` | 仅 Windows |
| 5 | `en` | 兜底，不会失败 |

`zh-CN` / `zh_TW.UTF-8` / `en-US` 等按首段归一；`LANG=C`、`POSIX`、空串视为“无意见”继续下探，不当作英文。
`PromptSurface._t()` 读该结果，界面文案（含 `来源 · ` 前缀）全部走 `_t()`，不存在硬编码中文。

`check --json` 中 `language.preference` 是传入偏好，`language.effective` 是实际生效语言；`brand.lang` 与之同步。

## 五、平台妥协（重要）

| 平台 | 后端 | 品牌化 | 说明 |
|---|---|---|---|
| Windows | `tk` | 完整 | 默认品牌面 |
| macOS | `tk`（有 tk 时） | 完整 | 无 tk 时退回 `osascript`，为系统原生外观 |
| Linux | `tk` | 完整 | 无 tk 时退回 `zenity` / `kdialog`，为系统原生外观 |
| 任意 | `tty` | 无 | 纯终端掩码输入，无 GUI 可言 |

结论：品牌视觉只在 `tk` 后端成立。`--ui classic` 可强制回到无品牌的原生 Tk 外观，用于极端兼容或对照测试。

## 六、标志与许可

`askpass_brand_assets.py` 内嵌 base64 PNG（由官方 SVG/PNG 合成，含透明通道），运行期不需要 Pillow / CairoSVG。品牌标志与品牌资源版权归 via54Lab / Devin Wei 所有，仓库 MIT 许可仅覆盖代码。

## 七、验收清单

```bash
python askpass.py check                     # 版本 / 后端 / 语言 / 主题 / brand 状态
python askpass.py secret --title "GitHub" --prompt "粘贴 token"   # 人工点一遍
python tools/shot.py --mode secret --theme light --lang zh --out out/1.png
python tools/shot.py --mode secret --theme dark  --lang zh --out out/2.png
python tools/shot.py --mode secret --theme light --lang en --out out/3.png
python tools/shot.py --mode secret --theme dark  --lang en --out out/4.png
python tools/shot.py --mode totp    --theme light --lang zh --out out/5.png
python tools/shot.py --mode confirm --theme dark  --lang en --out out/6.png   # 验证 `来源 · ` 前缀已英文化
$env:ASKPASS_THEME="light"; python tests/smoke.py   # 12 项契约回归
```

`docs/screenshots/` 为当前基线：`ui-secret-{zh,en}-{light,dark}.png` 四张覆盖语言 × 主题矩阵，
`ui-totp-light.png`、`ui-confirm-light.png` 覆盖其余模式。改动 UI 后应重新生成并逐张确认：无乱码、无截断、无重叠、Logo 完整。
