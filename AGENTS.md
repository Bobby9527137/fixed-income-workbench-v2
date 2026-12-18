# AGENTS.md — 固收工作台 V2

本仓库是独立的新一代固收工作台，13 个工具全部在本仓库内原生实现。**先读 `README.md` 与 `docs/ARCHITECTURE.md`。**

## 硬约束

1. **不再复用旧工具页面/子进程**：每个工具必须在 `app/native/<id>.py` 内实现（`SPEC` + `defaults()` + `sample()` + `run(payload)`），并通过 `app/native/__init__.py` 的 `_MODULES` 注册。前台不加载 iframe、不启动旧子进程；运行期不依赖同级旧仓库。
2. **旧工具仓库只读参考**：`../境内债制表工具`、`../bidbook_tool` 等保持原样，不修改；其行为/测试可作为数值与输出口径的对照基准。
3. **macOS 优先，Windows 必须可用**：改动要过 `tests` + `scripts/audit_platform.py`；平台差异集中在 `manager.py`、`envs.py`、`native/ocr.py`。
4. **离线优先**：后端仅 Python 标准库；前端无 CDN、无网络字体、无构建步骤。仅 OCR（可选外部解释器里的第三方库）与更新检查例外，且都有降级路径。
5. **统一 UI 契约**：新工具只写 `SPEC` 字段与 `run()` 结果（`metrics/tables/textBlocks/warnings/outputs`），不写自定义前端页面；由统一组件渲染（表格、指标卡、文本块、下载、复制、示例、清空）。
6. **只绑 `127.0.0.1`**；Host/Origin 校验不可删；API 无 CORS；上传文件只读解析，不执行。
7. **用户数据在 `~/.fiw2`**（`FIW2_HOME` 可覆盖）：`exports/` 产物、`data/workbench.db`、`updates/`、`runtime/envs/ocr`、`scenarios/`。更新只替换 `app/` 与 `VERSION`，绝不覆盖 `tools.json`、启动器、用户数据。
8. **更新必须 SHA-256 校验、防 zip 路径穿越、应用前备份、失败回滚**；token 不写入仓库或日志。
9. **数值口径**：计算类工具改动必须用旧工具测试或既有测试锁定（`tests/test_native.py`）；缺数写「待定」，不猜数。
10. 提交前跑：`python -m unittest discover -s tests -v`（必须 OK）；发布前 `python scripts/build_release.py` 并上传 `dist/fiw2-v<ver>.zip` + `dist/SHA256SUMS.txt`。

## 目录速查

- `app/native/` — 13 个工具 + `common.py`（校验/日期/数字/输出）+ `xlsx.py`（Excel/CSV）+ `import_table.py` + `ocr.py`/`ocr_helper.py` + `bondtable_mapping.json`
- `app/server.py` — HTTP API（`/api/native/tools`、`/api/native/tool/<id>`、`/run`、`/sample`、`/ocr`、`/api/native/import` 等）
- `app/web/assets/app.js` + `style.css` — SPA 与设计系统；`renderNativeForm/renderNativeResult`
- `app/providers/`、`app/scenarios/`、`app/updater.py`、`app/storage.py`、`app/mcp_server.py`

## 加一个工具

1. 新建 `app/native/<id>.py`：定义 `SPEC`（`sections` 使用统一字段类型：text/textarea/number/date/select/bool/table/file/image/images）、`defaults()`、`sample()`、`run(payload)`。
2. 在 `app/native/__init__.py` 的 `_MODULES` 中按展示顺序加入模块名。
3. 在 `tests/test_native.py` 增加基准用例（含异常输入）。
4. 表格字段要支持导入时：列定义加 `aliases`，`table` 字段加 `**{"import": True}`。
5. 不需要改前端；如确需新交互，先扩展统一字段/结果能力，避免工具特例。

## 场景包

`app/scenarios/*.json`（随版本发布）或 `~/.fiw2/scenarios/*.json`（个人、更新不覆盖），`tool` 必须是上述 id。
