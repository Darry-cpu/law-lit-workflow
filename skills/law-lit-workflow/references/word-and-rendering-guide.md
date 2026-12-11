# Word 生成、版式清理与渲染验收指南（P9 / P9.4 / P9.5 按需参考）

本文件规定法学论文 `.docx` 原生页下注生成、加粗与颜色规范、PDF 渲染看图验收路径及 Windows PowerShell 编码注意事项。

---

## 一、法学论文 Word 版式与原生页下注规范（默认主线）

中文法学期刊默认采用**每页页底脚注（页下注）**，**不设文末「参考文献」列表**。

1. **为什么必须走 `scripts/md2docx.py`**：`python-docx` 原生不提供脚注 API。`md2docx.py` 在按中文法学排版惯例（A4、正文宋体小四、1.5 倍行距、首行缩进 2 字符、标题黑体纯黑、法条块引用 `> ` 仿宋左右缩进、Markdown 表格转学术三线表）生成主体文档后，会自动注入 OOXML 真脚注四要件：
   - `word/footnotes.xml`（含 `separator`、`continuationSeparator` 与全部脚注条目，宋体小五 9pt）
   - `[Content_Types].xml` 的 `footnotes+xml` Override 声明
   - `word/_rels/document.xml.rels` 的 `relationships/footnotes` 关系项
   - `word/styles.xml` 的 `FootnoteReference`（上标）与 `FootnoteText` 样式，以及正文中的 `<w:footnoteReference w:id="n"/>`
2. **黑体标题不叠加 `bold=True`（防伪粗体发虚）**：中文字体「黑体」本身即具粗笔画权重；在 Word/WPS 中若再叠加 `w:b` 加粗属性，渲染出的笔画会发虚粘连。`md2docx.py` 默认对文题、各级标题及「摘要：」「关键词：」标签使用**黑体 + `bold=False` + 纯黑 `RGBColor(0,0,0)`**（彻底消除 `python-docx` 默认 Heading 的主题蓝色）。
3. **正文零加粗纪律**：除「`**摘要**：`」「`**关键词**：`」（兼容冒号在 `**` 内外两种写法）外，正文与段内小标题（「其一，……」「（一）……」后接正文）一律不加粗。进入 P9.4 时先对另存稿运行 `scripts/stripbold.py`，再运行 `scripts/md2docx.py` 与 `scripts/docxcheck.py`。

---

## 二、docx → PDF → 图片渲染验收（P9.5 必做）

纯文本检查无法发现页底脚注错跑文末、标题主题蓝、页面断行异常等视觉缺陷，交付前必须将 `.docx` 转为 PDF 并逐页渲染成 PNG 检查：

### 路径 A：LibreOffice 无头转换（跨平台首选）

```powershell
$soffice = if ($env:MIMO_SOFFICE -and (Test-Path $env:MIMO_SOFFICE)) { $env:MIMO_SOFFICE } else { "soffice" }
& $soffice --headless --norestore --convert-to pdf --outdir "<输出目录>" "<文档.docx>"
```

### 路径 B：WPS / Word COM 自动化（Windows 备用，LibreOffice 缺失或报 DLL 错误时使用）

```powershell
# 操作前先清理可能挂死的残留后台进程（注意先确认用户未打开未保存文档）
$app = $null
try {
    $app = New-Object -ComObject KWPS.Application
} catch {
    $app = New-Object -ComObject Word.Application
}
$app.Visible = $false
$doc = $app.Documents.Open("<文档绝对路径.docx>", $false, $true)
$doc.ExportAsFixedFormat("<输出绝对路径.pdf>", 17)  # 17 = wdExportFormatPDF
$doc.Close(0)
$app.Quit()
```

### PDF 渲染出图

```powershell
python -m pypdfium2 render "<输出绝对路径.pdf>" -o "<图片目录>" --scale 2
```
（或使用本机已装的 `pypdfium2_cli` / `pdf2image` / 直接用多模态 `read_file` 读取生成的 PDF 或 PNG 逐页目视核验：①脚注确实位于当页底部且有分隔短线；②各级标题均为纯黑而非蓝色；③正文无字面 `**`、`####`、`[^1]` 残留；④三线表与块引用缩进正常。）

---

## 三、Windows PowerShell 与文件锁常见排坑

1. **UTF-8 编码铁律**：所有 Python 脚本均通过参数 `-o` 或文件参数以 `encoding="utf-8"` 直接落盘，**严禁在 PowerShell 5.1 中使用 `>` 重定向保存脚本输出**（会被写成 UTF-16 LE 导致后续脚本 `UnicodeDecodeError`）；PowerShell 读取文本一律带 `Get-Content -Encoding UTF8`。
2. **避免命令行内嵌中文弯引号与复杂正则**：在 Windows PowerShell 5.1 中，`python -c "...“中文”..."` 极易因弯引号吞噬触发 `ParserError`。凡涉及中文标点或正则的批处理，一律写入 `.py` 脚本文件执行，或显式调用 PowerShell 7（`pwsh.exe`）。
3. **文件占用锁（`PermissionError`）**：写入 `.docx` 报权限错误时，说明该文件正在 WPS/Word 或预览窗格中打开；先提示用户关闭或另存新文件名，切勿强行覆盖用户正在手工批注的文档。

---

## 四、特殊附录：文末参考文献 `[1]` 交叉引用体例（仅跨学科/社科尾注制期刊启用）

> [!WARNING]
> **默认法学论文严禁启用本节！** 法学期刊使用页下注（`md2docx.py`），不设文末「参考文献」列表。**仅当用户明确指定投稿目标为采用 GB/T 7714 文末顺序编码制 `[1]` 且要求正文角标可点击跳转的跨学科/社科管理类期刊时**，才使用以下 WPS COM 原生域步骤：

1. 文末参考文献条目用 `ListFormat.ApplyNumberDefault()` 自动编号，级别格式设为 `lvl.NumberFormat = '[%1]'`；
2. 每条文献添加书签 `doc.Bookmarks.Add('ref1', rng)`；
3. 正文角标定位必须用 `Find.Execute` 收集全部 `(start, end, n)` 后**从后往前**替换（严禁用 Python 字符串偏移量直接代入 `Range.Start`，隐藏域字符会导致位置错位截断汉字；从后往前替换可防止新插入的 `[1]` 域结果被重复命中死循环）；
4. 用 `doc.Fields.Add(rng, 3, 'ref1 \n \h', False)` 插入 `wdFieldRef` 域（`type=3` 自带 `REF`，域代码**不得**再写 `REF` 前缀；`\n` 只显示编号与 `\h` 超链接跳转缺一不可）；
5. **必须先 `doc.Fields.Update()`，再设 `field.Result.Font.Superscript = True`**（顺序颠倒则上标会被域刷新清除）。
