# P9.4/P9.5 法学语言校对、独立语义复核与四方哈希交付闭环指南（按需参考）

本文件为 `law-lit-workflow` 阶段 **P9.4 与 P9.5** 的权威执行规程。本阶段**只做内容保真、语言校对与安全交付，不包含任何针对检测器的规则**；默认自动完成「保留原稿 → 另存润色 → 双稿脚本核对 → 独立语义复核 → 自动修复/局部回退 → 全新原子导出 Word → 四方 SHA-256 绑定验放」，**正常只交付最终一份完整 Word，不向用户展示差异表，也不要求逐条确认**。

---

## 一、默认全自动静默闭环（6 步铁律）

1. **保留 P9 原稿，另存润色稿（路径同源硬防线）**
   - P9 原稿全程只读；润色稿另存为 `output/<论文名>_润色版.md`；
   - 任何输出路径（润色稿、Word、绑定清单、校对记录）**严禁以任何路径写法（相对路径、大小写变体）或链接（符号链接、硬链接、目录联接）指向原稿同一物理文件**，`fidelitycheck.py`、`md2docx.py` 与 `gatecheck.py` 均自动拦截。
   - 若论文含特定当事人，建议在原稿保留不可见标记 `<!-- parties: 甲公司, 乙公司, 张某 -->`（导出 Word 自动剥离不显示）。
2. **克制的法学语言校对（不为改而改）**
   - 仅处理确有问题的表达：清工程黑话、硬禁用词（`界分`/`生成链条`）、模糊归因点名具体学者、消英文直译双破折号/被动腔、规范标点与加粗（`stripbold.py` / `fixquotes.py`）。原文已准确通顺的句子不动，严禁为过检删内容。
3. **双稿脚本核对 ＋ 独立语义复核（二者缺一不可，脚本不能代替语义复核）**
   - **第一步（双稿机械比对）**：
     ```powershell
     python "<技能目录>/scripts/fidelitycheck.py" "<原稿.md>" "<润色稿.md>" --report "output/<论文名>_校对记录.md"
     ```
     脚本会打印当前原稿与改稿的 `SHA-256` 校验值，并按对应段核对法条块引用、条号、案号、引文、脚注及所在句位次、金额与当事人绑定、日期、数字、已标记当事人及规范模态/例外/条件/否定锚点。
   - **第二步（独立语义复核）**：派独立复核者（建议用独立子代理）**直接同时阅读原稿与改稿全文/对应段**，检查以下五项法律语义是否发生任何隐性改变：
     1) `obligation_intensity`（义务强度：如「应当」改「可以」、强行性规范改倡导性）；
     2) `applicability_conditions`（适用条件：要件增减、门槛松紧、因果关系边界）；
     3) `exceptions`（例外/但书：如「除法律另有规定外」改「除合同另有约定外」、扩大或缩小豁免范围）；
     4) `negation_scope`（否定范围：否定对象偏移、双重否定误反转）；
     5) `subjects_and_parties`（主体与当事人：义务主体、权利主体、裁判主体或诉讼当事人错位，以及原论证结论是否偏移）。
   - 复核结果写入 `output/<论文名>_语义复核.json`（标准结构见第二节），必须绑定当前原稿与最终 Markdown 的实时 `SHA-256`；**缺失、过期（改稿后未重审）或 `verdict != "PASS"` 一律禁止放行**。
4. **自动修复、局部回退与重查**
   - 机械核对或语义复核发现问题，立即自行修复（上限 **2 轮**）；
   - **拿不准是否等义、段落无法对齐，或重试后仍不过的句/段（必要时整节），运行 `fidelitycheck.py --auto-rollback`（可加 `--rollback-blocks B3` / `--rollback-sections S2`）恢复原稿原文**，随后重跑 `fidelitycheck.py` 与**独立语义复核**（更新复核 JSON 中的 `revised_sha256` 与 `verdict`），再运行 `stripbold.py` 与 `fixquotes.py`（注意：`stripbold.py` / `fixquotes.py` 若改动了 Markdown 字节，须先跑完再做最终语义复核以保证 `revised_sha256` 精确匹配！）。
5. **全新原子导出 Word ＋ 内容逐段核验 ＋ 四方 SHA-256 绑定（P9.5 唯一放行口）**
   ```powershell
   python "<技能目录>/scripts/gatecheck.py" "<复核稿.md>" "<最终.docx>" --original "<原稿.md>" --review "<语义复核.json>" --min-chars 2000
   ```
   - `gatecheck.py` **不复用旧 Word**：先全部通过语义复核绑定与 5 道 Markdown 门控，再从复核通过的 Markdown **全新导出到同目录临时 `.docx`**，用 `docxcheck.py --source-md` 核对导出件的正文段落、表格单元格、脚注文本与引用精确位置，再次校验输入哈希未变后才原子替换 `<最终.docx>`，并写入四方绑定清单 `<最终.docx>.manifest.json`（绑定原稿、最终 Markdown、语义复核记录与交付 Word 四个 SHA-256）。
   - **失败零损伤**：任何一步失败，立即清理临时文件，**原稿与上次已合格的 Word 均原封不动**。
   - **P9.5 二次修改规则**：若验收后正文又有任何改动，必须重新执行语义复核、重新跑 `gatecheck.py` 导出并重新验收。
6. **最终交付前防替换复验**
   - 正式交付前执行：
     ```powershell
     python "<技能目录>/scripts/gatecheck.py" --verify-delivery "<最终.docx>.manifest.json"
     ```
     若验完后的 Word 被替换或 Markdown 被改动，校验值不匹配立即阻断交付。

---

## 二、独立语义复核记录 JSON 契约（`output/<论文名>_语义复核.json`）

```json
{
  "schema_version": 1,
  "reviewed_at": "2026-12-23T23:45:00+08:00",
  "reviewer": "independent-semantic-reviewer",
  "original_path": "output/论文.md",
  "original_sha256": "<64位小写hex>",
  "revised_path": "output/论文_润色版.md",
  "revised_sha256": "<64位小写hex>",
  "scope_checked": [
    "obligation_intensity",
    "applicability_conditions",
    "exceptions",
    "negation_scope",
    "subjects_and_parties"
  ],
  "verdict": "PASS",
  "issues": [],
  "summary": "已逐段比对原稿与改稿，未发现义务强度、适用条件、例外、否定范围、主体或论证结论偏移。"
}
```

- 复核发现问题时写 `"verdict": "FAIL"` 并在 `"issues"` 中列明段落、原句、改句与偏差类别，触发自动修复或局部回退后再重审至 `"PASS"`。

---

## 三、静默交付与例外打断红线

- **正常交付**：仅向用户交付最终一份复核通过的 `.docx`；原稿、润色稿、校对记录、语义复核 JSON 与四方绑定清单静默留在工作目录，不展示差异表，不要求逐条确认。
- **高回退比例极简提示**：若本轮回退段数超过涉及修改段数的 **50%**，仅附一句极简说明（不贴差异表）。
- **唯一中断告知情形**：仅当自动修复与回退均无法解决且直接影响交付时简短告知用户（如关键引文查无出处、原稿不可读、Word 导出失败）；说清缺什么，**不编出处，不把未核实的稿子称为定稿**。
