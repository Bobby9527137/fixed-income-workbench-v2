/* 固收工作台使用教程内容（离线内置，随应用更新）。 */
window.FIW2_GUIDE = {
  tools: [
    { id: 'bondtable', name: '境内债制表', group: '一级发行', what: '把地方债 / 信用债原始表整理成标准表，并生成待发行播报。', how: '粘贴原始表/上传 Excel、CSV → 检查字段映射 → 运行 → 复制结果或下载标准表。' },
    { id: 'bidbook', name: '投标簿记提取', group: '一级发行', what: '从投标量表截图和债券文本生成标准簿记文案，支持 OCR。', how: '上传截图或手工录入表格/文本 → 可点“截图识别”填入表格 → 核对后运行。OCR 未安装时仍可手工录入。' },
    { id: 'quoteline', name: '报价要素生成', group: '二级交易', what: '把交易行文本 + DM 截图整理成一行标准报价。', how: '粘贴交易行文本，上传 DM 截图或手工填报价要素 → 核对 → 运行并复制。' },
    { id: 'settlementtext', name: '结算金额文本输出', group: '二级交易', what: '结合询价行与持有期结果，输出带结算金额的成交文本。', how: '粘贴询价行与持有期结果（或先跑债券计算器） → 选择方向/面额 → 生成文本。' },
    { id: 'tradeextract', name: '交易要素提取', group: '二级交易', what: '从交易聊天文本提取结构化台账，并导出 Excel。', how: '粘贴聊天文本 → 运行提取 → 核对表格 → 复制或下载 Excel。' },
    { id: 'listing', name: '上市要素整理', group: '一级发行', what: '把任意排版的债券上市要素整理成固定模板。', how: '粘贴任意排版文本 → 运行 → 复制固定模板。' },
    { id: 'bidstats', name: '投标/中标统计', group: '分析计算', what: '按债券汇总投标量、加权利率、中标量与中标率。', how: '粘贴/录入投标明细（或导入 Excel/CSV） → 运行 → 查看汇总表。' },
    { id: 'bondcalc', name: '债券计算器', group: '分析计算', what: '计算净价/全价、YTM、修正久期、凸性、DV01 与持有期情景。', how: '录入债券条款、收益率或净价、结算日/到期日等信息 → 运行；可载入示例先试。' },
    { id: 'futuresbasis', name: '国债期货基差', group: '分析计算', what: '计算 CTD 基差、净基差、IRR 与 DV01 对冲手数。', how: '录入期货、现券、转换因子、日期与资金成本 → 运行。' },
    { id: 'repo', name: '回购/资金计算器', group: '资金头寸', what: '计算质押式回购到期金额、实际资金成本、质押券与杠杆。', how: '录入金额、利率、期限、质押券等 → 运行并核对结果。' },
    { id: 'cashflow', name: '现金流/付息日历', group: '资金头寸', what: '从持仓表生成未来付息、兑付、应计利息和年度汇总。', how: '粘贴持仓表或导入 Excel/CSV → 设置日期区间 → 运行并下载。' },
    { id: 'portfoliorisk', name: '组合风险快照', group: '分析计算', what: '计算加权久期、总 DV01、评级/行业集中度与 ±利率情景。', how: '导入持仓（Excel/CSV/粘贴）或手工录入 → 运行风险快照。' },
    { id: 'wacc', name: 'WACC 批量计算', group: '分析计算', what: '批量计算 WACC：支持 E/D 或 D/E、直接 Re 或 CAPM。', how: '粘贴或导入批量参数 → 选择口径 → 运行并下载结果。' },
  ],
  workflows: [
    { id: 'bond_decision', name: '单券交易决策', purpose: '把债券条款、报价方向与门槛参数自动跑成“指标 + 情景 + 规则结论”，适合交易前复核。', how: '选择工作流 → 填左侧输入端口（可点示例）→ 运行 → 看结论、指标卡、核对清单与下一步。' },
    { id: 'quote_settlement', name: '单券报价与结算', purpose: '收益率/净价双向换算，算应计、全价、YTM、久期、DV01 与结算金额，输出交易要素卡片。', how: '选工作流 → 输入条款、方向、面额与报价 → 运行 → 复制交易要素。' },
    { id: 'portfolio_review', name: '持仓风险与调仓复核', purpose: '计算组合加权久期、总 DV01、利率情景与评级分布，并按目标久期/集中度/非 AAA 上限给出复核提示。', how: '选工作流 → 导入或录入持仓 → 设置目标参数 → 运行 → 查看调仓复核提示。' },
  ],
  providers: [
    { id: 'tushare', name: 'Tushare Pro HTTP', env: 'TUSHARE_TOKEN', how: '到 tushare.pro 注册并复制 Token；把 TUSHARE_TOKEN 写入环境（或 LaunchAgent 的 EnvironmentVariables）后重启服务。' },
    { id: 'ifind_http', name: '同花顺 iFinD HTTP', env: 'IFIND_API_REFRESH_TOKEN（或 ifind_api_refresh_token）', how: '开通 iFinD 量化接口后，把 refresh token 放进环境变量；通过 /api/providers 查看可用动作。' },
    { id: 'wind_sdk', name: 'WindPy（本机终端）', env: '本机 Wind 终端权限', how: '仅在安装了 Wind 终端并登录的 Windows 上可用；工作台通过本机 WindPy 调用。' },
    { id: 'choice_api', name: 'Choice EmQuantAPI', env: '本机 Choice 终端权限', how: '仅在安装了 Choice 终端配套 EmQuantAPI 的 Windows 上可用。' },
    { id: 'akshare', name: 'AKShare（可选开源库）', env: '按需 pip 安装', how: '可选；在工作台 Python 环境安装 akshare 后可查询收益率曲线等。' },
  ],
  tabs: [
    {
      id: 'update', title: '本次更新',
      html: '',
    },
    {
      id: 'tools', title: '工具教程',
      html: '',
    },
    {
      id: 'workflows', title: '工作流',
      html: '',
    },
    {
      id: 'api', title: '接口与数据源',
      html: `
        <h3>工作台本地接口</h3>
        <p>工作台只监听本机 <code>http://127.0.0.1:8790</code>（端口被占用时会自动换到后续端口，以设置页/启动日志为准）。常用接口：</p>
        <ul>
          <li><code>GET /api/health</code>：版本、PID、平台</li>
          <li><code>GET /api/state</code>：工具、更新、OCR、路径等总览</li>
          <li><code>GET /api/native/tools</code>、<code>GET /api/native/tool/{id}</code>：工具清单与输入规格</li>
          <li><code>POST /api/native/tool/{id}/run</code>：运行原生工具（请求 JSON 为工具字段）</li>
          <li><code>GET /api/workflows</code>、<code>GET /api/workflows/{id}</code>、<code>POST /api/workflows/{id}/run</code>：决策工作流</li>
          <li><code>GET /api/providers</code>、<code>POST /api/providers/query</code>：数据源能力与只读查询</li>
          <li><code>GET /api/settings</code>、<code>POST /api/settings</code>：更新 / OCR 设置</li>
          <li><code>GET /api/remote/status</code>、<code>POST /api/remote/start|stop|heartbeat</code>：远程协助</li>
        </ul>
        <p>用浏览器打开 <code>http://127.0.0.1:8790/api/providers</code> 或“数据与接口”页面，可以看到每个数据源的 <code>actions</code>（可用动作/参数）；具体工具输入字段可以直接打开对应工具页面，或读取 <code>/api/native/tool/{id}</code> 的 <code>fields</code>。</p>
        <h3>怎么找 API / 凭据 / 端口</h3>
        <ol>
          <li><b>工作台自身端口：</b>默认 <code>8790</code>；可以在“设置 → 本机运行”或 <code>/api/health</code> 确认。远程访问用 SSH 隧道或 Tailscale，不要把 8790 映射到公网。</li>
          <li><b>外部数据源 API：</b>注册对应供应商账号后申请 Token/终端权限，按下表设置环境变量；工作台只读调用，不把凭据写日志。</li>
          <li><b>安装可选环境：</b>核心 13 个工具只用 Python 标准库；OCR 可选 <code>python3 scripts/setup_envs.py --env ocr</code>，桌面壳/其他环境可用 <code>python3 scripts/setup_envs.py --help</code> 查看。</li>
          <li><b>持久化环境变量（macOS LaunchAgent）：</b>编辑 <code>~/Library/LaunchAgents/com.bobby.fixed-income-workbench.plist</code> 的 <code>EnvironmentVariables</code>，然后执行 <code>launchctl kickstart -k gui/$(id -u)/com.bobby.fixed-income-workbench</code>。</li>
        </ol>
        <div data-guide-providers></div>
        <h3>curl 最小示例</h3>
        <pre>curl -s http://127.0.0.1:8790/api/health
curl -s http://127.0.0.1:8790/api/providers
curl -s -X POST -H 'Content-Type: application/json' \\
  -d '{"provider":"tushare","action":"bond_info","params":{}}' \\
  http://127.0.0.1:8790/api/providers/query</pre>
      `,
    },
    {
      id: 'mcp', title: 'MCP 接入',
      html: `
        <h3>启动 MCP 桥</h3>
        <p>MCP 服务器走 stdio，纯标准库实现；工作台服务需要已经启动（默认 8790，可用 <code>FIW2_URL</code> 指向自定义地址）。</p>
        <pre>cd ~/fixed-income-workbench-v2
python3 -m app.mcp_server</pre>
        <h3>在 MCP 客户端中配置</h3>
        <p>以支持 stdio 的 MCP 客户端为例，把 <code>command</code> 指向工作台使用的 Python，<code>cwd</code> 指向工作台目录：</p>
        <pre>{
  "mcpServers": {
    "fixed-income-workbench": {
      "command": "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11",
      "args": ["-m", "app.mcp_server"],
      "cwd": "/Users/mac/fixed-income-workbench-v2",
      "env": {"FIW2_URL": "http://127.0.0.1:8790"}
    }
  }
}</pre>
        <p>可用工具：<code>workbench_state</code>、<code>list_tools</code>、<code>get_tool_spec</code>、<code>run_tool</code>、<code>provider_query</code>、<code>start_tool</code>/<code>stop_tool</code>、<code>list_scenarios</code>、<code>list_providers</code>、<code>inbox_add</code>、<code>inbox_list</code>、<code>update_check</code>。先在 MCP 客户端里列出工具，再按工具名称调用；原生工具参数与 <code>/api/native/tool/{id}</code> 的输入字段一致。</p>
      `,
    },
    {
      id: 'remote', title: '远程协助',
      html: `
        <h3>适用方式</h3>
        <p>工作台内置“被协助端 → 主控端”配对，不需要云端中转：两台电脑都运行工作台并打开页面，处于同一局域网或 Tailscale/VPN 私网即可。GitHub Release 默认是被协助端；主控端只在你自己的电脑上本地启用。</p>
        <h3>被协助端（默认，客户端）</h3>
        <ol>
          <li>打开侧栏「远程协助」，点击「开启接受协助」；页面会显示一次性协助码（如 <code>ABCD-EFGH</code>）和可访问地址（默认端口 <code>8792</code>）。</li>
          <li>把地址和协助码发给协助你的人；保持此页面打开（页面每分钟发送心跳；关闭或 45 秒无心跳会话失效）。</li>
          <li>协助结束后点击「结束协助」。</li>
        </ol>
        <h3>主控端（你的电脑，需本地启用）</h3>
        <p>在主控电脑的 <code>~/.fiw2/remote.json</code> 写入 <code>{"master": true}</code>（或设置环境变量 <code>FIW2_REMOTE_MASTER=1</code>）并重启工作台服务。打开「远程协助」→ 输入对方地址和协助码 →「打开协助窗口」。主控端只发起连接，不对外开放控制入口；客户端没有权限反向控制主控端。</p>
        <p>建议使用 Tailscale 私网；默认监听 <code>0.0.0.0:8792</code>，请只在可信网络临时开启，不要把 8792 暴露到公网。macOS 首次可能出现防火墙“允许传入连接”提示，选择允许仅限可信网络。</p>
        <h3>页面打不开？</h3>
        <ul>
          <li>确认两台电脑在同一 Wi-Fi/局域网或 Tailscale 的 tailnet 内，被协助端地址使用其局域网/Tailscale IP。</li>
          <li>确认被协助端页面保持打开且未超过 45 秒无心跳；重新开启会生成新协助码。</li>
          <li>检查被协助端防火墙是否允许 Python 接受传入连接；必要时临时关闭或添加规则。</li>
        </ul>
      `,
    },
    {
      id: 'updatehelp', title: '更新与镜像',
      html: `
        <h3>自动更新</h3>
        <p>默认开启：启动/页面访问/后台定时检查 → 下载 → SHA-256 校验 → 暂存 → macOS LaunchAgent 自动重启本地服务 → 页面自动刷新。无需重启电脑。设置页可关闭「自动应用并重启服务」改为下次启动生效。</p>
        <p>更新优先使用 GitHub；如果 GitHub API、更新包下载或校验失败，会自动改用 GitCode 备用仓库（设置 → 自动更新 →「GitCode 备用仓库」，默认 <code>Keen-neeK/fixed-income-workbench-v2</code>）。GitCode Release 的发行说明需包含 <code>SHA256SUMS: &lt;hash&gt;  fiw2-vX.Y.Z.zip</code> 标记，工作台会用该标记校验 GitCode 源码归档；官方发布的 <code>scripts/publish_gitcode.py</code> 会自动生成。</p>
        <p>日志：<code>~/.fiw2/updates/auto_restart.log</code>；失败时可查看 <code>~/Library/Logs/fixed-income-workbench.err.log</code>。手动检查可点击右上角/左下角版本号，或在设置页点「检查更新」。</p>
        <h3>更新镜像（可选）</h3>
        <p>如果直连 GitHub 下载慢，可在设置 → 自动更新 →“更新镜像地址”填入一个静态文件目录，例如 <code>https://your-mirror.example/fiw2/</code>；工作台会先尝试下载 <code>该地址/fiw2-vX.Y.Z.zip</code>，校验 SHA-256 失败或不可用时自动回退 GitHub 与 GitCode 备用源。也可以使用模板：<code>https://your-mirror.example/{asset}</code>。</p>
        <p>镜像只需要放当前版本的 <code>fiw2-vX.Y.Z.zip</code>；模板还支持 <code>{asset}</code>、<code>{name}</code>、<code>{version}</code>、<code>{tag}</code>，例如公共 GitHub 代理可写成 <code>https://gh-proxy.com/https://github.com/Bobby9527137/fixed-income-workbench-v2/releases/download/v{version}/{asset}</code>（公共代理可用性会变化，仅作备用）。正常情况下版本元数据和 SHA-256 由 GitHub Release API 提供；GitHub 不可用时改用 GitCode Release 及其发行说明里的独立 SHA-256 标记。</p>
        <p>可选托管：自建静态服务器/NAS、Cloudflare R2/Workers、Gitee/GitCode/GitLab/Codeberg 仓库附件或 Pages（需把 zip 放到静态可访问地址），或把 zip 放进仓库后用 jsDelivr 等 CDN 直接取文件；公共 GitHub 代理（gh-proxy 等）不保证长期稳定，不建议作为唯一来源。</p>
      `,
    },
  ],
};
