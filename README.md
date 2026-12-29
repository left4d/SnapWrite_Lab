<!--
 * @Author: left4d 3190836003@qq.com
 * @Date: 2026-07-13 20:38:37
 * @LastEditors: left4d 3190836003@qq.com
 * @LastEditTime: 2026-07-22 02:45:05
 * @FilePath: \undefinedf:\code\Python code\Lab_handright\lab_latex_js\readme.md
 * @Description: 这是默认设置,请设置`customMade`, 打开koroFileHeader查看配置 进行设置: https://github.com/OBKoro1/koro1FileHeader/wiki/%E9%85%8D%E7%BD%AE
-->
# 手写模拟实验室 (SnapWrite Lab)

基于飞桨 PaddleOCR 和 MathJax 构建的手写字生成器。本项目能够自动识别图片内容并批量生成对应的手写体图片，支持复杂公式识别与渲染，轻松解决抄写需求

---

## 核心特性

* <a id="recognition"></a>**识别**
  * 可选 AI 图片识别，支持 OpenAI Chat Completions 和 Anthropic Messages 兼容接口。
  * 使用飞桨文本、公式、版面识别模型
    * 项目支持的模型可以在[此处](https://www.paddleocr.ai/main/version3.x/module_usage/formula_recognition.html)下载[reference:3][reference:4]。
  * 自动从图片中提取正文、独立公式、行内公式与代码块并智能融合。支持混合文本与公式的智能拆分及稀疏公式恢复
  * 支持 GPU 硬件加速（CUDA）
* **渲染**
  * 提供大量参数精细控制手写效果，包含全局斜体、行基线波浪、字符级网格变形及墨水晕染等
    * 详细的参数说明和调参建议，请参阅：[PARAMETERS.md](PARAMETERS.md)
  * 利用常驻的 Node.js 服务（MathJax）将 LaTeX 公式高质量转换为 SVG 并完美嵌入排版
  * 渲染时随机从字体库（ttf_library/Writer_x/）中选取字形，使同一字符呈现不同写法，极具真实感
---

##  快速开始

### 1. 安装 Node.js
任意版本均可，推荐使用 24.17.0（作者当前版本）。

### 2. 可选：安装 GPU 加速支持
- CUDA Toolkit 11.8（**注意**：当前 release 与 11.x 强绑定，请勿使用 12.x）
- cuDNN 对应 CUDA 11.x 的版本，推荐 v8.9

### 3. 启动手写生成器
下载并解压本项目，双击运行 `main.exe` 即可。  
若希望通过 Python 源码启动，请参考下方的【手动启动】说明。

### 4. 可选：下载模型
如果你希望使用下拉列表里面的其他模型，可以在[**核心特性**的**识别处**](#recognition)的网址下载模型，并放到 `/models` 文件夹处。
---

## 使用 AI 识别

1. 打开「高级配置 → 手写高级 → 图片识别接口」。
2. 选择服务商支持的协议，填写 API 地址、支持图片输入的模型 ID 和 API Key。可填基础地址（如 `https://example.com/v1`）或完整接口地址（以 `/chat/completions` 或 `/messages` 结尾）。仅填域名时自动补上 `/v1`。远程服务需使用 HTTPS，本机可使用 `http://localhost:8080/v1` 并留空密钥。
3. 在创作大厅的「批量图片 OCR」中选择图片文件夹，点击「AI 识别」，核对目录、接口和模型后点击「发送图片并识别」。程序逐张发送目录中的 PNG、JPG、JPEG 图片，可能产生服务费用，请确认图片可以交给该服务处理。配置仅在当前窗口保留，不写入参数预设。「本地识别」仍走 PaddleOCR 流程。

AI 模式跳过本地文字、版面和公式模型，按阅读顺序把文字、行内公式和独立公式写入 `ocr_temp/数字_sum.json`，继续使用原来的字体、MathJax 和排版设置。识别失败时任务停止，可在终端查看出错的图片编号和原因。下次批量处理会清空 `ocr_temp`。建议先用单张图片检查公式和符号的准确性。

## 表格识别与绘制

两种识别方式都会自动处理规则表格。程序在 `_sum.json` 中使用 `content_type: "table"`，按行将单元格存入 `metadata.rows`。绘制时使用当前手写字体和墨色，长内容自动折行，长表格按行分页。

* **本地识别**使用 PaddleOCR 的文字框和 OpenCV 提取清晰的横竖网格线。对于版面模型标为表格的无框区域，仅在各行列数一致且对齐时重建表格，否则保留普通识别结果。无需额外下载表格模型。
* **AI 识别**支持表内用 `$...$` 标注的 LaTeX 公式。表格有空白单元格时会保留位置。

当前按矩形网格绘制，暂不还原合并单元格、斜线表头或原表样式。倾斜、断线或多行交错的表格可能需要人工核对。

## 手动启动（源码运行）

如果你希望从源码运行，请确保以下环境已就绪：

- **Node.js**：任意版本
- **Python**：3.8 ~ 3.11（推荐 3.11）
- **CUDA Toolkit**（GPU 加速）：11.8 或 12.6
- **cuDNN**（GPU 加速）：v8.9.x


### 安装 Node.js 依赖
由于 GitHub 仓库不包含 `node_modules` 文件夹，请先在项目根目录下执行以下命令，自动安装 MathJax 服务所需的依赖：
```bash
npm install
```

### 安装 Python 依赖

#### 安装 PaddleOCR
```bash
pip install paddleocr==3.6.0
```

#### 安装 PaddlePaddle（根据硬件选择）

**仅使用 CPU：**
```bash
python -m pip install paddlepaddle==3.2.0 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/
```

**使用 GPU（CUDA 11.8）：**
```bash
python -m pip install paddlepaddle-gpu==3.2.0 -i https://www.paddlepaddle.org.cn/packages/stable/cu118/
```

**使用 GPU（CUDA 12.6）：**
```bash
python -m pip install paddlepaddle-gpu==3.2.0 -i https://www.paddlepaddle.org.cn/packages/stable/cu126/
```
#### 安装其他依赖
```
python -m pip install -r requirements.txt
```
### 下载模型 & 字体文件
源码版本不包含模型和字体，你可以在[此处](https://www.paddleocr.ai/main/version3.x/module_usage/formula_recognition.html)下载所有需要的模型
字体文件的命名格式为ttf_library/Glyph_x.ttf，多字形文件在ttf_library/Writer_x/MultyGlyph_y.ttf
```字体库目录结构
.  # ttf_library
├── Writer_1
    ├── MultyGlyph_1.ttf
    └── MultyGlyph_2.ttf
├── Writer_2
    ├── MultyGlyph_1.ttf
    └── MultyGlyph_2.ttf
├── Glyph_1.ttf
└── Glyph_2.ttf
```
### 启动程序
在项目根目录下执行：
```bash
python main.py
```

---

##  目录结构说明

```Plaintext
/
├─ app/                  # GUI API、启动入口、任务与后台业务服务
│  └─ services/          # OCR、渲染、配置、输出、图片工作区
├─ common/               # 数据模型、几何、文本、公式、图像与路径工具
├─ config/               # 不触发模型或 UI 初始化的默认配置
├─ ocr/                  # OCR 入口与拆分后的后处理/公式识别/融合流水线
│  ├─ formula_rec/
│  └─ merge/
├─ handwriting/          # 手写生成核心、排版引擎和公式渲染
│  ├─ formula_render/
│  └─ render/
├─ web/                  # 完整前端 HTML/CSS/JS 与静态 vendor CSS
├─ scripts/              # 检查及显式文件维护工具
├─ tests/                # 无模型依赖的单元与集成冒烟测试
├─ main.py               # 原桌面入口兼容层
└─ render_server.js      # 常驻 MathJax SVG 服务
```
---

##  注意事项

1. 运行后首次生成或切换模型时，程序需加载模型文件，请耐心等待。
2. 推荐使用虚拟环境（如 `venv` 或 `conda`）管理 Python 依赖，避免冲突。

##  代码检查与测试

项目内置了完备的质量检查脚本，涵盖 Python 编译、运行时全局符号审计、JS 语法检查及冒烟测试：
```
python scripts/run_checks.py
```

目前字体和多字形字体文件比较少，之后不定期更新

**Enjoy handwriting!** 
