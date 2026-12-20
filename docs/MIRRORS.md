# 更新包镜像候选（v0.5.5 起含 GitCode 备用源）

更新包 `fiw2-vX.Y.Z.zip` 只有约 200 KB；版本元数据、SHA-256 通常由 GitHub Release API 提供，静态镜像只负责 zip 下载。设置路径：**设置 → 自动更新 → 更新镜像地址（可选）** 与 **GitCode 备用仓库**。

> **GitCode 已是内置备用源（v0.5.5）**：GitHub API 检查失败或 zip 下载/校验失败时自动改用 `https://gitcode.com/Keen-neeK/fixed-income-workbench-v2`。GitCode 使用对应 tag 的源码归档（含 `app/` 与 `VERSION`），其 SHA-256 与 GitHub zip 不同，因此由 `scripts/publish_gitcode.py` 将归档哈希写入 GitCode Release 说明的 `SHA256SUMS: <hash>  fiw2-vX.Y.Z.zip` 行；工作台用该标记校验。见 [UPDATE.md](UPDATE.md)。

镜像地址支持：

- 目录：`https://your-mirror.example/fiw2/` → 下载 `fiw2-vX.Y.Z.zip`
- 文件：`https://your-mirror.example/fiw2/fiw2-vX.Y.Z.zip`（固定版本）
- 模板：`https://.../{version}/{asset}`、`.../{tag}/{name}` 等占位符
- 公共 GitHub 代理示例（`{version}`、`{asset}` 占位符会自动展开）：
  `https://gh-proxy.com/https://github.com/Bobby9527137/fixed-income-workbench-v2/releases/download/v{version}/{asset}`

镜像下载后会校验与 GitHub Release 相同的 SHA-256；校验失败或不可用会自动回退 GitHub，不需要手动切换。

## 候选对比

| 方案 | 类型 | 适合场景 | 说明 |
|---|---|---|---|
| GitHub Releases（默认） | 源站 | 网络直连 GitHub 快 | 零配置，小包通常最快；国内部分网络可能慢 |
| [gh-proxy.com](https://gh-proxy.com/) | 公共 GitHub 加速代理 | 零部署的临时备用 | 页面说明支持 Releases / Raw / Archive / clone 等；公共代理稳定性与隐私无法保证，建议仅作备用，不要传凭据 |
| [gh-proxy.cn](https://www.gh-proxy.cn/) | 公共 GitHub 镜像/加速 | 临时备用 | 提供 GitHub 等镜像入口；同上，可用性会变化 |
| [Cloudflare R2](https://www.cloudflare.com/developer-platform/r2/) + 自定义域名 / Workers | 对象存储 CDN | 1–2 人长期使用，推荐 | 把 zip 上传到 bucket，公开只读 URL；可直接填写目录或 `{asset}` 模板；免费额度通常足够 |
| NAS / 小主机 / Gitea-Forgejo 自建静态服务 | 自建静态镜像 | 局域网/Tailscale 内使用，最可控 | 极简：`python3 -m http.server` 或 Nginx 放 zip；配合 Tailscale 只有自己人可访问 |
| [Gitee](https://gitee.com/) 发行版/仓库文件 | 国内代码托管 | 已在 Gitee 维护镜像仓库 | 可导入 GitHub 仓库；把 zip 放到仓库文件或发行版附件，确认附件直链可公开下载后再填地址（平台规则以站点当前说明为准） |
| [GitCode](https://gitcode.com/) 仓库/发行版 | 国内代码托管 | 已在 GitCode 维护镜像仓库 | 支持从 GitHub 导入/镜像仓库；同样需确认 zip 的公开直链；平台规则以站点当前说明为准 |
| [GitLab.com](https://gitlab.com/) Releases / Generic Packages | 国外代码托管 | 需要在国外托管完整镜像 | 可镜像仓库，通过 CI/Generic Packages 提供静态 zip；国内速度不一定优于 GitHub |
| [Codeberg](https://codeberg.org/)（Forgejo） | 国外开源代码托管 | 开源项目备用仓库 | 可导入/镜像仓库与 Release 附件；附件直链需自行确认 |
| [jsDelivr](https://www.jsdelivr.com/) | 开源文件 CDN | 已把 zip 放进仓库 | 只分发仓库/tag 内文件，不对应 GitHub Release 资产；可以把 `fiw2-vX.Y.Z.zip` 提交到公开仓库 `updates/` 后用 `https://cdn.jsdelivr.net/gh/OWNER/REPO@vX.Y.Z/updates/fiw2-vX.Y.Z.zip`（注意仓库体积/服务条款） |

## 给 1–2 人使用的最简推荐

1. **优先**：Cloudflare R2（或已有 NAS/小主机）放 zip，把公开 URL 填入工作台“更新镜像地址”；直连 GitHub 慢时自动走镜像。
2. **零部署临时**：使用公共 gh-proxy 模板（上方示例）；只作备用，若失效清空镜像地址即可回到 GitHub。
3. **仅两人私有**：把 zip 放到其中一台常开的 Mac 的静态目录，用 Tailscale 私网访问；工作台设置相同的镜像地址即可。

> 镜像只应提供更新包文件本身；凭据、Token、用户数据不要放进镜像。静态镜像由 GitHub API 提供版本信息与 SHA-256；GitCode 备用源则使用 GitCode Release 中的独立 SHA-256 标记校验其源码归档。
