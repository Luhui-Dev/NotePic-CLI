<p align="center">
  <img src="assets/brand/icon-brand-128.png" width="84" height="84" alt="NotePic">
</p>
<h1 align="center">NotePic CLI</h1>
<p align="center">
  Upload images from Markdown, MDX, and HTML to any S3-compatible storage service.<br>
  Preview links offline. Save a copy with the new URLs.
</p>
<p align="center">
  <a href="#quick-start"><img src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&amp;logoColor=white" alt="Python 3.9+"></a>
  <a href="#storage"><img src="https://img.shields.io/badge/S3-SigV4-852435" alt="S3 Signature Version 4"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-26734D" alt="MIT license"></a>
</p>
<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md" lang="zh-CN">简体中文</a>
</p>
<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#storage">Storage</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#image-handling">Image handling</a> ·
  <a href="https://github.com/Luhui-Dev/NotePic-CLI/releases">Releases</a>
</p>

## What changes in your document

Run `notepic up article.md --env-file .env` to upload local images and write **`article.oss.md`** beside the original. For example, a site using a CDN might see this change in the published copy.

```diff
-![Trail map](./images/trail.png)
+![Trail map](https://cdn.example.org/markdown/9a2246c6725047e11aae63e9.png)
```

- **Keep your draft.** The source document and local images stay in place. Use `--in-place` to edit the document directly.
- **Reuse uploads.** NotePic compresses images when it can save space and uses a content hash to skip objects already in the bucket.
- **Catch partial failures.** Failed links stay intact. Successful links are still updated, and exit code `1` lets a build stop before publishing.

