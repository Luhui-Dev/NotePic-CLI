<p align="center">
  <img src="assets/brand/icon-brand-128.png" width="84" height="84" alt="NotePic">
</p>
<h1 align="center">NotePic CLI</h1>
<p align="center">
  将 Markdown、MDX 和 HTML 文档中的图片上传到任意 S3 兼容存储。<br>
  先离线预览链接，再生成可供发布的文档副本。
</p>
<p align="center">
  <a href="#快速开始"><img src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&amp;logoColor=white" alt="Python 3.9+"></a>
  <a href="#存储配置"><img src="https://img.shields.io/badge/S3-SigV4-852435" alt="S3 签名版本 4"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-26734D" alt="MIT 许可证"></a>
</p>
<p align="center">
  <a href="README.md" lang="en">English</a> · <strong>简体中文</strong>
</p>
<p align="center">
  <a href="#快速开始">快速开始</a> ·
  <a href="#存储配置">存储配置</a> ·
  <a href="#命令参考">命令参考</a> ·
  <a href="#图片处理">图片处理</a> ·
  <a href="https://github.com/Luhui-Dev/NotePic-CLI/releases">版本下载</a>
</p>

## 文档会发生什么变化

执行 `notepic up article.md --env-file .env` 后，NotePic 会上传本地图片，在原文旁生成 **`article.oss.md`**。以下示例展示了配置 CDN 后，副本中的图片链接如何变化。

```diff
-![路线图](./images/trail.png)
+![路线图](https://cdn.example.org/markdown/9a2246c6725047e11aae63e9.png)
```

- **保留原稿。** 默认保留源文档和本地图片。需要直接修改原文时，加上 `--in-place`。
- **复用已上传的图片。** 压缩能减小文件时才采用压缩结果，再按内容哈希查找存储桶里已有的对象，避免重复上传。
- **识别部分失败。** 上传失败的图片保留原链接，成功的仍会更新。构建脚本可以通过退出码 `1` 中止发布。

