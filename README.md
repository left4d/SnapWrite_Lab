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

目前字体和多字形字体文件比较少，Glyph_1.ttf和Glyph_2.ttf实际上是同一个字体，寻找风格相近的字体比较麻烦，之后不定期更新

**Enjoy handwriting!** 