Writing in Obsidian? The [NotePic plugin](https://github.com/Luhui-Dev/NotePic-Obsidian) runs inside your vault.

## Quick start

### 1. Install and choose a help language

Use Python 3.9 or later in a virtual environment. To install from the repository, run these commands.

```bash
git clone https://github.com/Luhui-Dev/NotePic-CLI.git
cd NotePic-CLI
python -m pip install .
notepic --version
```

For a packaged install, download the wheel from [GitHub Releases](https://github.com/Luhui-Dev/NotePic-CLI/releases) and run `python -m pip install --upgrade <path-to-wheel>` with its local path.

Help follows your system language by default. To pin it to English, run `notepic config set language en` first. [See all language settings](#help-language).

```bash
notepic help
notepic help up
```

### 2. Preview links without credentials

Try the bundled logo from the repository root using the unmodified template. No access keys are required.

```bash
notepic up README.md --env-file .env.example --dry-run
```

For your own document, create `.env` alongside it. Use [the template](.env.example) or start with this example. Choose your [provider](#storage), region, and bucket. Replace the example CDN URL with the public base URL for your bucket, or omit it to use the storage URL.

```dotenv
NOTEPIC_STORAGE_BACKEND=s3
S3_PROVIDER=aws
S3_REGION=us-east-1
S3_BUCKET=your-bucket-name
S3_PREFIX=markdown
S3_PUBLIC_BASE_URL=https://cdn.example.org
```

In the directory containing `.env`, replace `article.md` with your document.

```bash
notepic up article.md --env-file .env --dry-run
```

The preview prints the document to standard output. It reads local images without making network requests or writing files. The generated URLs may not exist yet. Remote images stay unchanged even with `--process-remote`.

### 3. Test the connection and upload

Add credentials to `.env`. Keep this file out of Git. For temporary credentials, also set `S3_SESSION_TOKEN`.

```dotenv
S3_ACCESS_KEY_ID=your-access-key-id
S3_ACCESS_KEY_SECRET=your-access-key-secret
```

The optional connection test **writes a one-byte object** under your prefix, checks it, and attempts to delete it. It requires delete permission. A normal upload only needs to check and write objects.

```bash
notepic test --env-file .env
notepic upload article.md --env-file .env
```

Open `article.oss.md` and check an image URL as a reader would. The connection test checks storage access only. A successful upload does not make a private image public.

## Storage

Use `NOTEPIC_STORAGE_BACKEND=s3` for new configurations. NotePic signs requests with AWS Signature Version 4. Six provider presets and a custom endpoint are available.

| Service | `S3_PROVIDER` | Example region | Addressing | Endpoint or requirement |
| --- | --- | --- | --- | --- |
| Amazon S3 | `aws` (default) | `us-east-1` | virtual | `s3.{region}.amazonaws.com` with an extra `.cn` in China |
| Alibaba Cloud OSS | `aliyun` | `cn-hangzhou` | virtual only | `s3.oss-{region}.aliyuncs.com` |
| Tencent Cloud COS | `tencent` | `ap-guangzhou` | virtual | `cos.{region}.myqcloud.com` · include the APPID in the bucket name |
| Cloudflare R2 | `cloudflare` | `auto` (default) | path | Set `S3_ENDPOINT=https://<account-id>.r2.cloudflarestorage.com` and `S3_PUBLIC_BASE_URL` |
| Volcengine TOS | `volcengine` | `cn-beijing` | virtual | `tos-s3-{region}.volces.com` |
| Backblaze B2 | `backblaze` | `us-west-004` | path | `s3.{region}.backblazeb2.com` |
| Custom S3 | `custom` | Provider region | explicit | Set both `S3_ENDPOINT` and `S3_ADDRESSING` |

### Custom endpoints and CDNs

For a custom service, keep the backend, region, bucket, and credentials from the quick start. Replace the provider and URL settings with your own values.

```dotenv
S3_PROVIDER=custom
S3_ENDPOINT=https://storage.example.org/gateway
S3_ADDRESSING=path
S3_PUBLIC_BASE_URL=https://cdn.example.org/images
```

- `S3_ENDPOINT` sets the API address for signed requests. It can override a preset and include a gateway path. Omit the bucket and object prefix. The scheme defaults to HTTPS.
- `S3_ADDRESSING=virtual` puts the bucket in the hostname. Use `path` to put it after the gateway path. IP endpoints require `path`.
- `S3_PREFIX` is an optional object key prefix. Enter it unescaped. NotePic encodes spaces and other special characters in the URL.
- `S3_PUBLIC_BASE_URL` sets the base for links in the document. With the example above and `S3_PREFIX=markdown`, links start with `https://cdn.example.org/images/markdown/`.

### Permissions and troubleshooting

Use a dedicated key scoped to your bucket and prefix. In CI, inject credentials through the platform’s secret store. **Existing environment variables take precedence** over values supplied with `--env-file`. Pass the flag explicitly to load a file.

| Symptom | What to check |
| --- | --- |
| `403` before upload | NotePic checks the object with `HEAD` and only uploads after a `404`. Check object read access and the bucket listing permission needed to distinguish missing keys. |
| Redirect or signature error | Check the endpoint, signing region, and addressing mode against the provider settings. |
| Probe cleanup failed | Remove the reported `.notepic-probe-*` key manually. Check delete access before testing again. |
| Uploaded image is inaccessible | Check the public base URL, CDN path, and the reader’s access to that object. |

<details>
<summary>Legacy configurations using the native Aliyun OSS API</summary>

Existing `OSS_*` files still work when the backend is omitted. To select the native API explicitly, set `NOTEPIC_STORAGE_BACKEND=aliyun`. Use `OSS_ENDPOINT` and `OSS_BUCKET` for previews. Uploads also need `OSS_ACCESS_KEY_ID` and `OSS_ACCESS_KEY_SECRET`. Optional settings are `OSS_PREFIX` and `OSS_CUSTOM_DOMAIN`.

For new Alibaba Cloud setups, keep `NOTEPIC_STORAGE_BACKEND=s3` and use `S3_PROVIDER=aliyun`.

</details>

## Commands

| Task | Command | Short form |
| --- | --- | --- |
| Upload and rewrite links | `notepic upload article.md` | `notepic up article.md` or `notepic u article.md` |
| Test storage access | `notepic test-connection` | `notepic test` |
| Show general help | `notepic help` | `notepic` or `notepic -h` |
| Show command help | `notepic help upload` | `notepic up -h` |
| Show language options | `notepic help config` | `notepic config -h` |
| Show CLI and protocol versions | `notepic --version` | `notepic -V` |

Help accepts aliases such as `notepic help test` and never contacts storage. Shared options can appear before or after the upload or test command. Use `--env-file PATH` to load settings, `--backend s3` or `--backend aliyun` to override the backend for one run, and `-Q` or `--quiet` to hide progress.

### Upload options

| Option | Effect |
| --- | --- |
| `--dry-run` | Print an offline preview of local image URLs. |
| `-o PATH`, `--output PATH` | Write to a chosen file in an existing directory. |
| `-i`, `--in-place` | Update the original document. |
| `--stdout` | **Upload** and print the rewritten document to standard output. Progress goes to standard error. |
| `-q N`, `--quality N` | Set JPEG, WebP, and PNG quality from 1 to 100. Default is 85. |
| `--no-compress` | Upload the original image bytes. |
| `--process-remote` | Download and upload external images as well. |
| `--obsidian-vault PATH` | Set the vault root for locating attachments. By default, NotePic looks for a parent with `.obsidian/`. |
| `--no-obsidian` | Disable Obsidian image embeds. |

For a build script, send the result to a **different file** and check the exit code before publishing. Redirecting to the input file truncates it before NotePic starts. Use `--stdout` on its own without `--dry-run`, `--output`, or `--in-place`.

```bash
notepic up article.md --env-file .env --stdout > published.md
```

### Help language

| Preference | Command |
| --- | --- |
| Check the current setting and detected language | `notepic config get language` |
| Simplified Chinese | `notepic config set language zh-CN` |
| English | `notepic config set language en` |
| Follow the system (default) | `notepic config set language system` |

Only help text changes. Command names, flags, upload logs, and errors stay the same. The preference persists in `~/.config/notepic/config.json` or `$XDG_CONFIG_HOME/notepic/config.json` when the environment variable is an absolute path.

In `system` mode, each run checks `LC_ALL`, `LC_MESSAGES`, `LANGUAGE`, then `LANG`, skipping neutral values such as `C`, `C.UTF-8`, and `POSIX`. It then checks the OS language. Simplified Chinese locales use Chinese. Other or unknown locales use English. The detected language is shown by `config get language` and is never saved as an override.

## Image handling

NotePic reads UTF-8 `.md`, `.markdown`, `.mdx`, `.html`, and `.htm` files.

| Syntax | Examples |
| --- | --- |
| Markdown | `![Map](./map.png "Route")`, `![Map](<trail map.png>)` |
| Image reference definitions | `[cover]: ./cover.jpg` |
| HTML and MDX | `<img src="./map.png" />` |
| Obsidian embeds | `![[map.png]]`, `![[map.png\|Map\|400x200]]` |

Supported local image extensions are `png`, `jpg`, `jpeg`, `gif`, `webp`, `svg`, `avif`, `bmp`, `tif`, `tiff`, and `ico`.

- **Skipped content.** Fenced and inline code, HTML comments, `script`, `style`, `pre`, and `code` regions, JSX expressions such as `src={variable}`, and attributes such as `data-src` stay intact. NotePic skips non-image embeds, anchors, `data:` and `mailto:` links, and images already on the configured bucket or public domain.
- **Compression.** NotePic keeps the smaller version when re-encoding JPEG and WebP. PNG quality 100 uses lossless optimization. Lower values try a 256-color palette. GIF, SVG, and animated images pass through unchanged.
- **Deduplication.** Object names use the first 24 hexadecimal characters of the SHA-256 hash of the bytes to upload, followed by the extension. Changing compression settings can change the key.

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success with no image failures. |
| `1` | Input, configuration, or connection error, or at least one failed image. Partial output may exist. |
| `2` | Invalid arguments or unsupported document type. |

## Development

From the cloned repository, install in editable mode and run the offline tests.

```bash
python -m pip install -e .
python -m notepic_oss help upload
python -m unittest discover -s tests
```

### Migrating from 1.x

The Python distribution is still `notepic-oss`. Since 2.0, the installed command is `notepic`. Update scripts and CI jobs accordingly.

| Previous command | Current command |
| --- | --- |
| `notepic-oss article.md -i` | `notepic upload article.md -i` |
| `md-oss article.md --dry-run` | `notepic up article.md --dry-run` for preview, or `--stdout` to upload and print |
| `notepic-oss --test-connection` | `notepic test` |

[MIT License](LICENSE) · [Luhui Dev](https://luhuidev.com) · [Report an issue](https://github.com/Luhui-Dev/NotePic-CLI/issues)