在 Obsidian 里写作？可直接使用 [NotePic 插件](https://github.com/Luhui-Dev/NotePic-Obsidian) 管理笔记中的图片。

## 快速开始

### 1. 安装并选择帮助语言

请使用 Python 3.9 或更高版本。建议在虚拟环境中执行以下命令，从源码安装。

```bash
git clone https://github.com/Luhui-Dev/NotePic-CLI.git
cd NotePic-CLI
python -m pip install .
notepic --version
```

也可以从 [GitHub Releases](https://github.com/Luhui-Dev/NotePic-CLI/releases) 下载 wheel 安装包，把 `python -m pip install --upgrade <path-to-wheel>` 中的占位符替换为本地文件路径后执行。

帮助语言默认跟随系统。如需固定为简体中文，请先执行 `notepic config set language zh-CN`。更多选项见[帮助语言](#帮助语言)。

```bash
notepic help
notepic help up
```

### 2. 无需密钥，先离线预览

想立即体验，可以在仓库根目录直接运行下面的命令，预览本页 Logo 的链接变化。无需修改模板或填写密钥。

```bash
notepic up README.zh-CN.md --env-file .env.example --dry-run
```

处理自己的文档时，在文档所在目录创建 `.env`。可以参考[配置模板](.env.example)，也可以从下面的示例开始。按实际情况填写[服务商](#存储配置)、地域和桶名。将示例 CDN 地址换成存储桶对应的公开访问地址，或删除这一行以使用存储服务的对象地址。

```dotenv
NOTEPIC_STORAGE_BACKEND=s3
S3_PROVIDER=aws
S3_REGION=us-east-1
S3_BUCKET=your-bucket-name
S3_PREFIX=markdown
S3_PUBLIC_BASE_URL=https://cdn.example.org
```

在 `.env` 所在目录运行以下命令，把 `article.md` 换成自己的文档。

```bash
notepic up article.md --env-file .env --dry-run
```

预览会读取本地图片，将改写后的文档输出到终端。全程不联网、不写文件，生成的链接暂时可能无法访问。即使指定了 `--process-remote`，预览时也会保留外链。

### 3. 测试连接并上传

在 `.env` 中补充密钥。请勿将这个文件提交到 Git。使用临时凭据时，还需要填写 `S3_SESSION_TOKEN`。

```dotenv
S3_ACCESS_KEY_ID=your-access-key-id
S3_ACCESS_KEY_SECRET=your-access-key-secret
```

连接测试是可选步骤，会在配置的前缀下**写入一个 1 字节的临时对象**，检查后尝试删除。测试需要删除权限，普通上传只需检查和写入对象。

```bash
notepic test --env-file .env
notepic upload article.md --env-file .env
```

打开 `article.oss.md`，用读者的访问权限检查图片链接。连接测试只验证存储接口，上传成功也不会自动公开私有图片。

## 存储配置

新配置推荐使用 `NOTEPIC_STORAGE_BACKEND=s3`。NotePic 使用 AWS Signature Version 4 签名，内置六家服务商预设，支持自定义 S3 兼容接口。

| 服务 | `S3_PROVIDER` | 地域示例 | 寻址方式 | 接口地址或必填项 |
| --- | --- | --- | --- | --- |
| Amazon S3 | `aws`（默认） | `us-east-1` | virtual | `s3.{region}.amazonaws.com`，中国区域追加 `.cn` |
| 阿里云 OSS | `aliyun` | `cn-hangzhou` | 仅 virtual | `s3.oss-{region}.aliyuncs.com` |
| 腾讯云 COS | `tencent` | `ap-guangzhou` | virtual | `cos.{region}.myqcloud.com`，桶名需包含 APPID |
| Cloudflare R2 | `cloudflare` | `auto`（默认） | path | 必填 `S3_ENDPOINT=https://<account-id>.r2.cloudflarestorage.com` 和 `S3_PUBLIC_BASE_URL` |
| 火山引擎 TOS | `volcengine` | `cn-beijing` | virtual | `tos-s3-{region}.volces.com` |
| Backblaze B2 | `backblaze` | `us-west-004` | path | `s3.{region}.backblazeb2.com` |
| 自定义 S3 | `custom` | 按服务商填写 | 手动指定 | 必填 `S3_ENDPOINT` 和 `S3_ADDRESSING` |

### 自定义接口与 CDN

使用自定义存储时，保留快速开始里的后端、地域、桶名和密钥，按下面的示例替换服务商和地址设置。

```dotenv
S3_PROVIDER=custom
S3_ENDPOINT=https://storage.example.org/gateway
S3_ADDRESSING=path
S3_PUBLIC_BASE_URL=https://cdn.example.org/images
```

- `S3_ENDPOINT` 是签名请求使用的 API 地址，可覆盖预设、包含网关路径。请省略桶名和对象前缀。未指定协议时默认使用 HTTPS。
- `S3_ADDRESSING=virtual` 将桶名放在主机名前，`path` 将桶名放在网关路径后。使用 IP 地址时请选择 `path`。
- `S3_PREFIX` 是可选的对象前缀。直接填写原文，NotePic 会在生成 URL 时编码中文、空格等字符。
- `S3_PUBLIC_BASE_URL` 决定文档中的链接地址。以上面的配置为例，若 `S3_PREFIX=markdown`，图片链接将以 `https://cdn.example.org/images/markdown/` 开头。

### 权限与常见问题

为 NotePic 创建专用密钥，把权限限定在目标桶和前缀。CI 环境请通过平台的密钥管理功能注入凭据。**已有环境变量优先于配置文件**。使用文件时需显式传入 `--env-file`。

| 现象 | 排查方法 |
| --- | --- |
| 上传前返回 `403` | NotePic 先用 `HEAD` 检查对象，只有返回 `404` 才会上传。请检查对象读取权限，以及区分对象是否存在所需的桶列举权限。 |
| 出现重定向或签名错误 | 核对服务商的接口地址、签名地域和寻址方式。 |
| 临时对象清理失败 | 按错误信息中的对象名手动删除 `.notepic-probe-*`，再次测试前检查删除权限。 |
| 上传成功但图片无法访问 | 核对公开访问地址、CDN 路径，以及读者对该对象的访问权限。 |

<details>
<summary>兼容旧版阿里云 OSS 原生接口配置</summary>

未指定后端时，已有的 `OSS_*` 配置仍可使用。也可以显式设置 `NOTEPIC_STORAGE_BACKEND=aliyun`。预览需要 `OSS_ENDPOINT` 和 `OSS_BUCKET`，上传时还需填写 `OSS_ACCESS_KEY_ID` 和 `OSS_ACCESS_KEY_SECRET`。可选项为 `OSS_PREFIX` 和 `OSS_CUSTOM_DOMAIN`。

新接入阿里云时，建议保留 `NOTEPIC_STORAGE_BACKEND=s3`，选择 `S3_PROVIDER=aliyun`。

</details>

## 命令参考

| 操作 | 命令 | 简写 |
| --- | --- | --- |
| 上传图片并更新链接 | `notepic upload article.md` | `notepic up article.md` 或 `notepic u article.md` |
| 测试存储连接 | `notepic test-connection` | `notepic test` |
| 查看全局帮助 | `notepic help` | `notepic` 或 `notepic -h` |
| 查看命令帮助 | `notepic help upload` | `notepic up -h` |
| 查看语言选项 | `notepic help config` | `notepic config -h` |
| 查看应用和协议版本 | `notepic --version` | `notepic -V` |

帮助支持简写，如 `notepic help test`，查看时无需连接存储。通用选项可以放在上传或测试命令前后。使用 `--env-file PATH` 加载配置，`--backend s3` 或 `--backend aliyun` 临时切换后端，`-Q` 或 `--quiet` 隐藏进度信息。

### 上传选项

| 选项 | 作用 |
| --- | --- |
| `--dry-run` | 离线预览本地图片链接。 |
| `-o PATH`、`--output PATH` | 写入指定文件，目标目录需已存在。 |
| `-i`、`--in-place` | 直接改写原文档。 |
| `--stdout` | **实际上传**，将改写后的文档写到标准输出，进度信息写到标准错误。 |
| `-q N`、`--quality N` | 设置 JPEG、WebP 和 PNG 的压缩质量，范围 1–100，默认 85。 |
| `--no-compress` | 上传原始图片数据。 |
| `--process-remote` | 同时下载外链图片并上传到目标桶。 |
| `--obsidian-vault PATH` | 指定 Obsidian 库根目录以查找附件。默认向上查找包含 `.obsidian/` 的目录。 |
| `--no-obsidian` | 关闭 Obsidian 图片嵌入语法解析。 |

在构建脚本中，请将结果重定向到**另一个文件**，检查退出码后再发布。重定向到输入文件会在 NotePic 启动前清空原文。`--stdout` 不能与 `--dry-run`、`--output` 或 `--in-place` 同用。

```bash
notepic up article.md --env-file .env --stdout > published.md
```

### 帮助语言

| 选择 | 命令 |
| --- | --- |
| 查看当前设置和识别结果 | `notepic config get language` |
| 固定为简体中文 | `notepic config set language zh-CN` |
| 固定为英文 | `notepic config set language en` |
| 跟随系统（默认） | `notepic config set language system` |

该设置只影响帮助内容，命令、参数名、上传日志和错误信息保持原样。偏好保存在 `~/.config/notepic/config.json`。若 `XDG_CONFIG_HOME` 为绝对路径，则保存到 `$XDG_CONFIG_HOME/notepic/config.json`。

`system` 模式每次运行都会依次检查 `LC_ALL`、`LC_MESSAGES`、`LANGUAGE` 和 `LANG`，跳过 `C`、`C.UTF-8`、`POSIX` 等没有明确语言偏好的值。若仍无法确定，再读取操作系统语言。简体中文环境显示中文，其他或无法识别的环境回退到英文。`config get language` 会显示实际使用的语言，检测结果不会写入偏好设置。

## 图片处理

NotePic 支持 UTF-8 编码的 `.md`、`.markdown`、`.mdx`、`.html` 和 `.htm` 文件。

| 语法 | 示例 |
| --- | --- |
| Markdown | `![路线图](./map.png "路线")`、`![路线图](<trail map.png>)` |
| 图片引用定义 | `[cover]: ./cover.jpg` |
| HTML 和 MDX | `<img src="./map.png" />` |
| Obsidian 嵌入 | `![[map.png]]`、`![[map.png\|路线图\|400x200]]` |

支持的本地图片扩展名包括 `png`、`jpg`、`jpeg`、`gif`、`webp`、`svg`、`avif`、`bmp`、`tif`、`tiff` 和 `ico`。

- **跳过的内容。** 保留围栏代码块、行内代码、HTML 注释、`script`、`style`、`pre`、`code` 区域，以及 `src={variable}` 等 JSX 表达式和 `data-src` 等属性。非图片嵌入、锚点、`data:`、`mailto:` 链接，以及已在目标桶或自定义域名下的图片也会跳过。
- **压缩。** JPEG 和 WebP 重新编码后取较小的版本。PNG 质量为 100 时无损优化，低于 100 时尝试量化为 256 色。GIF、SVG 和动画图片保持原样。
- **去重。** 对象名由待上传数据的 SHA-256 哈希前 24 位十六进制字符和扩展名组成。改变压缩设置可能会改变对象名。

### 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 成功，所有图片均无处理错误。 |
| `1` | 输入、配置、连接错误，或至少一张图片处理失败。可能已生成部分结果。 |
| `2` | 参数错误或文档类型不支持。 |

## 本地开发

在克隆的仓库目录中以可编辑模式安装，然后运行离线测试。

```bash
python -m pip install -e .
python -m notepic_oss help upload
python -m unittest discover -s tests
```

### 从 1.x 迁移

Python 包名仍为 `notepic-oss`。从 2.0 起，安装后的终端命令统一为 `notepic`，请同步更新脚本和 CI 配置。

| 旧用法 | 新用法 |
| --- | --- |
| `notepic-oss article.md -i` | `notepic upload article.md -i` |
| `md-oss article.md --dry-run` | 用 `notepic up article.md --dry-run` 预览，上传并输出请改用 `--stdout` |
| `notepic-oss --test-connection` | `notepic test` |

[MIT 许可证](LICENSE) · [Luhui Dev](https://luhuidev.com) · [反馈问题](https://github.com/Luhui-Dev/NotePic-CLI/issues)
