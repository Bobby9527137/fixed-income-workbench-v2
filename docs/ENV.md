# 环境与离线部署（V2.1）

## 1. 运行环境

- **V2 原生 13 工具**：只需 Python 3.10+ 标准库；macOS / Windows / Linux 通用。无第三方依赖、无需虚拟环境即可完成除截图 OCR 外的全部功能（计算、制表、文本、解析、Excel 读写、导出）。
- **可选 OCR 环境**（仅投标簿记 / 报价要素的「截图识别」使用）：需要 `rapidocr-onnxruntime`、`onnxruntime`、`opencv-python`、`numpy`、`pillow`。建议 Python 3.11 / 3.12（onnxruntime 对较新版本可能尚无 wheel）。
  - 创建：`python scripts/setup_envs.py --env ocr` → `<FIW2_HOME>/runtime/envs/ocr/`（Windows `Scripts/python.exe`，macOS/Linux `bin/python3`）。
  - 或指定已有解释器：`FIW2_OCR_PYTHON=/path/to/python`。
  - 未安装时：截图识别按钮会提示 OCR 未就绪；文本粘贴、表格手工录入与导入照常可用。

## 2. OCR 解释器解析顺序（`app/native/ocr.py`）

1. 环境变量 `FIW2_OCR_PYTHON`
2. `<FIW2_HOME>/runtime/envs/ocr/{Scripts/python.exe, bin/python3, bin/python}`
3. 开发便利回退：同级 `bidbook_tool/.venv-lite`、`bidbook_tool/.venv`（仅当存在且已装 RapidOCR；正式用户不必依赖）
4. 当前运行解释器 `sys.executable`

`resolve()` 会用 `<python> ocr_helper.py --check` 实际探测并缓存结果；应用设置页与工具页会显示 OCR 是否就绪。

## 3. 旧环境（兼容保留）

`tools.json` / `app/envs.py` / `app/manager.py` 仍保留旧子服务工具的环境解析（`FIW2_PY_<ENV>`、共享 env、工具自带 `.venv`、旧版 `~/固收工作台/runtime/envs/<env>` 等），但 V2 前台已不再使用这些子服务。`requirements/` 中的 `streamlit.txt`、`bidbook.txt`、`toolbox.txt`、`stdlib.txt` 仅用于运行旧接口时参考。

## 4. 离线部署

1. 在联网构建机准备 OCR wheelhouse（可选）：
   ```bash
   python scripts/setup_envs.py --env ocr   # 联网创建一次
   # 或：pip download -r requirements/ocr.txt -d wheelhouse/  （在目标 OS/架构/Python 版本上下载）
   ```
2. 离线安装：
   ```bash
   python scripts/setup_envs.py --env ocr --find-links /path/to/wheelhouse
   ```
   （脚本在 `--find-links` 时附加 `--no-index`。）
3. 也可整体拷贝 `<FIW2_HOME>/runtime/envs/ocr` 到目标机相同位置，或设置 `FIW2_OCR_PYTHON` 指向该环境的解释器。

## 5. 环境变量

| 变量 | 作用 |
|---|---|
| `FIW2_HOME` | 用户数据根目录（默认 `~/.fiw2`）：`exports/`、`data/workbench.db`、`updates/`、`runtime/envs/ocr`、`scenarios/`、`settings.json` |
| `FIW2_OCR_PYTHON` | 指定有 RapidOCR 的解释器（可选） |
| `FIW2_NO_UPDATE_CHECK=1` | 关闭启动时后台更新检查（测试/离线） |
| `FIW2_GITHUB_TOKEN` | 私有仓库更新检查的只读 token |
| `FIW2_URL` | MCP 桥连接的工作台地址（默认 `http://127.0.0.1:8790`） |
| `TUSHARE_TOKEN`、`ifind_api_refresh_token` / `IFIND_REFRESH_TOKEN`、`FIW2_INTERNAL_API_BASE` | 未来数据源 Provider 的凭据/基地址（能力目录探测用） |

## 6. macOS 首次使用

- `.command` 若被 Gatekeeper 拦截：右键 → 打开；或终端 `chmod +x 启动工作台.command && xattr -dr com.apple.quarantine .`
- 系统若没有 `python3`，请先安装 Python 3.10+（建议 3.11/3.12，OCR 依赖更齐）。
