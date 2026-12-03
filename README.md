# HumanPPT V1.0

**本地运行的演示设计工作室。**  
输入主题、参考资料和风格，自动完成研究、叙事、版式、插画、HTML 演示和可编辑 PPTX。

> 这是一个可运行的本地产品原型，不是云端服务。
> Qwen、MOSS 和 LibreOffice 都在本机运行；模型权重不随仓库或便携包分发。

## 快速开始（Windows）

1. 从 [Releases](https://github.com/yinque91/humanppt/releases) 下载 `HumanPPT_portable.zip`。
2. 解压到**可写目录**，例如：

   ```text
   D:\HumanPPT\
   ```

   不要只把 `HumanPPT.exe` 单独拖出来；它需要同目录的 `assets`、`office`、`_internal`。

3. 双击：

   ```text
   HumanPPT\HumanPPT.exe
   ```

4. 第一次启动，点右上角 **本地模型设置**，绑定本机已有模型：
   - Qwen GGUF
   - Qwen 视觉投影 `mmproj` GGUF
   - `llama-server.exe`
   - MOSS 根目录（内有 `sd\sd-cli.exe` 和 `models\`）
   - LibreOffice 通常会自动找到便携包内的 `office\program\soffice.exe`

5. 回到主界面：

   ```text
   填写主题 → 选择页数 → 选择风格 → 新建并生成
   ```

6. 生成完成后可以：
   - **打开 HTML 预览**：浏览器里全屏演示，方向键翻页
   - **导出到桌面**：直接得到可编辑 PPTX
   - **导出 PPTX**：选择保存位置

## 模型要求

程序复用本机已有模型，不下载模型权重：

```text
Qwen 文本/视觉理解：
  Qwen3-VL-4B-Instruct-Q4_K_M.gguf
  mmproj-Qwen3VL-4B-Instruct-Q8_0.gguf

MOSS：
  MOSS-Image-SFT-Q4_K_S.gguf
  + Qwen3.5-9B 文本编码器、VAE、tokenizer
```

默认路径见 [config.example.json](config.example.json)。不同电脑的路径在软件内重新选择即可。

### 8 GB 显存建议

```text
MOSS 后端：vulkan
MOSS 步数：8
分辨率：512×512
```

Qwen 与 MOSS 顺序加载。不要同时开浏览器、Steam 等占显存程序。

如果 Vulkan 不稳定：

```text
MOSS 后端：cpu
MOSS 步数：8–15
```

## 联网研究

界面上勾选 **联网研究** 后，程序尝试：

```text
Bing RSS
DuckDuckGo HTML
SearXNG（可在设置中替换）
Crossref 作者摘要
```

优先教育、政府、机构、DOI 来源；抓不到正文时使用带标记的搜索摘要：

```text
搜索摘要 · 未核验全文
```

摘要只是线索，正式引用必须打开原文核对。程序不会在无资料时伪造引用。

## 风格与素材

内置 49 项风格参数，支持自由组合，例如：

```text
宋代水墨 + 极简主义
萌系猫咪 + 专业商务
赛博朋克 + 商务报告
少女风 + 杂志编辑
```

视觉体系包含：

```text
print      艺术画册 / 版画 / 萌系
report     专业报告 / 商务
folio      水墨 / 古风 / 学术
editorial  杂志编辑
```

HTML 版本使用 [html-ppt-skill](https://github.com/lewislulu/html-ppt-skill) 的 MIT 版式语言和运行时；PPTX 版本保持文字、表格、图表、形状可编辑。

## 输出

每个项目目录包含：

```text
project.json
presentation.pptx
preview/001.png ...
render-check.json
html/index.html
html/base.css
html/custom.css
html/runtime.js
html/media/
```

HTML 演示支持键盘方向键翻页和页面过渡；PPTX 可直接用 PowerPoint/WPS 打开编辑。

## 开发与构建

```powershell
cd work/src
python -m venv .build-env
.\.build-env\Scripts\python.exe -m pip install -r requirements.txt
.\.build-env\Scripts\python.exe -m PyInstaller --noconfirm --windowed --onedir `
  --name HumanPPT --collect-data pptx --collect-all pypdfium2_raw app.py
```

构建后把 `assets\` 和已解压的 LibreOffice `office\` 复制到 `dist\HumanPPT\`。

## 数据与训练

- 96 张 Met Open Access 公共领域艺术作品
- 6 张非商用角色参考图
- 92 页 CC BY 4.0 人类 PPT 版式记录
- 5 类艺术配色风格族
- 69/23 小样本 rank-4 版式 LoRA；holdout accuracy 约 0.61

这**不是**一个已经完成人类审美微调的大模型。当前版式和配色是模板/规则/小样本适配的组合，不能声称达到专业设计师定稿水平。

## 已知限制

- 模型权重不随包分发，首次使用必须绑定本机模型。
- 8 GB 显存下 MOSS 和 Qwen 需要顺序加载；CPU 生图较慢。
- 联网搜索依赖外部网络；断网时会退到本地资料或明确提示。
- 网络角色图片仅用于非商用参考；正式比赛/发布前请确认授权。
- 示范人物“林禾”为虚构人物，个人经历、成绩和获奖均为占位，正式参赛必须替换。
- PDF 扫描件需要先 OCR；复杂图表和特殊字体仍建议人工检查。

## 第三方与许可

- `html-ppt-skill`：MIT，见 `THIRD_PARTY_NOTICES.md`
- LibreOffice：MPL/LGPL，便携包内附带
- Open Science Training Initiative 课程幻灯片：CC BY 4.0
- Met Open Access 艺术作品：公共领域，来源保留在 `assets/aesthetic_index.json`
- 角色参考图：来源页面提供，仅用于非商用参考

## 目录

```text
HumanPPT_source/     源代码
HumanPPT_portable.zip 发布包（GitHub Releases）
config.example.json  模型配置示例
使用说明.md           通用使用说明
THIRD_PARTY_NOTICES.md
```
