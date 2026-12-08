# Security Policy / 安全与隐私策略

## Supported Versions / 支持版本

| Version | Supported |
| --- | :---: |
| `1.0.x` | ✅ Supported |
| `< 1.0.0` | ❌ Please upgrade to the latest `1.0.x` release |

---

## Privacy & Local-First Security Architecture / 隐私与本地安全设计

**Usage Pet** is designed to run **100% locally** with **zero telemetry**:

1. **No Data Collection or Cloud Backend**: Usage Pet does not operate any remote server and never uploads your prompts, chat history, source code, file paths, or API keys.
2. **Local Loopback Only**: The built-in hook/control HTTP server binds strictly to `127.0.0.1` (local machine only). Optional LAN/Tailscale multi-device sync is **disabled by default**, requires an explicit shared secret, and transmits only anonymous per-message hashes, token counts, model names, and leaf folder names.
3. **Credential Protection**:
   - API keys (DeepSeek, Custom APIs) and optional OAuth tokens are stored via **Windows Credential Manager** whenever available (never written to logs or echoed in plain text).
   - Built-in **1-Click Diagnostic Copy** (`⚙ 设置 → 📋 复制诊断`) and **Backup Export** (`📦 导出备份`) automatically redact Bearer tokens, API keys, and sync secrets by default.
4. **Verified Builds & Safe Self-Updates**:
   - All official Windows releases are built transparently via public [GitHub Actions](.github/workflows/release.yml) workflows and published with `.sha256` checksum files.
   - In-app self-updates verify SHA-256 checksums before extraction, guard against Zip-Slip path traversal, verify file unlock before overwriting binaries, and maintain automatic rollback on failure.
   - `.petpkg` skin imports enforce strict path-traversal validation and only extract safe image/JSON metadata files.

### Note on Windows SmartScreen / 关于 Windows SmartScreen 提示

Because Usage Pet is a free, independent open-source project without a paid commercial EV code-signing certificate, Windows Defender SmartScreen may display an "Unknown Publisher" warning on first launch. To verify authenticity:

1. Download exclusively from the official [GitHub Releases](https://github.com/xShadowMoon/usage-pet/releases) page.
2. Compare your downloaded file's SHA-256 hash against the accompanying `.sha256` file:
   ```powershell
   Get-FileHash .\usage-pet-v1.0.0-win-x64-setup.exe -Algorithm SHA256
   ```
3. You can also audit the full source code and build logs directly in this repository's Actions tab.

---

## Reporting a Vulnerability / 报告安全漏洞

If you discover a security vulnerability (such as secret leakage, path traversal, or unsafe command handling), please **do not open a public issue** with exploit details:

- Use GitHub's **Private Vulnerability Reporting** ([Security Advisories](https://github.com/xShadowMoon/usage-pet/security/advisories/new)) to disclose it privately to the maintainer.
- Please include reproduction steps, affected version, and OS details. We aim to acknowledge reports within 72 hours and ship a fix promptly.
