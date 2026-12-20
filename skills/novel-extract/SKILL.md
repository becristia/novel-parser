---
name: Novel Extract
description: 当用户要提取、备份或导出 Android 设备/模拟器上的七猫（com.kmxs.reader）或番茄（com.dragon.read）离线小说为 TXT/EPUB，或排查 qimao-extract / fanqie-extract 的 adb、root、Python 依赖、拉取、解密与输出校验问题时使用。
---

# Novel Extract

把用户本人 Android 设备上已下载的七猫/番茄书籍提取为 TXT 和 EPUB，并完成输出校验。

本 skill 位于仓库的 `skills/novel-extract/` 目录；以下用 `<skill-dir>` 表示本目录的绝对路径（`SKILL.md` 所在目录）。统一通过 `<skill-dir>/scripts/novel.sh` 调用 Python 工具，脚本会自动定位仓库 `.venv` 或 Python 3.9+，并检查 `pycryptodome`，兼容符号链接安装。项目规则与格式细节以仓库根目录的 `AGENTS.md` 为准。

## 边界

- 仅处理用户本人设备上下载的书籍，用于个人备份与阅读；不绕过 VIP 付费内容，不做联网爬取或大规模分发。
- 番茄必须具有 adb root；不绕过 root 检查，不直接修改设备上的 App 数据或密钥文件。
- 不覆盖用户已有输出文件；目标前缀已存在时先询问。最终只汇报关键结果、输出路径和失败项。

## 1. 选择工具

| App | 包名 | 工具 | 设备数据位置 |
| --- | --- | --- | --- |
| 七猫免费小说 | `com.kmxs.reader` | `qimao-extract` | `/sdcard/Android/data/<包名>/files/KmxsReader/books`（adb 拉取后本地解密） |
| 番茄免费小说 | `com.dragon.read` | `fanqie-extract` | `/data/data/<包名>/files/0/prefix_public_<bookId>/` 与 MMKV 密钥（需 root；工具自动处理） |

用户未说明 App 时，先看包名/书名或询问，不要猜测。

## 2. 准备 Python 环境

用统一入口检查工具是否可用：

```bash
<skill-dir>/scripts/novel.sh qimao version
<skill-dir>/scripts/novel.sh fanqie version
```

`novel.sh` 的启动顺序：

1. 优先使用仓库根目录的 `.venv`（Windows 为 `.venv/Scripts/python.exe`）；
2. 否则选择 PATH 中的 Python 3.9+；
3. 检查 `pycryptodome`；缺失时尝试在仓库内创建 `.venv` 并执行 `pip install -r requirements.txt`（需要网络），失败会输出手动命令。

手动准备环境：

