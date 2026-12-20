# OCR 引擎说明（v0.5.0）

> 工作台的 OCR 只服务于**投标簿记 / 报价要素的截图识别**，属于可选能力；核心 13 个原生工具、决策工作流及文本/表格路径在没有 OCR 引擎时照常使用。

## 1. 支持的引擎

| 引擎 | 来源 | 许可/费用 | 安装 | 默认适用 | 说明 |
|---|---|---|---|---|---|
| **Apple Vision** (`vision`) | macOS 10.15+ 系统自带 Vision.framework（`VNRecognizeTextRequest`，accurate 模式） | 系统自带，免费 | **免安装**（经 `/usr/bin/osascript` 调用 JXA 辅助脚本 `app/native/ocr_vision.js`） | macOS：`auto` 模式首选 | 中文/英文/数字识别稳定；使用 CoreImage 做顶部裁剪、反色、对比度、缩放预处理；不依赖 Python 包、Xcode/CLT 或联网模型下载 |
| **RapidOCR** (`rapidocr`) | 开源 Apache-2.0；在 ONNX Runtime 上运行 PaddleOCR 的 PP-OCR 深度模型（`rapidocr-onnxruntime` 1.4.4） | 开源免费 | 可选 Python 环境：`python3 scripts/setup_envs.py --env ocr`（或离线 wheelhouse；也可 `FIW2_OCR_PYTHON` 指向已有环境） | 非 macOS，或 macOS 上需要离线开源引擎/表格框线检测 | 跨平台、离线；同时提供 OpenCV 表格框线检测用于表格重建 |

> 选型理由：Apple Vision 是 macOS 自带、零安装、中文识别质量好的方案；开源侧选择 RapidOCR 是因为它封装了口碑与中文效果都处于第一梯队的 PaddleOCR PP-OCR 模型，同时用 ONNX Runtime 保持安装体积与依赖远小于完整 PaddlePaddle 框架。Tesseract 的中文效果通常弱于 PP-OCR 且需要额外语言包，本版本未集成（后续可作为第三引擎扩展）。

## 2. 选择逻辑与配置

优先级：

1. 环境变量 `FIW2_OCR_ENGINE`：`auto` / `vision` / `rapidocr`
2. 用户设置 `~/.fiw2/settings.json` 的 `ocr.engine`（工作台 **设置 → OCR 截图识别** 下拉框）
3. 默认 `auto`

解析规则：

- `auto`（推荐）：macOS 上优先 **Apple Vision**，其不可用时回退 **RapidOCR**；Windows/Linux 上使用 RapidOCR。
- `vision`：只使用 Apple Vision；非 macOS 上返回“Apple Vision 仅 macOS 可用（当前平台：…）”。
- `rapidocr`：只使用 RapidOCR；未安装环境时返回 RapidOCR 未就绪及安装命令。
- 任何选项不可用都会在设置页显示具体原因；无可用引擎时，截图识别按钮提示未就绪，其余功能不受影响。

设置页操作：**设置 → OCR 截图识别 → 识别引擎** 下拉选择，保存后立即生效并刷新可用状态；也可在终端用 API：

```bash
# 查询（返回 native.ocr：configured / engine / engines[] / options[] / available / error）
curl -s http://127.0.0.1:8790/api/settings

# 切换（auto / vision / rapidocr；非法值返回 HTTP 400）
curl -s -X POST http://127.0.0.1:8790/api/settings \
  -H "Content-Type: application/json" -d '{"ocr":{"engine":"vision"}}'
```

也可用环境变量临时覆盖（优先级最高）：

```bash
FIW2_OCR_ENGINE=vision   # 或 rapidocr / auto
```

## 3. 可选安装 RapidOCR（开源引擎）

macOS 自带 Apple Vision 时，截图识别**不需要安装任何 OCR 依赖**。只有想使用 RapidOCR、在非 macOS 使用，或希望启用 OpenCV 表格框线检测时才需要：

```bash
cd ~/fixed-income-workbench-v2
python3 scripts/setup_envs.py --env ocr      # 建 ~/.fiw2/runtime/envs/ocr 并安装 requirements/ocr.txt
```

