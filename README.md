# novel-parser

从 Android 设备提取七猫免费小说（`com.kmxs.reader`）与番茄免费小说（`com.dragon.read`）已下载的离线章节，解密并输出 TXT / EPUB 的命令行工具。

> **仅限个人备份**：本项目只处理你本人设备上已下载的书籍。不提供 VIP 付费内容绕过、联网爬取、批量分发或其他侵犯版权的能力。使用前请确认符合 App 服务条款与当地法律。

## 功能

- **统一 Python 实现**：七猫与番茄共用 `novel_parser` 包，CLI、缓存解析、MMKV 密钥处理、adb 调度、TXT / EPUB 组装和校验全部为 Python 代码
- **七猫免费小说**：`qimao-extract` 支持 `list` / `pull` / `extract`
- **番茄免费小说**：`fanqie-extract` 支持 `list` / `extract`，自动处理 root 检查、章节缓存、MMKV 密钥、设备端 native 解密与临时文件清理
- **输出格式**：TXT 与 EPUB 3（无外部 CSS），EPUB 内 XML 全部良构且 `mimetype` 为首个 STORED 条目
- **设备端 harness**：番茄所需的 `FanqieDecrypt` 仍为 Java/DEX，随包分发并通过 `app_process` 调用；无需 Frida 或手动推送 APK
- **输出校验**：附带 `verify.py` 校验 TXT / EPUB 一致性，并提供 OpenCode skill 入口
- **运行依赖**：Python 3.9+ 与 `pycryptodome`；adb 使用系统已安装的 Android Platform-Tools

## 支持状态

| App | 包名 | 实测版本 | 命令 | 设备要求 |
| --- | --- | --- | --- | --- |
| 七猫免费小说 | `com.kmxs.reader` | v8.13 | `list` `pull` `extract` | 开启 USB 调试并可经 adb 读取 App 外部存储目录 |
| 番茄免费小说 | `com.dragon.read` | v7.4.5.32 | `list` `extract` | `adb shell` 需 root；已安装 App 并下载、打开过目标书籍 |

App 升级后加密方式可能变化；若解密失败，请参考 [AGENTS.md](AGENTS.md) 中的技术结论重新逆向确认。

## 快速开始

### 环境要求