```bash
cd <仓库根目录>
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

不需要 Go 或编译步骤。仅开发时修改了 `novel_parser/fanqie/harness/FanqieDecrypt.java` 后，才需要重新编译随包分发的 dex：

```bash
bash scripts/build-harness.sh
```

## 3. 检查设备与权限

```bash
adb devices
adb start-server && adb wait-for-device
```

- 必须恰好有一台状态为 `device` 的设备；`unauthorized` 时请用户在手机上确认「允许 USB 调试」。
- 不要捆绑或下载第三方 adb 二进制；缺少 adb 时按工具提示引导用户安装官方 Android Platform-Tools。
- 番茄：工具会自动检查 `adb shell id -u`，模拟器/userdebug 构建会尝试 `adb root`；仍失败则说明需要已 root 的调试设备，不要改用绕过方案。

## 4. 列出书籍

```bash
<skill-dir>/scripts/novel.sh qimao list
<skill-dir>/scripts/novel.sh fanqie list
```

记录目标 `BOOK_ID` 与章节数。`fanqie-extract list` 同时会验证 root 与 `com.dragon.read` 数据目录。

## 5. 提取并生成 TXT / EPUB

`-o` 是**输出前缀**而不是目录，最终生成 `<前缀>.txt` 与 `<前缀>.epub`；前缀所在目录需已存在。建议始终显式传 `--title`（有作者时传 `--author`），否则 TXT 不写书名头部，七猫 EPUB 的书名会回退为输入目录名。

### 七猫

```bash
<skill-dir>/scripts/novel.sh qimao pull '<bookId>' -o ./books
<skill-dir>/scripts/novel.sh qimao extract './books/<bookId>' -o './output/<书名>' --title '<书名>' --author '<作者>'
```

### 番茄

前提：设备已安装 `com.dragon.read`，用户已在 App 内下载并打开过该书。

```bash
<skill-dir>/scripts/novel.sh fanqie extract '<bookId>' -o './output/<书名>' --title '<书名>' --author '<作者>'
```

工具内部自动完成：拉取章节缓存 → 解析 MMKV 中对应 `key_version` 的最新 `key_v2` 密钥（去掉 `@`）→ 推送 `FanqieDecrypt` dex 到 `/data/local/tmp` 临时目录 → `app_process` 调 `libdragon_crypt.so` 的 `CryptManager.decrypt` → gzip/XML 解析校验 → 输出 TXT/EPUB → 清理设备与本地临时目录。不要手动复制密钥或运行 Frida。

### 退出码

| 退出码 | 含义 | 处理 |
| --- | --- | --- |
| `0` | 全部章节成功 | 进入校验 |
| `2` | 部分章节失败，成功章节已写出 | 报告 stderr 中的失败章节；进入校验并说明不完整 |
| `1` | 整体失败，未写出输出 | 读取 stderr 定位原因，见下方排查 |

## 6. 校验输出

```bash
python3 <skill-dir>/scripts/verify.py '<输出前缀>'
```

校验内容：EPUB 首个条目为 STORED 的 `mimetype`、全部 `.xml/.opf/.xhtml` 良构、TXT 与 EPUB 的章节数/标题/段落逐章一致；全部章节标题为纯阿拉伯数字编号时检查单调递增。脚本只读检查，不修改输出文件。

额外核对：

- 无失败（退出码 0）时，TXT 章节数与 `list` 的章节数一致；番茄可抽查章标题编号连续。
- 七猫源数据本身存在部分章节无标题行或标题编号异常（见 `ROADMAP.md`），这属于数据现状，不据此判定解析失败。
- 校验失败或退出码非 0 时，不要宣称提取成功；保留输出并报告具体错误。

## 7. 常见问题排查

| 现象 | 处理 |
| --- | --- |
| 未找到 Python 3.9+ / pycryptodome | 按 `novel.sh` 提示手动创建仓库 `.venv` 并安装 `requirements.txt`；检查网络与 `python3 -m venv` 是否可用 |
| 未找到 adb | 按安装指引安装官方 Platform-Tools 并加入 PATH；项目不捆绑 adb |
| 设备 unauthorized / 无设备 / 多台设备 | 让用户在手机上确认 USB 调试授权；保持只连接一台设备后再试 |
| 番茄提示需要 root | 使用已 root 的模拟器或调试设备；`adb root` 仅对 userdebug/eng 构建有效 |
| 番茄提示未找到应用/离线缓存目录 | 确认已安装 `com.dragon.read`，并在 App 内下载且打开该书；再跑 `list` |
| 番茄 key/解密失败 | 在设备上打开番茄 App 同步密钥后重试；仍失败则可能是 App 版本变化（实证版本 v7.4.5.32），需要按仓库根目录 `AGENTS.md` 重新逆向定位，不要伪造密钥或绕过付费 |
| 七猫/番茄部分章节失败（退出码 2） | 列出失败章节与原因；保留已生成文件并标明失败数，系统性问题检查设备连接与 App 版本 |
| 校验失败 | 查看 `verify.py` stderr 的具体章节/XML 错误；确认输出前缀未被同名旧文件干扰 |

## 8. 修改项目代码时

- 遵循仓库根目录的 `AGENTS.md` 与 `ROADMAP.md`；改动后运行：

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q novel_parser tests skills/novel-extract/scripts
bash -n skills/novel-extract/scripts/novel.sh scripts/build-harness.sh
```

- 七猫回归基准：整书 TXT 的 SHA256 应与本地回归基准一致（基准值记录于不提交的 `ROADMAP.md`）。
- 番茄回归：整书 extract 退出码 0、失败数 0，并用 `<skill-dir>/scripts/verify.py` 校验；修改 harness 后运行 `bash scripts/build-harness.sh` 并重新做一次整书提取。
