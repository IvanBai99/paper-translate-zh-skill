# PDF 处理与质量检查

本文档提供 `paper_tools.py` 和 `validate_math.cjs` 的具体用法、清单结构及交付前检查方法。脚本负责提取、裁图和结构检查；实际翻译及语义核对仍由执行者完成。

## 1. 环境与路径

以下示例使用 `python` 和 `node`。如果当前环境中的命令名称不同，请使用实际可用的解释器路径。

将下列变量替换为真实路径：

- `$SKILL_DIR`：Skill 根目录。
- `$PDF`：输入 PDF 文件。
- `$WORK`：临时工作目录。
- `$MD`：最终中文 Markdown 文件。

临时提取文件、清单和检查报告应放在工作目录，不要将其写入公开 Skill 仓库。

PDF 准备脚本依赖 Python 3、`pdfplumber` 和 `Pillow`。数学渲染检查需要 Node.js；完整渲染还需要可用的 `mathjax-full` 或 `@mathjax/src`，生成 PNG 预览时需要 `sharp`。

## 2. 提取 PDF 页面

```bash
python "$SKILL_DIR/scripts/paper_tools.py" prepare "$PDF" --work "$WORK" --columns 2
```

单栏论文使用 `--columns 1`。可通过 `--top-margin`、`--bottom-margin` 调整正文提取区域，通过 `--dpi` 调整页面图分辨率。

脚本生成：

- `page_XX.txt`：逐页完整文本。
- `cols_XX.txt`：按栏提取的文本。
- `page_XX.png`：页面图。
- `contact_XX.png`：联系表，每张最多包含 12 页。
- `inventory.json`：页面尺寸、图像矩形和图表标签候选。

先检查联系表，再按页核对文本和页面图。默认按栏提取时会排除页面顶部和底部的一部分区域；如果脚注、页眉附近的内容或正文落在这些区域，应同时检查完整页面文本和页面图。首页、跨栏标题、摘要、公式和图注需要特别核对。候选图表标签不等于完整图表清单。

## 3. 建立 manifest 清单

清单保存在工作目录中。章节标题应完整列出，排除页眉页脚。`equations` 只记录带原编号的公式；未编号公式不列入。

```json
{
  "source_pdf": "/absolute/path/Paper.pdf",
  "page_count": 3,
  "coverage": [
    {"page": 1, "status": "verified", "content": "题名、摘要和引言开头"},
    {"page": 2, "status": "pending", "content": "引言续和相关工作"},
    {"page": 3, "status": "pending", "content": "方法和实验部分"}
  ],
  "sections": ["## 摘要", "## 1 引言（Introduction）"],
  "equations": ["1", "2", "A.1"],
  "figures": [
    {"id": "1", "page": 1, "bbox": [48, 197, 564, 322], "file": "fig_01.png", "caption": "**图 1。**"}
  ],
  "tables": [
    {"id": "1", "caption": "**表 1。**", "columns": 4, "data_rows": 12}
  ],
  "algorithms": [
    {"heading": "**算法 1。**", "lines": 30},
    {"heading": "**清单 1。**", "format": "code", "lines": 58}
  ],
  "reference_count": 2,
  "references_heading": "## 参考文献（References）"
}
```

以上仅为结构示例，不代表实际论文数据。`coverage` 应覆盖 `1..page_count` 的每一页。确实没有公式、图表或算法时使用空数组；没有参考文献时将 `reference_count` 设为 `0`。只有完成原页核对后，才将相应页面的 `status` 设置为 `verified`。

算法默认检查表格首列的连续行号。使用 `"format": "code"` 时，脚本检查指定标题之后第一个完整代码围栏中的内容行数；空行计入，围栏本身不计。PDF 栏宽造成的视觉折行应还原为原始代码行。

## 4. 裁切图表

`bbox` 使用 PDF 点作为单位，原点位于页面左上角，顺序为 `[x0, top, x1, bottom]`。

```bash
python "$SKILL_DIR/scripts/paper_tools.py" crop "$PDF" \
  --manifest "$WORK/manifest.json" --assets "/path/Paper_cn.assets" --dpi 250
```

脚本会同时保留矢量与位图内容。默认可从 200–300 dpi 开始；细密曲线图可适当提高分辨率。每个裁切区域必须根据当前 PDF 页面实际核实，不要复用其他论文的坐标。

Markdown 中使用相对路径：

```markdown
![图 1：示意图](Paper_cn.assets/fig_01.png)

**图 1。** 中文图注。
```

逐幅检查裁图是否包含完整子图、坐标轴、图例、色条和标签；避免裁掉边缘，或误将附近正文、原英文图注重复带入。如果原文在子图之间穿插说明文字，可分别裁切并在清单中逐一登记。

## 5. Markdown 排版约定

- 中文正文段落顶格，不添加全角空格或半角空格作为首行缩进。
- 标题、列表、引用、表格和代码块按 Markdown 语法排版。
- 块公式使用 `$$...$$`；行内公式使用 `$...$`。保留原公式编号，必要时使用 `\tag{...}`。
- 不要为了视觉对齐在正文段落前加入空格；自然换行由 Markdown 渲染器处理。

可参考以下文档骨架：

```markdown
---
title: "论文中文题名"
author: "原始作者姓名"
typora-root-url: ./
---

# 论文中文题名

**Original English Title**

**原文：** [Paper.pdf](Paper.pdf)

> **译本说明（非原文）：** 翻译范围、单栏排版、原图英文保留等。

[TOC]

## 摘要

这里是摘要的第一段。

**方法概述。** 这里是包含行内粗体小标题的正文段落。正文仍然顶格。

$$
J(\pi)=\mathbb E\left[\sum_{t=0}^{T-1}\gamma^t r_t\right].
\tag{1}
$$

## 参考文献（References）

1. **中文题名：《中文题名》**。

   Original complete bibliographic entry, including authors, title and DOI.
```

原文使用其他参考文献编号体系时应保留原体系。结构检查脚本统计 Markdown 有序条目，但不会判断作者信息或书目信息是否准确。

## 6. 结构与数学检查

运行结构检查：

```bash
python "$SKILL_DIR/scripts/paper_tools.py" check "$MD" \
  --manifest "$WORK/manifest.json" --report "$WORK/structure_check.json"
```

运行数学源码检查及 MathJax 渲染：

```bash
node "$SKILL_DIR/scripts/validate_math.cjs" "$MD" \
  --node-modules "/path/to/node_modules" --out "$WORK/math" --png
```

如果当前环境没有 MathJax，先执行源码检查：

```bash
node "$SKILL_DIR/scripts/validate_math.cjs" "$MD" --out "$WORK/math-source" --source-only
```

数学脚本会忽略代码块、行内代码和转义美元号，检查未闭合的数学定界符、部分异常控制字符和常见 TeX 反斜杠转义损坏。它不能证明公式与原文数学含义一致。

发现缺失、错序或异常后应修复并重新检查。结构检查通过后，仍需人工比对表格数值和单位、算法行数、参考文献作者和题名，以及跨页 DOI/URL。使用 Typora 或其他 Markdown 编辑器时，抽查行内公式、带上下标的公式、表格中的数学表达式和带 `\tag{}` 的块公式。

MathJax 输出的 SVG 保留公式编号。生成 PNG 预览时，脚本会从待渲染表达式中移除 `\tag{}`，以避免通用栅格器因编号影响布局。
