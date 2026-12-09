# paper-translate-zh-skill

将学术论文 PDF 完整翻译为中文 Markdown 的 Codex Skill。重点保留论文结构、数学公式、图表、算法、参考文献和附录，并提供 PDF 页面提取、图表裁切和翻译结果检查工具。

## 功能

- 按原文顺序逐节翻译，不以摘要或改写代替全文翻译。
- 保留标题层级、公式内容与编号、表格结构、算法和附录代码。
- 提取 PDF 页面文本和页面图，辅助检查双栏排版、扫描页和跨栏内容。
- 按 PDF 页面坐标裁切完整图表，并使用相对路径链接图片资源。
- 通过清单检查页面覆盖、公式编号、图表、算法行数、参考文献数量和图片链接。
- 检查 Markdown 数学定界符和常见 TeX 源码问题。

## 项目结构

```text
paper-translate-zh/
├── SKILL.md
├── agents/
│   └── openai.yaml
├── references/
│   └── workflow.md
├── scripts/
│   ├── paper_tools.py
│   └── validate_math.cjs
├── .gitignore
└── README.md
```

## 安装

Skill 名称为 `paper-translate-zh`。安装目录名应与 `SKILL.md` Frontmatter 中的 `name` 一致。

### Windows PowerShell

```powershell
$skillDir = Join-Path $HOME ".codex\skills\paper-translate-zh"
New-Item -ItemType Directory -Force -Path (Split-Path $skillDir) | Out-Null
git clone https://github.com/IvanBai99/paper-translate-zh-skill.git $skillDir
```

### macOS / Linux

```bash
mkdir -p ~/.codex/skills
git clone https://github.com/IvanBai99/paper-translate-zh-skill.git ~/.codex/skills/paper-translate-zh
```

如果你使用自定义的 `CODEX_HOME`，请将仓库放到 `$CODEX_HOME/skills/paper-translate-zh`。安装后如未被识别，可重启 Codex 或重新加载 Skill 列表。

## 使用

在 Codex 中提供论文 PDF，并明确提出全文翻译需求，例如：

```text
$paper-translate-zh
请将这篇论文完整翻译为中文 Markdown，保留公式编号、原图、表格、算法、参考文献和附录。
```

默认中文正文段落顶格，不添加首行缩进。用户可以在具体任务中指定输出语言、翻译范围、命名规则或其他排版要求。

## 依赖

PDF 提取与图表处理：

- Python 3
- `pdfplumber`
- `Pillow`

安装：

```bash
python -m pip install pdfplumber Pillow
```

数学源码检查需要 Node.js。MathJax 渲染需要当前环境已有 `mathjax-full` 或 `@mathjax/src`；生成 PNG 预览还需要 `sharp`。数学检查为可选步骤，缺少 MathJax 时仍可使用源码检查模式。

## 常用命令

准备 PDF 页面材料：

```bash
python scripts/paper_tools.py prepare path/to/paper.pdf --work path/to/work --columns 2
```

检查翻译结构：

```bash
python scripts/paper_tools.py check path/to/paper_cn.md --manifest path/to/work/manifest.json --report path/to/work/structure_check.json
```

检查数学源码：

```bash
node scripts/validate_math.cjs path/to/paper_cn.md --out path/to/work/math-source --source-only
```

图表裁切、清单格式和完整检查流程见 [references/workflow.md](references/workflow.md)。

## 说明与限制

- 本 Skill 提供工作流程和辅助脚本；翻译质量仍需逐页对照原文检查。
- PDF 提取结果可能受双栏布局、扫描质量、字体编码和图表结构影响，不能仅凭自动提取文本判断内容完整。
- 结构检查和数学源码检查不能代替人工核对语义、数学含义、表格数值和参考文献。
- 不会自动联网获取缺失的论文内容，也不会擅自补齐未提供的附录或补充材料。

## 隐私与公开发布

公开仓库只应包含通用 Skill 指令、工作流程文档和辅助脚本。不要提交个人论文 PDF、论文译文、私有数据、访问令牌、API Key、密码或本地工作目录信息。`.gitignore` 已排除常见论文输入、翻译输出和中间产物，但发布前仍应检查待提交文件。

## 许可证

当前仓库未附带开源许可证。添加许可证前，其他人不应默认将本项目视为可自由复制、修改或再分发的软件。