- Python 3.9 或更高版本
- [pycryptodome](https://pypi.org/project/pycryptodome/)（通过 `requirements.txt` 或 `pyproject.toml` 安装）
- [Android Platform-Tools](https://developer.android.com/tools/releases/platform-tools) 中的 `adb`，并加入 `PATH`
- 一台已开启 USB 调试并授权的 Android 设备；番茄需要 root（模拟器 / userdebug 构建会自动尝试 `adb root`）
- OpenCode（可选；仓库内已配置 `opencode.json`，安装 skill 后可通过 `@novel-extract` 调用）

> 本项目不捆绑 adb。缺少 `adb` 时，工具会输出官方下载地址与安装指引。

### 安装

```bash
git clone https://github.com/becristia/novel-parser.git
cd novel-parser
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Windows PowerShell 对应命令：

```powershell
py -3 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

也可以安装为本地 Python 包，获得 `qimao-extract` 与 `fanqie-extract` 两个命令：

```bash
.venv/bin/pip install -e .
.venv/bin/qimao-extract version
.venv/bin/fanqie-extract version
```

### 七猫

```bash
.venv/bin/python -m novel_parser qimao list
.venv/bin/python -m novel_parser qimao pull '<bookId>' -o ./books
.venv/bin/python -m novel_parser qimao extract './books/<bookId>' \
  -o './output/<书名>' --title '<书名>' --author '<作者>'
```

### 番茄

```bash
.venv/bin/python -m novel_parser fanqie list
.venv/bin/python -m novel_parser fanqie extract '<bookId>' \
  -o './output/<书名>' --title '<书名>'
```

番茄工具内部会自动完成：检查 root、拉取章节缓存、读取 MMKV 中最新 `key_v2` 密钥、定位已安装 APK 与 `libdragon_crypt.so`、推送内嵌 `FanqieDecrypt` dex 并通过 `app_process` 调用 native `CryptManager.decrypt`、解析 gzip/XML 并校验章节数据，最后清理设备与本地临时目录。

### 校验输出

```bash
.venv/bin/python skills/novel-extract/scripts/verify.py './output/<书名>'
```

校验脚本会检查：EPUB 首个条目为 STORED 的 `mimetype`、全部 XML 良构、TXT 与 EPUB 的章节数、标题和段落逐章一致（章节标题为纯阿拉伯数字编号时同时检查单调递增）。脚本只读，不修改输出。

## 命令说明

统一入口为 `python -m novel_parser <qimao|fanqie> ...`；安装本地包后也可以直接使用 `qimao-extract` / `fanqie-extract`。所有命令都支持把 `--output`、`--title`、`--author`、`--package` 放在位置参数前后。

### 输出与退出码

`-o` / `--output` 指输出文件前缀（生成 `<前缀>.txt` 与 `<前缀>.epub`），目标目录需已存在。建议始终显式传入 `--title`：

- TXT 仅在提供 `--title` 或 `--author` 时写入书名/作者头部
- EPUB 未提供 `--title` 时，七猫回退为输入目录名，番茄回退为缓存中的书名

| 退出码 | 含义 |
| --- | --- |
| `0` | 全部章节成功 |
| `1` | 整体失败（参数错误、设备/缓存不可用等），通常未生成输出 |
| `2` | 部分章节失败，成功章节已输出，失败列表打印在 stderr |

### 七猫 `qimao-extract`

```text
qimao-extract list [--package <包名>]
qimao-extract pull <bookId> -o <目录> [--package <包名>]
qimao-extract extract <章节目录> -o <输出前缀> [--title 书名] [--author 作者]
```

- `list`：列出设备上的离线书籍 ID 与章节数
- `pull`：将设备上的加密章节文件拉取到 `<目录>/<bookId>/`
- `extract`：在本地解密章节文件并生成 TXT / EPUB
- 默认包名：`com.kmxs.reader`

### 番茄 `fanqie-extract`

```text
fanqie-extract list [--package <包名>]
fanqie-extract extract <bookId> -o <输出前缀> [--title 书名] [--author 作者]
```

- `list`：列出设备上已下载且含章节缓存的书籍（显示 BOOK_ID、章节数、书名）
- `extract`：一键从设备读取缓存并解密，直接输出 TXT / EPUB
- 默认包名：`com.dragon.read`

## 参与贡献

欢迎提交 Issue 和 Pull Request。提交前请确保不附带真实书籍正文、设备密钥或完整 APK/缓存文件。

- Bug 反馈与功能建议请使用对应的 Issue 模板，并务必脱敏，不要附带真实书籍正文、设备密钥或完整 APK/缓存文件。
- 安全漏洞请通过 GitHub Security Advisories 私下报告，不要直接创建公开 Issue。

## 目录结构

```text
.
├── .editorconfig             # 编辑器编码、行尾与缩进约定
├── .gitattributes
├── .gitignore
├── AGENTS.md                 # 项目规范与技术结论
├── LICENSE
├── README.md
├── novel_parser/             # 统一 Python 包
│   ├── __main__.py           # python -m novel_parser <qimao|fanqie>
│   ├── adb.py                # adb 定位、设备检查与命令执行
│   ├── book.py               # TXT / EPUB 组装（两个工具共用）
│   ├── cli_common.py         # CLI 参数解析与 UTF-8 控制台
│   ├── qimao/                # 七猫章节解密、书目、CLI
│   └── fanqie/               # 番茄缓存、MMKV、harness、XML、CLI
│       └── harness/          # FanqieDecrypt.java + decrypt.dex
├── opencode.json             # OpenCode 配置：启用 ./skills 目录
├── pyproject.toml            # Python 包与 console scripts
├── requirements.txt          # pycryptodome
├── scripts/
│   └── build-harness.sh      # 编译番茄设备端 harness dex
├── skills/
│   └── novel-extract/        # 可分发 OpenCode skill（ID: novel-extract）
│       ├── SKILL.md          # skill 入口与操作流程
│       └── scripts/
│           ├── novel.sh      # 统一 Python 启动入口
│           └── verify.py     # TXT / EPUB 输出校验脚本
└── tests/                    # unittest 单元测试
```

## 开发

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q novel_parser tests skills/novel-extract/scripts
bash -n skills/novel-extract/scripts/novel.sh scripts/build-harness.sh
```

修改番茄 harness 源码（`novel_parser/fanqie/harness/FanqieDecrypt.java`）后，需要重新生成随包分发的 dex：

```bash
bash scripts/build-harness.sh
```

该脚本需要 JDK `javac` 与 Android SDK build-tools 中的 `d8`。

### 回归要求

- 七猫：整书 TXT 的 SHA256 应与本地回归基准一致
- 番茄：整书 `extract` 退出码 0、失败数为 0，并通过 `skills/novel-extract/scripts/verify.py` 校验

更详细的格式分析、逆向结论与已知限制见 [AGENTS.md](AGENTS.md)。

## OpenCode Skill

Skill 位于 [skills/novel-extract/](skills/novel-extract/)，目录名即 OpenCode 中的 skill ID `novel-extract`，入口为 [skills/novel-extract/SKILL.md](skills/novel-extract/SKILL.md)。流程涵盖设备检查、root 处理、提取命令、输出校验和故障排查。

仓库根目录的 [opencode.json](opencode.json) 通过 `"skills": ["./skills"]` 启用该 skill；在仓库根目录使用 OpenCode 时可直接 `@novel-extract`。

### 安装

skill 通过 `skills/novel-extract/scripts/novel.sh` 调用同仓库的 Python 包，不能只拷贝单个 `novel-extract/` 目录。推荐先克隆完整仓库，再把 skill 目录链接到 OpenCode 的 skills 目录。

全局安装（所有项目可用）：

```bash
git clone https://github.com/becristia/novel-parser.git ~/novel-parser
mkdir -p ~/.config/opencode/skills
ln -s ~/novel-parser/skills/novel-extract ~/.config/opencode/skills/novel-extract
```

仅安装到某个项目：

```bash
mkdir -p <项目目录>/.opencode/skills
ln -s ~/novel-parser/skills/novel-extract <项目目录>/.opencode/skills/novel-extract
```

也可以在任意 `opencode.jsonc` 中直接添加 `"skills": ["~/novel-parser/skills"]`，无需软链接。Windows 请使用目录联接或在配置中填写绝对路径。

安装后在 OpenCode 中通过 `@novel-extract` 调用。`novel.sh` 会优先使用仓库 `.venv`，否则选择 Python 3.9+；缺少 `pycryptodome` 时会尝试在仓库内创建 `.venv` 并安装 `requirements.txt`（需要网络），失败时输出手动安装命令。

## 已知限制

- 仅在 `com.kmxs.reader` v8.13 与 `com.dragon.read` v7.4.5.32 上实测；其他版本可能失效
- 番茄依赖设备端 native 解密，尚未实现纯离线 AES 解密
- 统一 Python 后不再提供 Go 单二进制；运行需要 Python 3.9+ 与 `pycryptodome`
- TXT / EPUB 仅输出文字；番茄的空占位 `<p>` 与图片段落不写入
- 七猫部分源数据本身缺少标题行或存在编号异常，工具按位置编号回退命名
- Windows 仅做 Python 语法与 CI 检查，未在 Windows 真机上完整验证

## 许可证

[MIT](LICENSE)
