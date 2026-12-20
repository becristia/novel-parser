# novel-parser

## 项目定位

七猫免费小说（`com.kmxs.reader`）与番茄免费小说（`com.dragon.read`）离线章节提取工具：从 Android 设备读取 App 内已下载书籍的加密章节缓存，解密后解析输出 TXT / EPUB。仅限处理用户本人设备上下载的书籍，用于个人备份与阅读。

主实现为 Python 3.9+ 包 `novel_parser`，依赖 `pycryptodome`；番茄设备端保留 Java/DEX harness（`app_process` + JNI 必需），其余逻辑不再使用 Go。

## 核心目录及职责

- `novel_parser/` -- **统一 Python 包（主实现）**
  - `__main__.py` -- 统一入口 `python -m novel_parser <qimao|fanqie> ...`
  - `adb.py` -- adb 定位、设备检查、命令执行与 shell 参数引用
  - `book.py` -- TXT / EPUB 3 组装（七猫与番茄共用）
  - `cli_common.py` -- CLI 公共参数解析与 Windows / 重定向场景 UTF-8 控制台配置
  - `qimao/` -- 七猫章节解密、批量处理、设备书目/拉取与 CLI
  - `fanqie/` -- 番茄章节缓存 JSON、MMKV 密钥、gzip/XML 解析、设备端 harness 调度与 CLI
    - `harness/FanqieDecrypt.java` + `harness/decrypt.dex` -- 设备端 `app_process` harness（`decrypt.dex` 由 `scripts/build-harness.sh` 生成，作为包数据分发）
- `tests/` -- 标准库 `unittest` 测试（七猫解密/输出、番茄 XML/缓存/MMKV/harness 协议）
- `pyproject.toml` + `requirements.txt` -- Python 包元数据、console scripts 与 `pycryptodome` 依赖
- `scripts/build-harness.sh` -- 重新编译番茄设备端 harness dex（需 JDK `javac` + Android build-tools `d8`）
- `.editorconfig` -- 编辑器编码、行尾与缩进约定
- `opencode.json` -- 项目级 OpenCode 配置，通过 `"skills": ["./skills"]` 启用本仓库 skill
- `skills/novel-extract/` -- 可分发 OpenCode skill（目录名即 ID `novel-extract`）
  - `SKILL.md` -- skill 入口与操作流程（从任意工作目录通过 `<skill-dir>` 调用）
  - `scripts/novel.sh` -- 统一启动入口：优先仓库 `.venv`，否则选择 Python 3.9+，缺少依赖时尝试本地安装
  - `scripts/verify.py` -- TXT / EPUB 输出校验脚本
- `.tmp/` -- 任务临时数据（手机样本、APK、逆向产物等），不入库

## 文档指针

- `README.md` -- 用户安装、Python 环境、命令用法、skill 安装、输出校验与已知限制
- `ROADMAP.md` -- 本地进度与验证记录（不提交）
- `LICENSE` -- MIT 许可证

## 工作流导航

```bash
# 安装运行环境
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

# 七猫
.venv/bin/python -m novel_parser qimao list
.venv/bin/python -m novel_parser qimao pull '<bookId>' -o ./books
.venv/bin/python -m novel_parser qimao extract './books/<bookId>' -o './output/<书名>' --title '<书名>' --author '<作者>'

# 番茄（需 root；模拟器/userdebug 构建会自动尝试 adb root，先在 App 内下载并打开书籍）
.venv/bin/python -m novel_parser fanqie list
.venv/bin/python -m novel_parser fanqie extract '<bookId>' -o './output/<书名>' --title '<书名>'

# skill 统一入口（自动选择 .venv / Python 3.9+ 并检查 pycryptodome）
skills/novel-extract/scripts/novel.sh qimao version
skills/novel-extract/scripts/novel.sh fanqie list

# 修改 harness 源码后重编译内嵌 dex
bash scripts/build-harness.sh

# 校验任意一次 extract 的 TXT/EPUB 输出前缀
.venv/bin/python skills/novel-extract/scripts/verify.py '<输出前缀>'

# 单元测试与语法检查
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q novel_parser tests skills/novel-extract/scripts
```

- 回归基准：七猫整书 TXT 的 SHA256 应与本地回归基准一致（基准值记录于不提交的 `ROADMAP.md`）；番茄整书 extract 失败数为 0，且 TXT 与迁移前基准一致。

## 工程边界与验证入口