- 依赖固定版本（`requirements/ocr.txt`）：`rapidocr-onnxruntime==1.4.4`、`onnxruntime==1.17.3`、`opencv-python==4.10.0.84`、`numpy==1.26.4`、`pillow==11.3.0`。
- 解释器探测顺序：`FIW2_OCR_PYTHON` → `<FIW2_HOME>/runtime/envs/ocr` → 旧开发环境 → `sys.executable`；`ocr_helper.py --check` 返回 `{"ok": true, "engine": "rapidocr"}` 才算可用。
- 离线环境可参考 `docs/ENV.md` 的 wheelhouse 流程。
- 表格框线：Apple Vision 自己不做框线检测；若同时安装了 RapidOCR 环境，`ocr.py` 会调用 `ocr_helper.py` 的 `grid_only` 模式（仅 OpenCV 检测横竖线，不跑 RapidOCR 推理）以提升表格重建质量；未安装时按文字坐标聚类重建并提示核对。

## 4. 实现结构

- `app/native/ocr.py`（标准库）：引擎注册表（`vision` / `rapidocr`）、配置读取（环境变量 + settings）、可用性探测与缓存、`status()` / `resolve()`、`run_image(..., engine=None)`、按引擎分派执行；预处理统一为 `crop_top_ratio / invert / autocontrast / scale`。
- `app/native/ocr_vision.js`（JXA）：`CIImage` 加载图片 → CoreImage 裁剪/反色/对比度/缩放 → `VNImageRequestHandler` + `VNRecognizeTextRequest` 识别中英文 → 输出像素坐标框 `{text,x0,y0,x1,y1,score}`（与 RapidOCR 结果同一坐标系和字段）。
- `app/native/ocr_helper.py`（可选 RapidOCR 环境）：Pillow 预处理 + RapidOCR 文本框；OpenCV 表格框线检测（`grid: {rows, cols, bbox}`）；新增 `grid_only` 供 Vision 路径借用框线检测。
- `app/native/bidbook.py` / `quoteline.py`：结果中返回实际引擎名：`ocr: {engine: "Apple Vision" | "RapidOCR", engineId: "vision" | "rapidocr", ...}`。
- 服务端：`GET /api/settings`、`GET /api/native/tool/{bidbook|quoteline}` 返回完整 OCR 状态；`POST /api/settings` 支持 `{ocr:{engine}}` 校验保存并清缓存。
- 前端设置页：引擎下拉框、当前生效引擎、各引擎可用/不可用原因与 RapidOCR 安装提示。

## 5. 实测记录（Sonoma 14.8.9，2026-12-20）

合成投标表图片（1240×380，4 列×3 行含表头）：

- `auto` 解析为 **Apple Vision**，`ocr.status()` 显示 Apple Vision 可用、RapidOCR 可用；
- Vision 返回 **12 个文本框**；检测到表格网格 **4 行线 / 5 列线**（借用已装 RapidOCR 环境的 OpenCV）；`bidbook.ocr_table` 重建 **2 行**，`ocr.engine = "Apple Vision"`，`warnings = []`，识别结果 `26TESTMTN001`（2.35% / 1.77 / 2.00）、`26TESTMTN002`（2.38% / 1.55 / 3.10）；
- `crop_top_ratio=0.5, invert, autocontrast, scale=1.2` 预处理路径：Vision 输出 1488×228 图像与 4 个文本框；
- 设置 `FIW2_OCR_ENGINE=rapidocr`：返回 `engine="RapidOCR"`，同样重建 2 行且无警告；
- 单元测试：`tests/test_ocr_engines.py` 10 条，全套 **131 条**通过（WSL Python 3.11）。

## 6. 限制

- Apple Vision 仅 macOS 可用；非 macOS 需要 RapidOCR 可选环境。
- OCR 精度受截图清晰度/缩放/反光影响；无框线表格走文字聚类回退，需在可编辑表格中核对。
- RapidOCR 模型首次加载需要数秒；Vision 调用系统服务，无需下载模型。
- OCR 全程在本机处理，不上传图片；但系统 Vision 服务由 macOS 管理，行为受系统版本影响。
