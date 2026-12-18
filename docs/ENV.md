# 环境与离线部署

## 1. 四个工具环境

| env | 用于 | requirements |
|---|---|---|
| `stdlib` | 上市要素整理、结算金额文本输出 | 无（使用运行解释器） |
| `toolbox` | 固收工具箱 7 个工具（含 openpyxl） | `requirements/toolbox.txt` |
| `streamlit` | 境内债制表、WACC | `requirements/streamlit.txt` |
| `bidbook` | 投标簿记提取、报价要素生成 | `requirements/bidbook.txt` |

## 2. 解析顺序（`app/envs.py`）

1. 环境变量 `FIW2_PY_<ENV>`（如 `FIW2_PY_STREAMLIT`）
2. `tools.json` 中工具级 `python` 字段
3. `<FIW2_HOME>/runtime/envs/<env>/`（推荐共享环境）
4. 工具目录内 `.venv` / `.venv-lite`
5. `tools.json.envs.<env>.legacy`（旧版 `~/固收工作台/runtime/envs/<env>`、macOS `~/Library/Application Support/固收工作台/runtime/envs/<env>`）
6. 仅 `stdlib`：回退到当前 Python

Windows 找 `Scripts/python.exe`，macOS/Linux 找 `bin/python3` 或 `bin/python`。

## 3. 在线创建（开发/个人机）

```bash
python scripts/setup_envs.py                 # 创建全部
python scripts/setup_envs.py --env toolbox   # 只建一个
```

等价于在 `<FIW2_HOME>/runtime/envs/<env>` 下 `python -m venv` + `pip install -r requirements/<env>.txt`。  
> 若旧工具仓库已带 `.venv`（境内债制表）或 `.venv-lite`（bidbook），新工作台可直接复用，不必重建。

## 4. 离线部署（交付给公司/无网环境）

1. 在联网的构建机（macOS 用 arm64 Python 3.12 / Windows 用 x64 Python 3.11）准备 wheelhouse：
   ```bash
   pip download -r requirements/streamlit.txt -d wheelhouse/ --only-binary=:all: \
        --platform manylinux...  # 或直接在目标 OS 下载
   ```
   或复用旧工作台 `build/build_wheels.py` 的做法（`pip download --platform ... --python-version ... --abi ...`）。
2. 把 `requirements/` 与 `wheelhouse/` 拷到目标机：
   ```bash
   python scripts/setup_envs.py --find-links /path/to/wheelhouse
   ```
   脚本会用 `pip install --no-index --find-links` 安装。
3. 也可以把建好的 `runtime/envs/` 目录随包分发（`FIW2_HOME` 保持一致，或设置 `FIW2_HOME` 指向该目录的父级）。

## 5. 环境变量

| 变量 | 作用 |
|---|---|
| `FIW2_HOME` | 用户数据根目录（默认 `~/.fiw2`） |
| `FIW2_NO_UPDATE_CHECK=1` | 关闭启动时后台更新检查（测试/离线） |
| `FIW2_GITHUB_TOKEN` | 私有仓库更新检查的只读 token |
| `FIW2_PY_STREAMLIT` / `..._BIDBOOK` / `..._TOOLBOX` / `..._STDLIB` | 指定解释器 |
| `FIW2_URL` | MCP 桥连接的工作台地址（默认 `http://127.0.0.1:8790`） |
| `FIW2_INTERNAL_API_BASE` | 未来公司内部 API 基地址（Provider 探测） |
| `TUSHARE_TOKEN`、`ifind_api_refresh_token` / `IFIND_REFRESH_TOKEN` | 数据源凭据（Provider 探测/使用） |

## 6. macOS 首次使用

- 下载/拷贝后的 `.command` 可能带 Gatekeeper 隔离标记：右键 → 打开；或终端：
  ```bash
  chmod +x 启动工作台.command && xattr -dr com.apple.quarantine .
  ```
- 如果希望完全免装 Python，可在发布包内附带 Python 运行时并放在 `runtime/python/bin/python3`；启动器会优先使用它（当前仓库不含二进制运行时，后续用发布流水线按平台打包）。