- 七猫格式结论基于 `com.kmxs.reader` **v8.13** 实证；番茄格式结论基于 `com.dragon.read` **v7.4.5.32** 实证；App 大版本更新后可能解密失败，需按下方方案链重新逆向定位。
- 验证方式：整书 extract 失败数为 0；EPUB 全部 XML 良构且 mimetype 为首个 STORED 条目；章节顺序与正文标题编号单调一致；番茄每章 `paragraphs_num` 与正文 XML `<p>` 元素总数一致（含空占位与图片段）。
- 单元测试入口：`.venv/bin/python -m unittest discover -s tests -v`；语法检查：`.venv/bin/python -m compileall -q novel_parser tests skills/novel-extract/scripts`。
- 项目红线：不做绕过 VIP 付费内容、大规模分发或联网爬取功能。
- **adb 分发合规结论（2026-12）**：不捆绑 Google 预编译 platform-tools（SDK License §3.4 禁止再分发 SDK 任何部分；§3.5 开源例外不适用于官方二进制）；工具采用「检测 adb → 缺失时给出 dl.google.com 官方直链与安装指引」模式（先例：Homebrew cask android-platform-tools）。
- Python 依赖仅使用标准库与 `pycryptodome`；不新增测试框架或运行时依赖，除非有明确必要并说明理由。

## 解密方案（2026-12 逆向结论）

### 七猫（`com.kmxs.reader` v8.13）

章节文件 = `Base64( [16 字节 ASCII IV] + AES-128-CBC 密文(PKCS7) )`，密钥为 ASCII 字符串 `242ccb8230d709e1`。

密钥装配链（证据保存在 `.tmp/` 分析产物中，可复现）：

1. `libcommon-encryption.so` 的 `AKeyGenerator::init()` 把内嵌 SegmentE 数据 `242ccb82` 与立即数 `d709e1`、`30` 拼成 16 字符串存入对象 +0x91；
2. native `Security.decryptV2(null, bytes)` → `AKeyGenerator::decode()` 通过 JNI 回调 Java 层 `com.km.encryption.aes.AESManager.decrypt(byte[], String)`；
3. `AESManager.decrypt([B,String)`：`Base64.decode` → 前 16 字节作 IV → `AES/CBC/PKCS5Padding` 解密，密钥为入参字符串原始字节。

已排除的干扰项：Kotlin `qmsdk/inhousesdk AESUtil`（旧密钥 `130eaec8204bcbce`，对现有文件无效）；Dart/loktar 层不涉及章节加解密。

### 番茄（`com.dragon.read` v7.4.5.32）

- 章节缓存：`/data/data/com.dragon.read/files/0/prefix_public_<bookId>/` 下的非目录文件，Java 序列化前缀后为 JSON（从 `{"book_id"` 开始），字段含 `name/content/key_version/paragraphs_num`；非章节缓存文件（不含 `content_md5`）忽略。
- 密钥：`/data/data/com.dragon.read/files/mmkv/prefix_public_crypt_key_kv_0`，8 字节头后为 `[keyLen][key][valLen][value]` 条目序列（同 key 后写覆盖先写）。按章节 `key_version` 取 `key_v2_<key_version>_<meta>` 最新值并去掉值首字符 `@`；`meta` 优先用 native `CryptManager.getMaxMetaKeyVersion()`，缺失时回退到不超过该值的最大 meta。
- 解密：设备端 `app_process` 以 `CLASSPATH=<dex>:<已安装 base.apk>` 运行 `novel_parser/fanqie/harness/FanqieDecrypt.java` 编译出的 dex，加载 APK 同目录 `lib/<abi>/libdragon_crypt.so` 后反射调用 `com.dragon.read.crypt.CryptManager.decrypt(String,String,int)`；不需要 Frida，无需推送 APK。
- 正文：解密返回 gzip 压缩 XML，`<h1><blk>` 为标题，`<p><blk>` 为正文段落；`paragraphs_num` 统计全部 `<p>`（含空占位 `<p></p>` 与只含 `<img>` 的图片段），TXT/EPUB 跳过这两类无文本段落。已实证 `<header><article>` 与 `<?xml?><html><body>` 两种外层结构。
- 设备端 harness 无法用 Python 替代；修改 Java 源码后必须运行 `bash scripts/build-harness.sh` 更新 `novel_parser/fanqie/harness/decrypt.dex`。
- 实测仅覆盖 arm64-v8a 模拟器（Android 16 / API 36）；x86/x86_64 仅做目录映射，未实机验证。
