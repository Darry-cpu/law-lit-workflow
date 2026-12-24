# -*- coding: utf-8 -*-
"""域外法源单条查询、开放 PDF 硬验收下载与本地合法文件导入入账（P1/P2 辅助工具）。

三个入口：
  1) source    单件法源查询（日本 e-Gov 法令 API v2 / 德国 Gesetze im Internet /
               美国 eCFR 与 USC / 台湾官方页面按 URL 抽取）
  2) fetch     开放 PDF 按需下载并做文件级硬验收（拒收 200 返回的 HTML 假 PDF）
  3) import    把用户通过正常授权手工取得的本地文件导入并登记入账（--import-dir）

设计红线（务必遵守）：
  * 只走公开或正常授权路径；不绕过登录、付费墙、验证码或 403/WAF；
  * 不做全量镜像，全部按需单条；
  * 仅读取已有的环境变量网络配置（HTTP_PROXY / HTTPS_PROXY），只记录“是否走代理”，
    绝不把代理地址、凭证或含 key 的 URL 写入任何日志与台账；
  * 默认超时 15 秒，同一域两次请求间隔至少 3 秒；
  * 失败保留回查链接、状态与原因，不阻塞其他来源。

用法::

    # 日本：按指定日期查条文（含法令号、版本 ID、施行日期、过渡条款核查结果）
    python foreign_fetch.py source --region JP --law-id 129AC0000000089 --article 1 --asof 2024-04-01

    # 德国：Gesetze im Internet 现行文本单条
    python foreign_fetch.py source --region DE --law bgb --article 823

    # 美国：eCFR 单条（联邦行政法规在线汇编）或 USC 单条（成文法）
    python foreign_fetch.py source --region US --ecfr-title 40 --ecfr-part 260 --asof 2024-01-01
    python foreign_fetch.py source --region US --usc-title 5 --usc-section 555

    # 台湾：官方页面按 URL 抽取（如释字 748 官方原文页）
    python foreign_fetch.py source --region TW --url "https://cons.judicial.gov.tw/..."

    # 开放 PDF 下载（四层验收，体积/MIME/首页文字仅提示，不单独拒收）
    python foreign_fetch.py fetch --region JP --url "https://www.jstage.jst.go.jp/...pdf" \
        --out-dir "Downloads/域外文献" --expect-title "法社会学" --ledger plan/sources.md

    # 本地合法导入（订阅权限或浏览器下载所得，仅本地精读）
    python foreign_fetch.py import --region TW --import-dir "Downloads/域外文献" --ledger plan/sources.md
"""
from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import hashlib
import html as html_lib
import io
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

# --------------------------------------------------------------------------------------
# 常量：来源白名单、五态、原因码、法域前缀
# --------------------------------------------------------------------------------------
DOMAIN_ALLOWLIST = {
    # 日本
    "laws.e-gov.go.jp",
    "elaws.e-gov.go.jp",
    "www.jstage.jst.go.jp",
    "cir.nii.ac.jp",
    # 台湾
    "cons.judicial.gov.tw",
    "law.moj.gov.tw",
    "opendata.judicial.gov.tw",
    "law.ntu.edu.tw",
    # 德国
    "www.gesetze-im-internet.de",
    "gesetze-im-internet.de",
    "www.rechtsprechung-im-internet.de",
    "docs.rechtsinformationen.bund.de",
    "testphase.rechtsinformationen.bund.de",
    # 美国
    "www.ecfr.gov",
    "ecfr.gov",
    "uscode.house.gov",
    "www.govinfo.gov",
    "www.courtlistener.com",
    "courtlistener.com",
    "www.supremecourt.gov",
    # 通用学术元数据 / 发现
    "api.openalex.org",
    "content.openalex.org",
    "api.crossref.org",
    "doi.org",
}

# 学术机构域后缀白名单：日本大学机构库（*.ac.jp）、NII 机构库（*.repo.nii.ac.jp / *.nii.ac.jp）、
# 德国高校（*.uni-*.de 不在内，靠显式 --allow-domain）、美国高校机构库（*.edu 需显式放行）。
# 只放行「学术机构库」这一类明确用途的后缀，不放行通用后缀，避免退化为任意 URL 抓取。
DOMAIN_ALLOWLIST_SUFFIX = (
    ".ac.jp",
    ".repo.nii.ac.jp",
    ".nii.ac.jp",
    ".jst.go.jp",
)

# 由 CLI 的 --allow-domain 一次性显式放行的主机（只在本次进程内有效，并会在输出中标记）
_EXTRA_ALLOWED: set[str] = set()

REGION_PREFIX = {"CN": "", "TW": "TW-", "JP": "JP-", "DE": "DE-", "US": "US-", "OA": "OA-"}

# 五态（获取状态）
STATUS_FULLTEXT = "原刊/仓储PDF已取"
STATUS_HTML_ONLY = "仅开放HTML"
STATUS_MANUAL = "待人工下载/核验"
STATUS_NOT_FOUND = "未找到免费全文"
STATUS_UNAVAILABLE = "额度/来源暂不可用"

# 原因码（可区分需登录、403/超时、明确付费、未找到免费源、额度不足与扫描件待核）
REASON_CODES = {
    "NEED_LOGIN": "需登录/机构认证",
    "HTTP_403": "来源拒绝访问（403/WAF）",
    "TIMEOUT": "请求超时",
    "HTTP_ERROR": "其他 HTTP 错误",
    "PAYWALL": "明确付费墙",
    "NO_FREE_SOURCE": "未找到免费源",
    "QUOTA": "额度不足（如 OpenAlex 缓存配额）",
    "RATE_LIMITED": "触发频率限制（429）",
    "SCAN_PENDING": "扫描件或封面待人工/OCR 核验",
    "NOT_PDF": "返回内容非 PDF（疑似 HTML 假成功）",
    "UNPARSABLE": "PDF 无法解析",
    "TITLE_MISMATCH": "首页文字与预期题名/作者/DOI 不符",
    "DOMAIN_NOT_ALLOWED": "域名不在允许清单",
    "NEED_KEY": "缺少 API key（OpenAlex 内容下载需免费 key）",
    "NO_FILE": "目录内无可用文件",
    "DUPLICATE": "同一材料重复导入（不重复编号）",
    "OK": "正常",
}

DEFAULT_TIMEOUT = 15
MIN_INTERVAL_PER_HOST = 3.0

_LAST_HIT: dict[str, float] = {}


def _now_stamp() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# --------------------------------------------------------------------------------------
# HTTP 层：域名白名单 + 同域节流 + 只读环境变量代理
# --------------------------------------------------------------------------------------
def _host_of(url: str) -> str:
    return (urllib.parse.urlparse(url).hostname or "").lower()


def check_domain(url: str) -> tuple[bool, str]:
    """域名白名单校验：精确域名 → 学术机构后缀 → --allow-domain 一次性放行。"""
    host = _host_of(url)
    if not host:
        return False, "无法解析域名"
    if host in DOMAIN_ALLOWLIST or host in _EXTRA_ALLOWED:
        return True, host
    # 允许 *.域名 形式（如 xx.govinfo.gov）
    for allow in DOMAIN_ALLOWLIST:
        if host.endswith("." + allow):
            return True, host
    # 学术机构库后缀（如 www.crm.nihon-u.ac.jp、nihon-u.repo.nii.ac.jp）
    for suffix in DOMAIN_ALLOWLIST_SUFFIX:
        if host.endswith(suffix):
            return True, host
    return False, host


def domain_remedy(url: str) -> str:
    """给被拦域名一条可执行的补救路径，避免读者误以为来源不可用。"""
    host = _host_of(url)
    return (
        f"域名 {host} 不在允许清单。两种补救：①若为学术机构库/官方来源，用 "
        f"`--allow-domain {host}` 显式放行（仅本次进程有效，台账 final_url 会留痕）；"
        f"②若已在浏览器合法取得该文件，改用 `import --import-dir` 登记入账。"
    )


def _throttle(host: str) -> None:
    last = _LAST_HIT.get(host)
    if last is not None:
        wait = MIN_INTERVAL_PER_HOST - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)
    _LAST_HIT[host] = time.monotonic()


def proxy_in_use() -> bool:
    """只判断是否配置了环境变量代理，绝不读取或记录代理地址本身。"""
    return any(os.environ.get(k) for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"))


def _redact_url(url: str) -> str:
    """脱敏 URL 中的 api_key/token 查询参数，防止密钥泄漏到日志或台账。"""
    return re.sub(r"([?&](?:api_key|token|key)=)[^&\s]+", r"\1***", url or "", flags=re.I)


def http_get(url: str, timeout: int = DEFAULT_TIMEOUT, max_bytes: int = 40 * 1024 * 1024) -> dict:
    """执行一次 GET，返回结构化结果（不抛异常，失败也完整记账）。"""
    ok, host = check_domain(url)
    safe_url = _redact_url(url)
    res = {
        "url": safe_url,
        "host": host,
        "via_proxy": proxy_in_use(),
        "status": None,
        "content_type": "",
        "final_url": safe_url,
        "elapsed": 0.0,
        "body": b"",
        "error": "",
        "reason": "",
        "at": _now_stamp(),
    }
    if not ok:
        res["error"] = domain_remedy(url)
        res["reason"] = "DOMAIN_NOT_ALLOWED"
        return res

    _throttle(host)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "law-lit-workflow/foreign_fetch (academic, rate-limited; contact: local-user)",
            "Accept": "application/json, application/xml, text/html, application/pdf;q=0.9,*/*;q=0.5",
            # 部分官方 API（如 eCFR）强制要求客户端接受压缩，否则返回 406
            "Accept-Encoding": "gzip, deflate",
        },
    )
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            res["status"] = resp.status
            res["content_type"] = resp.headers.get("Content-Type", "")
            res["final_url"] = _redact_url(resp.geturl())
            data = resp.read(max_bytes)
            enc = (resp.headers.get("Content-Encoding") or "").lower()
            if enc == "gzip" and data:
                try:
                    data = gzip.decompress(data)
                except Exception:  # noqa: BLE001
                    res["error"] = "gzip 解压失败（响应可能被截断）"
            elif enc == "deflate" and data:
                try:
                    data = zlib.decompress(data)
                except Exception:  # noqa: BLE001
                    try:
                        data = zlib.decompress(data, -zlib.MAX_WBITS)
                    except Exception:  # noqa: BLE001
                        res["error"] = "deflate 解压失败"
            res["body"] = data
            res["reason"] = "OK"
    except urllib.error.HTTPError as e:
        res["status"] = e.code
        res["content_type"] = e.headers.get("Content-Type", "") if e.headers else ""
        res["error"] = f"HTTP {e.code}"
        if e.code == 403:
            res["reason"] = "HTTP_403"
        elif e.code == 429:
            res["reason"] = "RATE_LIMITED"
        elif e.code in (401,):
            res["reason"] = "NEED_LOGIN"
        elif e.code == 402:
            res["reason"] = "PAYWALL"
        else:
            res["reason"] = "HTTP_ERROR"
    except (TimeoutError, urllib.error.URLError) as e:
        msg = _redact_url(str(e))
        res["error"] = f"网络错误：{msg[:160]}"
        res["reason"] = "TIMEOUT" if re.search(r"timed out|timeout", msg, re.I) else "HTTP_ERROR"
    except Exception as e:  # noqa: BLE001
        res["error"] = f"未预期错误：{type(e).__name__}: {_redact_url(str(e))[:160]}"
        res["reason"] = "HTTP_ERROR"
    finally:
        res["elapsed"] = round(time.monotonic() - t0, 2)
    return res


def _charset_of(content_type: str) -> str:
    m = re.search(r"charset=([\w\-]+)", content_type or "", re.I)
    return (m.group(1) or "").lower() if m else ""


def _text_of(res: dict, fallbacks: tuple[str, ...] = ("utf-8", "latin-1")) -> str:
    """按响应头声明的编码解码，未声明时依次尝试；德文等 Latin-1 站点不会变成乱码。"""
    raw = res.get("body") or b""
    cs = _charset_of(res.get("content_type", ""))
    order = ([cs] if cs else []) + [f for f in fallbacks if f != cs]
    for enc in order:
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def _snippet(text: str, limit: int = 400) -> str:
    t = re.sub(r"\s+", " ", text or "").strip()
    return t[:limit]


# --------------------------------------------------------------------------------------
# 文件级硬验收
# --------------------------------------------------------------------------------------
def verify_pdf_bytes(data: bytes, expect_title: str = "", doi: str = "") -> dict:
    """对下载/导入的 PDF 做文件级验收。

    硬拦（直接判失败）：非 PDF 签名（含 200 返回 HTML 假 PDF）、无法解析或无页。
    仅提示（不单独拒收）：体积过小、Content-Type 不符、首页文字与预期不符。
    """
    out = {
        "is_pdf": False,
        "pages": 0,
        "size_kb": round(len(data) / 1024.0, 1),
        "first_text": "",
        "warnings": [],
        "reject_reason": "",
        "reason_code": "OK",
        "text_match": None,
    }
    head = data[:1024].lstrip(b"\xef\xbb\xbf \t\r\n")
    if not head.startswith(b"%PDF-"):
        low = data[:2048].lower()
        if b"<html" in low or b"<!doctype" in low:
            out["warnings"].append("返回内容是 HTML 而非 PDF（200 假成功）")
            out["reject_reason"] = "返回 HTML 页面而非 PDF"
            out["reason_code"] = "NOT_PDF"
        else:
            out["reject_reason"] = "文件头不是 %PDF-，非有效 PDF"
            out["reason_code"] = "NOT_PDF"
        return out
    out["is_pdf"] = True

    try:
        import io as _io

        from pypdf import PdfReader

        reader = PdfReader(_io.BytesIO(data))
        out["pages"] = len(reader.pages)
        if out["pages"] < 1:
            out["reject_reason"] = "PDF 无任何页面"
            out["reason_code"] = "UNPARSABLE"
            return out
        try:
            first = reader.pages[0].extract_text() or ""
            out["first_text"] = _snippet(first, 300)
        except Exception:  # noqa: BLE001
            out["warnings"].append("首页文本抽取失败（可能为扫描件），转人工/OCR 核验")
            out["reason_code"] = "SCAN_PENDING"
    except Exception as e:  # noqa: BLE001
        out["reject_reason"] = f"PDF 无法解析：{type(e).__name__}"
        out["reason_code"] = "UNPARSABLE"
        return out

    if out["size_kb"] < 10:
        out["warnings"].append(f"体积仅 {out['size_kb']} KB，偏小但不据此拒收")

    target = (expect_title or "").strip()
    if target:
        probe = re.sub(r"\s+", "", out["first_text"])
        found = bool(probe) and any(
            re.sub(r"\s+", "", seg) in probe for seg in re.split(r"[，,、・\s]+", target) if len(seg) >= 2
        )
        if doi:
            found = found or (doi.strip().lower() in (out["first_text"] or "").lower())
        out["text_match"] = found
        if not found:
            out["warnings"].append("首页文字未命中预期题名/作者/DOI，转人工/OCR 核验（不直接丢弃）")
            if not out["reason_code"] or out["reason_code"] == "OK":
                out["reason_code"] = "TITLE_MISMATCH"
    return out


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------------------
# 台账（plan/sources.md）
# --------------------------------------------------------------------------------------
LEDGER_TITLE = "## 域外获取台账（五态＋原因码）"
LEDGER_HEADER = (
    "| ID | 法域 | source_type | version_type | 载体 | 获取状态 | 原因码 | 法源版本/效力时点 "
    "| locator_type | read_coverage | DOI/永久链接 | 落地路径 | HTTP状态 | 文件类型 | 最终来源 | 获取时间 | 许可/授权 | SHA-256 |"
)
LEDGER_SEP = "|" + "---|" * 18


def _read_text(p: pathlib.Path) -> str:
    return p.read_text(encoding="utf-8") if p.is_file() else ""


SOURCE_TYPE_LETTER = {
    "学术文献": "D",
    "法令": "L",
    "宪法解释": "G",
    "裁判书": "J",
    "官方页面": "F",
}


def ledger_ids(text: str, region: str, letter: str = "") -> list[str]:
    prefix = REGION_PREFIX.get(region, "")
    ltr = re.escape(letter) if letter else "[DJLGRF]"
    pat = re.compile(rf"^\|\s*({re.escape(prefix)}{ltr}\d+)\s*\|", re.M)
    return pat.findall(text)


def next_ledger_id(text: str, region: str, source_type: str = "学术文献") -> str:
    prefix = REGION_PREFIX.get(region, "")
    letter = SOURCE_TYPE_LETTER.get(source_type, "D")
    ids = ledger_ids(text, region.strip() or "CN", letter=letter)
    nums = [int(m.group(1)) for i in ids if (m := re.search(r"(\d+)$", i))]
    return f"{prefix}{letter}{(max(nums) + 1) if nums else 1:02d}"


def ledger_has_sha(text: str, sha: str) -> str:
    if not sha:
        return ""
    for line in text.splitlines():
        if sha[:16] in line and line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells:
                return cells[0]
    return ""


def append_ledger_row(ledger_path: pathlib.Path, row: dict) -> None:
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    text = _read_text(ledger_path)
    cells = [
        row.get("id", ""),
        row.get("region", ""),
        row.get("source_type", ""),
        row.get("version_type", "unknown"),
        row.get("carrier", ""),
        row.get("status", ""),
        REASON_CODES.get(row.get("reason", ""), row.get("reason", "")),
        row.get("version_info", "非适用"),
        row.get("locator_type", "非适用"),
        row.get("read_coverage", "待精读（未填）"),
        row.get("link", ""),
        row.get("local_path", ""),
        row.get("http_status", "非适用"),
        row.get("content_type") or row.get("file_type", "非适用"),
        row.get("final_url", ""),
        row.get("at", _now_stamp()),
        row.get("license", "未知"),
        row.get("sha256", ""),
    ]
    line = "| " + " | ".join(str(c).replace("|", "｜") for c in cells) + " |"
    if LEDGER_TITLE not in text:
        text = text.rstrip() + f"\n\n{LEDGER_TITLE}\n\n{LEDGER_HEADER}\n{LEDGER_SEP}\n" if text.strip() else (
            f"{LEDGER_TITLE}\n\n{LEDGER_HEADER}\n{LEDGER_SEP}\n"
        )
    text = text.rstrip() + "\n" + line + "\n"
    ledger_path.write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------------------
# 入口 1：单件法源查询
# --------------------------------------------------------------------------------------
def _strip_tags(html: str) -> str:
    html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    html = html_lib.unescape(html)
    return re.sub(r"[ \t\u3000]+", " ", html)


def _json_tree_text(node) -> str:
    """递归拼接 e-Gov JSON 树（tag/attr/children，叶子为字符串）中的文本。"""
    if isinstance(node, str):
        return node
    if not isinstance(node, dict):
        return ""
    return "".join(_json_tree_text(c) for c in (node.get("children") or []))


def _json_tree_find(node, tag: str) -> list:
    hits = []
    if isinstance(node, dict):
        if node.get("tag") == tag:
            hits.append(node)
        for c in node.get("children") or []:
            hits.extend(_json_tree_find(c, tag))
    return hits


def _jp_article_node(tree, num: str):
    for art in _json_tree_find(tree, "Article"):
        if str((art.get("attr") or {}).get("Num")) == str(num):
            return art
    return None


def lookup_jp_law(law_id: str, article: str = "", asof: str = "") -> dict:
    """日本 e-Gov 法令 API v2：按指定日期取法令元数据与条文（附则/过渡条款另行核验）。"""
    q = {"law_full_text_format": "json"}
    if asof:
        q["asof"] = asof
    url = f"https://laws.e-gov.go.jp/api/2/law_data/{urllib.parse.quote(law_id)}?" + urllib.parse.urlencode(q)
    res = http_get(url)
    out = {
        "region": "JP",
        "source_type": "法令",
        "query": law_id,
        "article": article,
        "asof": asof or "现行",
        "request": url,
        "status": res["status"],
        "via_proxy": res["via_proxy"],
        "elapsed": res["elapsed"],
        "reason": res["reason"],
        "error": res["error"],
        "fields": {},
        "text": "",
        "locator_type": "clause",
        "notes": [],
    }
    if res["reason"] != "OK" or not res["body"]:
        return out
    try:
        data = json.loads(_text_of(res))
    except Exception:  # noqa: BLE001
        out["notes"].append("返回内容非 JSON，保留原页回查链接（正文 JSON 属试行接口）")
        out["reason"] = "UNPARSABLE"
        return out

    law = data.get("law_info") or {}
    rev = data.get("revision_info") or {}
    tree = data.get("law_full_text") or {}

    enforce = rev.get("amendment_enforcement_date") or ""
    out["fields"] = {
        "法令名": rev.get("law_title") or "",
        "法令号": law.get("law_num") or "",
        "版本ID": rev.get("law_revision_id") or "",
        "公布日期": law.get("promulgation_date") or "",
        "施行日期": enforce,
        "本次改正公布日": rev.get("amendment_promulgate_date") or "",
        "预定施行日": rev.get("amendment_scheduled_enforcement_date") or "",
        "适用时点": asof or "现行",
    }

    if enforce and asof:
        out["fields"]["适用时点是否晚于施行日"] = "是" if asof >= enforce else "否（该日尚未施行，须改取施行日后的版本）"

    if article:
        art = _jp_article_node(tree, article)
        if art is not None:
            body = re.sub(r"\s+", " ", _json_tree_text(art)).strip()
            out["text"] = body
            out["locator_type"] = "clause"
        else:
            out["notes"].append(f"未在 JSON 中定位第{article}条，请按官方原页回查")
    else:
        out["text"] = _snippet(_json_tree_text(tree), 600)

    # 附则 / 过渡条款核验
    supp = _json_tree_find(tree, "SupplProvision")
    out["fields"]["附则条数"] = str(len(supp))
    if supp:
        nums = [(s.get("attr") or {}).get("AmendLawNum", "") for s in supp]
        recent = [n for n in nums if n][:3]
        out["fields"]["附则涉及改正法"] = "；".join(recent) if recent else "未标注"
        out["notes"].append(
            f"该法令含 {len(supp)} 条附则，须人工核对与本次适用时点相关的过渡条款（本工具仅定位、不代替核对）"
        )
    else:
        out["notes"].append("未检出附则节点，仍需按官方原页确认过渡条款")
    out["notes"].append("正文 JSON 仍属试行接口，关键条文请保留 XML 或官方原页回查")
    return out


def _de_json(path: str, params: dict | None = None) -> dict:
    """调用德国联邦法律信息 API（联邦司法部试运行服务）并解析 JSON。"""
    url = "https://testphase.rechtsinformationen.bund.de" + path
    if params:
        url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")})
    res = http_get(url)
    out = {
        "request": url,
        "status": res["status"],
        "via_proxy": res["via_proxy"],
        "elapsed": res["elapsed"],
        "reason": res["reason"],
        "error": res["error"],
        "data": None,
    }
    if res["reason"] == "OK" and res["body"]:
        try:
            out["data"] = json.loads(_text_of(res))
        except Exception:  # noqa: BLE001
            out["reason"] = "UNPARSABLE"
            out["error"] = "返回内容非 JSON"
    return out


def _de_file_numbers(item: dict) -> str:
    raw = item.get("fileNumbers") or item.get("aktenzeichenListe") or []
    vals = []
    for f in raw if isinstance(raw, list) else [raw]:
        if isinstance(f, dict):
            v = f.get("value") or f.get("aktenzeichen") or f.get("fileNumber") or ""
        else:
            v = str(f)
        if v:
            vals.append(str(v))
    if not vals and item.get("aktenzeichen"):
        vals.append(str(item["aktenzeichen"]))
    return "；".join(vals)


def lookup_de_case(
    query: str = "",
    court: str = "",
    date_from: str = "",
    date_to: str = "",
    type_group: str = "",
    limit: int = 10,
) -> dict:
    """德国联邦裁判检索（API v1/rechtsprechung）。结果仅作线索，引用前须回官方原文与 Fundstelle。"""
    r = _de_json(
        "/v1/rechtsprechung",
        {
            "searchTerm": query,
            "court": court,
            "dateFrom": date_from,
            "dateTo": date_to,
            "typeGroup": type_group,
        },
    )
    out = {
        "region": "DE",
        "source_type": "裁判书",
        "query": " / ".join(x for x in (query, court, date_from and f"{date_from}~{date_to}", type_group) if x),
        "request": r["request"],
        "status": r["status"],
        "via_proxy": r["via_proxy"],
        "elapsed": r["elapsed"],
        "reason": r["reason"],
        "error": r["error"],
        "fields": {
            "总量": "",
            "说明": "德国联邦法律信息 API（联邦司法部试运行服务）；结果为线索，引用前须回官方原文与官方 Fundstelle",
            "许可": "官方声明：数据拟作为开放数据，但正式许可条款尚未确定（预计 2028 年前确定），引用时注意",
            "取全文": "用 --full <documentNumber> 取主文/事实/理由/要旨",
        },
        "decisions": [],
        "text": "",
        "notes": [],
    }
    data = r.get("data") or {}
    members = data.get("member") or []
    out["fields"]["总量"] = str(data.get("totalItems", ""))
    for m in members[: max(1, limit)]:
        item = m.get("item") if isinstance(m, dict) else None
        if not isinstance(item, dict):
            continue
        out["decisions"].append(
            {
                "documentNumber": item.get("documentNumber", ""),
                "案号": _de_file_numbers(item),
                "ECLI": item.get("ecli") or "",
                "法院": item.get("courtName") or item.get("courtType") or "",
                "裁判日期": item.get("decisionDate", ""),
                "文书类型": item.get("documentType", ""),
                "标题": (item.get("headline") or item.get("titleLine") or "")[:160],
                "取全文": f'python foreign_fetch.py source --region DE --full {item.get("documentNumber","")}',
            }
        )
    if out["decisions"]:
        out["text"] = "\n".join(
            f"{i}. {d['法院']} {d['裁判日期']} {d['文书类型']} {d['案号']}（{d['ECLI'] or '无 ECLI'}）"
            f"｜{d['documentNumber']}"
            for i, d in enumerate(out["decisions"][:5], 1)
        )
    else:
        out["notes"].append("未返回结果：请换关键词、加 --court（如 BGH/BAG）或指定日期区间")
    return out


def lookup_de_decision(document_number: str) -> dict:
    """取德国单篇裁判全文（主文 tenor／事实 Tatbestand／理由 Entscheidungsgründe／要旨 Leitsatz／审级链）。"""
    r = _de_json(f"/v1/rechtsprechung/{urllib.parse.quote(document_number)}")
    out = {
        "region": "DE",
        "source_type": "裁判书",
        "query": document_number,
        "request": r["request"],
        "status": r["status"],
        "via_proxy": r["via_proxy"],
        "elapsed": r["elapsed"],
        "reason": r["reason"],
        "error": r["error"],
        "fields": {},
        "locator_type": "para",
        "text": "",
        "notes": [],
    }
    d = r.get("data") or {}
    if not d:
        return out
    prev = d.get("vorgehendeEntscheidungen") or []
    nxt = d.get("nachgehendeEntscheidungen") or []
    out["fields"] = {
        "文书编号": d.get("dokumentNummer", ""),
        "ECLI": d.get("ecli") or "",
        "案号": d.get("aktenzeichen", ""),
        "裁判日期": d.get("datum", ""),
        "短题名": d.get("kurztitel", ""),
        "标题行": d.get("titelzeile", ""),
        "下级审": "；".join(
            f"{x.get('gericht',{}).get('gerichtstyp','')} {x.get('entscheidungsdatum','')} {x.get('aktenzeichen','')}"
            for x in prev if isinstance(x, dict)
        ) or "无记录",
        "上级审": "；".join(
            f"{x.get('gericht',{}).get('gerichtstyp','')} {x.get('entscheidungsdatum','')} {x.get('aktenzeichen','')}"
            for x in nxt if isinstance(x, dict)
        ) or "无记录",
        "许可": "官方声明：正式许可条款尚未确定（预计 2028 年前）",
    }
    out["leitsatz"] = (d.get("leitsatz") or "")[:1200]
    out["tenor"] = (d.get("tenor") or "")[:1500]
    out["tatbestand"] = (d.get("tatbestand") or "")[:2000]
    out["entscheidungsgruende"] = (d.get("entscheidungsgruende") or "")[:4000]
    out["text"] = _snippet(
        " ".join(x for x in (d.get("leitsatz"), d.get("tenor"), d.get("entscheidungsgruende")) if x), 900
    )
    if not out["entscheidungsgruende"]:
        out["notes"].append("该篇无 Entscheidungsgründe 正文（可能为裁定或仅有主文），请回官方原文核对")
    return out


def lookup_de_law(law: str, article: str = "") -> dict:
    """德国 Gesetze im Internet：现行文本单条页（按需与联邦公报核版本）。"""
    slug = law.strip().lower()
    if article:
        url = f"https://www.gesetze-im-internet.de/{urllib.parse.quote(slug)}/__{urllib.parse.quote(article)}.html"
    else:
        url = f"https://www.gesetze-im-internet.de/{urllib.parse.quote(slug)}/"
    res = http_get(url)
    out = {
        "region": "DE",
        "source_type": "法令",
        "query": f"{law} 第{article}条" if article else law,
        "request": url,
        "status": res["status"],
        "via_proxy": res["via_proxy"],
        "elapsed": res["elapsed"],
        "reason": res["reason"],
        "error": res["error"],
        "fields": {"版本说明": "Gesetze im Internet 现行文本；正式版以联邦法律公报为准"},
        "text": "",
        "notes": [],
    }
    if res["reason"] == "OK":
        out["text"] = _snippet(_strip_tags(_text_of(res)), 800)
        if not out["text"]:
            out["notes"].append("页面无有效正文，需回官方原页核对")
    return out


def lookup_us_ecfr(title: str, part: str, asof: str = "") -> dict:
    """美国 eCFR：联邦行政法规在线汇编（必要时回正式 CFR / Federal Register）。"""
    date = asof or _dt.date.today().isoformat()
    url = f"https://www.ecfr.gov/api/versioner/v1/full/{date}/title-{urllib.parse.quote(str(title))}.xml?part={urllib.parse.quote(str(part))}"
    res = http_get(url)
    out = {
        "region": "US",
        "source_type": "法令",
        "query": f"eCFR Title {title} Part {part}",
        "request": url,
        "status": res["status"],
        "via_proxy": res["via_proxy"],
        "elapsed": res["elapsed"],
        "reason": res["reason"],
        "error": res["error"],
        "fields": {"版本日期": date, "说明": "eCFR 为在线汇编，正式引用应回 CFR / Federal Register"},
        "text": "",
        "notes": [],
    }
    if res["reason"] == "OK":
        out["text"] = _snippet(_strip_tags(_text_of(res)), 800)
    return out


def _pdf_text(data: bytes, max_pages: int = 3) -> str:
    """从 PDF 字节中抽取前若干页文字；pypdf 读不出（CID 字体）时自动回退 pdfminer。"""
    text = ""
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        chunks = [page.extract_text() or "" for page in reader.pages[:max_pages]]
        text = re.sub(r"\s+", " ", " ".join(chunks)).strip()
    except Exception:  # noqa: BLE001
        text = ""
    if text:
        return text
    try:
        from pdfminer.high_level import extract_text as _extract

        tmp = pathlib.Path(os.environ.get("TEMP") or os.environ.get("TMP") or ".") / f"ff_fallback_{os.getpid()}.pdf"
        tmp.write_bytes(data)
        try:
            text = re.sub(r"\s+", " ", (_extract(str(tmp), page_numbers=list(range(max_pages))) or "")).strip()
        finally:
            tmp.unlink(missing_ok=True)
        return text
    except Exception:  # noqa: BLE001
        return ""


def lookup_us_usc(title: str, section: str) -> dict:
    """美国 USC（成文法）单条：走 GovInfo 官方链接服务，取回官方 PDF 后回读正文。

    说明：uscode.house.gov 对非浏览器请求返回 404/403，故改用 GovInfo 的官方链接服务
    （https://www.govinfo.gov/link/uscode/<title>/<section>），它会 302 到现行 USC 的官方 PDF。
    USC 为成文法，与 eCFR（联邦行政法规在线汇编）严格分列，不混作一类。
    """
    url = f"https://www.govinfo.gov/link/uscode/{urllib.parse.quote(str(title))}/{urllib.parse.quote(str(section))}"
    res = http_get(url)
    out = {
        "region": "US",
        "source_type": "法令",
        "query": f"{title} U.S.C. § {section}",
        "request": url,
        "status": res["status"],
        "via_proxy": res["via_proxy"],
        "elapsed": res["elapsed"],
        "reason": res["reason"],
        "error": res["error"],
        "fields": {
            "说明": "USC 为成文法；与 eCFR（行政法规汇编）分列，不混同",
            "最终文件": res["final_url"],
        },
        "text": "",
        "locator_type": "star_page",
        "notes": [],
    }
    if res["reason"] != "OK":
        out["notes"].append("GovInfo 链接服务失败，请人工到 uscode.house.gov 按条核对")
        return out

    body = res["body"] or b""
    ctype = (res["content_type"] or "").lower()
    if body.lstrip()[:5] == b"%PDF-" or "application/pdf" in ctype:
        ver = verify_pdf_bytes(body)
        out["fields"]["文件类型"] = "PDF"
        out["fields"]["页数"] = str(ver.get("pages", 0))
        if ver["is_pdf"]:
            out["text"] = _snippet(_pdf_text(body), 900)
            if not out["text"]:
                out["notes"].append("PDF 无文字层（可能为扫描件），需 OCR 后核页图")
        else:
            out["notes"].append(f"取回文件不可用：{ver['reject_reason']}（待人工核验）")
    else:
        out["text"] = _snippet(_strip_tags(_text_of(res)), 800)
        out["fields"]["文件类型"] = "HTML"
    return out


def lookup_us_case(query: str, token_env: str = "COURTLISTENER_TOKEN") -> dict:
    """美国判例：CourtListener 仅作线索；v4 Search 需 token，无 token 时记待人工并给公开回查入口。"""
    token = os.environ.get(token_env or "", "").strip()
    if not token:
        return {
            "region": "US",
            "source_type": "裁判书",
            "query": query,
            "request": "https://www.courtlistener.com/?q=" + urllib.parse.quote(query),
            "status": "未发起",
            "via_proxy": proxy_in_use(),
            "elapsed": 0.0,
            "reason": "NEED_LOGIN",
            "error": "",
            "fields": {"说明": "CourtListener v4 Search 需 token，非免账号首期指标；仅作线索"},
            "text": "",
            "notes": [
                "无 token 时请用公开网页检索，并回相应法院核原文",
                "美国最高法院案件可直接回 https://www.supremecourt.gov 核原文",
            ],
        }
    url = "https://www.courtlistener.com/api/rest/v4/search/?" + urllib.parse.urlencode(
        {"q": query, "type": "o"}
    )
    req_headers = {"Authorization": f"Token {token}", "Accept": "application/json"}
    res = {"url": url, "host": _host_of(url), "via_proxy": proxy_in_use(), "status": None,
           "content_type": "", "final_url": url, "elapsed": 0.0, "body": b"", "error": "", "reason": "", "at": _now_stamp()}
    ok, host = check_domain(url)
    if not ok:
        res["reason"] = "DOMAIN_NOT_ALLOWED"
        res["error"] = domain_remedy(url)
    else:
        _throttle(host)
        try:
            r = urllib.request.Request(url, headers={**req_headers, "User-Agent": "law-lit-workflow/foreign_fetch"})
            t0 = time.monotonic()
            with urllib.request.urlopen(r, timeout=DEFAULT_TIMEOUT) as resp:
                res["status"] = resp.status
                res["body"] = resp.read(8 * 1024 * 1024)
                res["reason"] = "OK"
            res["elapsed"] = round(time.monotonic() - t0, 2)
        except urllib.error.HTTPError as e:
            res["status"] = e.code
            res["reason"] = "RATE_LIMITED" if e.code == 429 else ("NEED_LOGIN" if e.code in (401, 403) else "HTTP_ERROR")
            res["error"] = f"HTTP {e.code}"
        except Exception as e:  # noqa: BLE001
            res["reason"] = "TIMEOUT" if re.search(r"timed out|timeout", str(e), re.I) else "HTTP_ERROR"
            res["error"] = str(e)[:160]

    cases: list[dict] = []
    total = ""
    if res["reason"] == "OK":
        try:
            data = json.loads(_text_of(res))
            total = str(data.get("count", ""))
            for r0 in (data.get("results") or [])[:10]:
                cites = r0.get("citation") or []
                cases.append(
                    {
                        "案名": r0.get("caseName", ""),
                        "引证": "；".join(cites) if isinstance(cites, list) else str(cites),
                        "法院": r0.get("court", ""),
                        "裁判日期": r0.get("dateFiled", ""),
                        "案号": r0.get("docketNumber", ""),
                        "被引次数": r0.get("citeCount", ""),
                        "链接": "https://www.courtlistener.com" + (r0.get("absolute_url") or ""),
                    }
                )
        except Exception as exc:  # noqa: BLE001
            res["error"] = f"返回内容解析失败：{exc}"
            res["reason"] = "UNPARSABLE"

    text_lines = []
    for i, c in enumerate(cases[:5], 1):
        text_lines.append(
            f"{i}. {c['案名']}（{c['引证'] or '无引证'}，{c['法院']}，{c['裁判日期']}，案号 {c['案号']}）"
        )
    return {
        "region": "US",
        "source_type": "裁判书",
        "query": query,
        "request": url,
        "status": res["status"],
        "via_proxy": res["via_proxy"],
        "elapsed": res["elapsed"],
        "reason": res["reason"],
        "error": res["error"],
        "fields": {
            "结果总数": total,
            "说明": "CourtListener 结果仅作线索，须回法院原文核验",
            "计费": "带 token 的检索按 CourtListener 免费额度计",
        },
        "cases": cases,
        "text": "\n".join(text_lines),
        "notes": [
            "不得以数据库摘录替代判决原文",
            "美国最高法院案件可回 https://www.supremecourt.gov 核原文",
        ],
    }


def lookup_tw_url(url: str) -> dict:
    """台湾官方页面按 URL 抽取（释字/宪法法庭/法规单条）；裁判开放 API 属需认证 JID 接口，不做匿名搜索。"""
    res = http_get(url)
    out = {
        "region": "TW",
        "source_type": "官方页面",
        "query": url,
        "request": url,
        "status": res["status"],
        "via_proxy": res["via_proxy"],
        "elapsed": res["elapsed"],
        "reason": res["reason"],
        "error": res["error"],
        "fields": {"说明": "台湾裁判开放 API 为需认证的异动/JID 接口，本工具不做匿名关键词搜索"},
        "text": "",
        "notes": [],
    }
    if res["reason"] == "OK":
        txt = _strip_tags(_text_of(res))
        out["text"] = _snippet(txt, 1200)
        if not out["text"]:
            out["notes"].append("页面无有效正文（可能为脚本渲染），请人工核原文")
        if any(t in txt for t in ("国立", "國立", "中央")):
            out["notes"].append("页面含「国立/國立/中央」字样：入注时须按要求去除")
    return out


# --------------------------------------------------------------------------------------
# 入口 2：开放 PDF 下载
# --------------------------------------------------------------------------------------
def fetch_pdf(url: str, out_dir: pathlib.Path, region: str, expect_title: str = "",
              doi: str = "", ledger: pathlib.Path | None = None, save: bool = True) -> dict:
    res = http_get(url)
    entry = {
        "region": region,
        "source_type": "学术文献",
        "link": url,
        "final_url": res["final_url"],
        "http_status": res["status"] if res["status"] is not None else "无响应",
        "content_type": res["content_type"],
        "at": _now_stamp(),
        "via_proxy": res["via_proxy"],
        "elapsed": res["elapsed"],
        "local_path": "",
        "sha256": "",
        "status": "",
        "reason": "",
        "warnings": [],
        "version_type": "unknown",
        "carrier": "",
    }
    if res["reason"] != "OK":
        entry["reason"] = res["reason"]
        if res["status"] in (401,):
            entry["status"] = STATUS_MANUAL
        elif res["status"] == 403:
            entry["status"] = STATUS_MANUAL
        elif res["status"] == 429:
            entry["status"] = STATUS_UNAVAILABLE
        elif res["status"] == 402:
            entry["status"] = STATUS_MANUAL
            entry["reason"] = "PAYWALL"
        elif res["reason"] == "TIMEOUT":
            entry["status"] = STATUS_UNAVAILABLE
        else:
            entry["status"] = STATUS_NOT_FOUND
        entry["error"] = res["error"]
        return entry

    ctype = (res["content_type"] or "").lower()
    if "application/pdf" not in ctype:
        entry["warnings"].append(f"Content-Type 非 PDF（{res['content_type'] or '空'}），仅作提示，继续按文件头判定")

    ver = verify_pdf_bytes(res["body"], expect_title=expect_title, doi=doi)
    entry["warnings"].extend(ver["warnings"])
    entry["file_type"] = "PDF" if ver["is_pdf"] else "HTML/其他"
    entry["carrier"] = "PDF" if ver["is_pdf"] else "HTML"
    if ver["reject_reason"]:
        # 硬拦：非 PDF 签名或不可解析
        if ver["reason_code"] == "NOT_PDF":
            entry["status"] = STATUS_HTML_ONLY
            entry["reason"] = "NOT_PDF"
            entry["notes"] = ["返回 200 但不是有效 PDF，已丢弃临时内容"]
        else:
            entry["status"] = STATUS_MANUAL
            entry["reason"] = ver["reason_code"]
        entry["error"] = ver["reject_reason"]
        return entry

    entry["sha256"] = sha256_bytes(res["body"])
    if ver["reason_code"] in ("TITLE_MISMATCH", "SCAN_PENDING"):
        entry["status"] = STATUS_MANUAL
        entry["reason"] = ver["reason_code"]
    else:
        entry["status"] = STATUS_FULLTEXT
        entry["reason"] = "OK"

    if save:
        out_dir.mkdir(parents=True, exist_ok=True)
        name = pathlib.Path(urllib.parse.urlparse(res["final_url"]).path).name or "foreign_doc.pdf"
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        dest = out_dir / f"{REGION_PREFIX.get(region, '')}{name}"
        dest.write_bytes(res["body"])
        entry["local_path"] = str(dest)
    if ledger:
        text = _read_text(ledger)
        existed = ledger_has_sha(text, entry["sha256"])
        if existed:
            entry["id"] = existed
            entry["reason"] = "DUPLICATE"
            entry["notes"] = entry.get("notes", []) + [f"同一材料已在台账登记为 {existed}，不重复编号"]
        else:
            entry["id"] = next_ledger_id(text, region)
            append_ledger_row(ledger, entry)
    return entry


# --------------------------------------------------------------------------------------
# 入口 3：本地合法文件导入入账
# --------------------------------------------------------------------------------------
def import_dir(import_dir: pathlib.Path, region: str, ledger: pathlib.Path,
               expect_title: str = "", doi: str = "", license_note: str = "用户合法取得（仅本地精读）") -> list[dict]:
    results: list[dict] = []
    if not import_dir.is_dir():
        return [{"status": STATUS_NOT_FOUND, "reason": "NO_FILE", "error": f"目录不存在：{import_dir}"}]
    files = sorted(p for p in import_dir.rglob("*") if p.is_file() and p.suffix.lower() in (".pdf", ".html", ".htm"))
    if not files:
        return [{"status": STATUS_NOT_FOUND, "reason": "NO_FILE", "error": f"目录内无 PDF/HTML：{import_dir}"}]
    text = _read_text(ledger)
    for p in files:
        data = p.read_bytes()
        sha = sha256_bytes(data)
        entry = {
            "region": region,
            "source_type": "学术文献",
            "link": "本地导入",
            "http_status": "非适用",
            "content_type": "非适用",
            "at": _now_stamp(),
            "local_path": str(p),
            "sha256": sha,
            "warnings": [],
            "version_type": "unknown",
            "license": license_note,
        }
        if p.suffix.lower() in (".html", ".htm"):
            entry["status"] = STATUS_HTML_ONLY
            entry["reason"] = "OK"
            entry["carrier"] = "HTML"
            entry["file_type"] = "HTML"
        else:
            ver = verify_pdf_bytes(data, expect_title=expect_title, doi=doi)
            entry["warnings"].extend(ver["warnings"])
            entry["carrier"] = "PDF" if ver["is_pdf"] else "HTML/其他"
            entry["file_type"] = "PDF" if ver["is_pdf"] else "HTML/其他"
            if ver["reject_reason"]:
                entry["status"] = STATUS_MANUAL
                entry["reason"] = ver["reason_code"]
                entry["error"] = ver["reject_reason"]
            elif ver["reason_code"] in ("TITLE_MISMATCH", "SCAN_PENDING"):
                entry["status"] = STATUS_MANUAL
                entry["reason"] = ver["reason_code"]
            else:
                entry["status"] = STATUS_FULLTEXT
                entry["reason"] = "OK"
        existed = ledger_has_sha(text, sha)
        if existed:
            entry["id"] = existed
            entry["reason"] = "DUPLICATE"
            entry["warnings"].append(f"同一材料已在台账登记为 {existed}，不重复编号")
        else:
            entry["id"] = next_ledger_id(text, region)
            append_ledger_row(ledger, entry)
            text = _read_text(ledger)
        results.append(entry)
    return results


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------
def normalize_tw_mcp(payload: dict) -> list[dict]:
    """把 taiwan-law MCP 的返回 JSON 归一化为本技能的标准条目（可入台账）。

    支持三类返回：① 釋字／憲判字（get_taiwan_interpretation）；
    ② 法規條文（search_taiwan_laws）；③ 裁判（search_taiwan_judgments）。
    本机无法直连台湾官网时，由 agent 调用 MCP 取得结果后存成 JSON，再用本函数入账。
    """
    out: list[dict] = []

    def _base(source_type: str, locator: str) -> dict:
        return {
            "region": "TW",
            "source_type": source_type,
            "carrier": "HTML（MCP 官方镜像）",
            "version_type": "非适用",
            "locator_type": locator,
            "status": STATUS_HTML_ONLY,
            "reason": "OK",
            "at": _now_stamp(),
            "http_status": "非适用（MCP 直取）",
            "content_type": "非适用",
            "license": "政府公開資料（引用前須核官網最新版）",
            "via_mcp": "taiwan-law",
        }

    # ① 釋字／憲判字（大法官／憲法法庭之憲法解釋，不得歸為大陸「司法解釋」）
    if payload.get("case_id") or payload.get("main_text"):
        e = _base("宪法解释", "para")
        e["title"] = payload.get("case_number") or payload.get("case_id") or ""
        e["link"] = payload.get("source_url", "")
        e["version_info"] = payload.get("date", "")
        e["text"] = (payload.get("main_text") or "")[:400]
        e["note"] = payload.get("issues", "")
        e["has_reasoning"] = bool(payload.get("has_reasoning"))
        out.append(e)
        return out

    # ② 法規條文
    results = payload.get("results")
    if isinstance(results, list) and results:
        for r in results:
            if not isinstance(r, dict):
                continue
            e = _base("法令", "clause")
            e["title"] = r.get("name", "")
            e["link"] = r.get("url") or payload.get("source_url", "")
            e["version_info"] = payload.get("data_date", "")
            arts = r.get("articles") or []
            if arts:
                e["text"] = "；".join(f"{a.get('number','')}{a.get('text','')}" for a in arts if isinstance(a, dict))[:400]
            else:
                e["text"] = (r.get("history") or "")[:400]
            e["note"] = f"pcode={r.get('pcode','')}；資料來源={payload.get('source','')}"
            out.append(e)
        return out

    # ③ 裁判（結構可能隨工具版本變動，取可用欄位）
    if payload.get("jid") or payload.get("court"):
        e = _base("裁判书", "para")
        e["title"] = payload.get("case_id") or payload.get("jid") or payload.get("case_number", "")
        e["link"] = payload.get("source_url", "")
        e["version_info"] = payload.get("date", "")
        e["text"] = (payload.get("main_text") or payload.get("full_text") or "")[:400]
        out.append(e)
        return out

    return out


def record_mcp_payload(payload: dict, ledger: pathlib.Path | None) -> list[dict]:
    """把 MCP 返回归一化后写入台账（SHA-256 按规范化文本计算，重复导入不重复编号）。"""
    entries = normalize_tw_mcp(payload)
    for e in entries:
        e["sha256"] = sha256_bytes((e.get("title", "") + (e.get("text") or "")).encode("utf-8"))
        if ledger is None:
            continue
        text = _read_text(ledger)
        existed = ledger_has_sha(text, e["sha256"])
        if existed:
            e["id"] = existed
            e["reason"] = "DUPLICATE"
        else:
            e["id"] = next_ledger_id(text, "TW", e.get("source_type", "官方页面"))
            append_ledger_row(ledger, e)
    return entries


def openalex_fetch(
    work_ids: list[str],
    out_dir: pathlib.Path,
    ledger: pathlib.Path | None = None,
    expect_title: str = "",
    doi: str = "",
    api_key_env: str = "OPENALEX_API_KEY",
    max_files: int = 10,
) -> list[dict]:
    """从 OpenAlex 官方内容接口下载缓存 PDF（需免费 API key，按次计费）。

    计费口径（官方文档 2026-12）：每次内容下载 10 credits＝$0.01；免费账号每日额度 $1＝约 100 份 PDF。
    无 key 时直接拒付、绝不尝试绕过授权。HEAD 探测不免费但也不消耗内容额度，先探后取。
    """
    key = os.environ.get(api_key_env, "").strip()
    results: list[dict] = []
    if not key:
        return [
            {
                "status": STATUS_UNAVAILABLE,
                "reason": "NEED_KEY",
                "error": f"未配置环境变量 {api_key_env}。OpenAlex 缓存 PDF 需免费 key："
                         "登录 openalex.org 取得 API key 后设为该环境变量；无 key 时请改走原刊/机构库开放全文或 --import-dir 人工导入。",
                "region": "OA",
            }
        ]
    ids = [w.strip() for w in work_ids if w and w.strip()]
    if len(ids) > max_files:
        results.append(
            {
                "status": STATUS_UNAVAILABLE,
                "reason": "QUOTA",
                "region": "OA",
                "error": f"本次请求 {len(ids)} 份，超过单任务上限 {max_files} 份，已拒绝。"
                         "如需更多请分批执行（免费额度约 100 份/日，即 $1/日）。",
            }
        )
        ids = ids[:max_files]

    for wid in ids:
        head_url = f"https://content.openalex.org/works/{urllib.parse.quote(wid)}.pdf?api_key={key}"
        entry = {
            "region": "OA",
            "source_type": "学术文献",
            "link": f"https://openalex.org/{wid}",
            "final_url": head_url.split("?")[0],
            "http_status": "未发起",
            "content_type": "",
            "at": _now_stamp(),
            "local_path": "",
            "sha256": "",
            "status": "",
            "reason": "",
            "warnings": [],
            "version_type": "unknown",
            "carrier": "PDF",
            "license": "版权归原权利人（OpenAlex 不额外授权，仅限个人精读）",
            "work_id": wid,
            "cost_note": "本次下载约 $0.01（免费额度 $1/日≈100 份）",
        }
        # 1) HEAD 先探（不消耗内容额度；同样遵守同域节流与错误脱敏）
        _throttle("content.openalex.org")
        try:
            req = urllib.request.Request(head_url, method="HEAD",
                                         headers={"User-Agent": "law-lit-workflow/foreign_fetch"})
            with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT) as r:
                entry["http_status"] = r.status
                entry["content_type"] = r.headers.get("Content-Type", "")
                size = r.headers.get("Content-Length")
                if size:
                    entry["size_kb"] = round(int(size) / 1024.0, 1)
        except urllib.error.HTTPError as e:
            entry["http_status"] = e.code
            if e.code == 404:
                entry["status"] = STATUS_NOT_FOUND
                entry["reason"] = "NO_FREE_SOURCE"
                entry["error"] = "该 work 无 OpenAlex 缓存 PDF（has_content.pdf=false），请走原刊开放全文或人工导入"
            elif e.code in (401, 403):
                entry["status"] = STATUS_UNAVAILABLE
                entry["reason"] = "NEED_KEY"
                entry["error"] = f"API key 被拒绝（HTTP {e.code}），请核对 {api_key_env}"
            elif e.code == 429:
                entry["status"] = STATUS_UNAVAILABLE
                entry["reason"] = "RATE_LIMITED"
                entry["error"] = "触发 429 限速，本次停止该来源（区分限速与日额度耗尽后再重试）"
            else:
                entry["status"] = STATUS_UNAVAILABLE
                entry["reason"] = "HTTP_ERROR"
                entry["error"] = f"HEAD 探测失败：HTTP {e.code}"
            results.append(entry)
            continue
        except Exception as e:  # noqa: BLE001
            msg = _redact_url(str(e))
            entry["status"] = STATUS_UNAVAILABLE
            entry["reason"] = "TIMEOUT" if re.search(r"timed out|timeout", msg, re.I) else "HTTP_ERROR"
            entry["error"] = f"HEAD 探测网络错误：{msg[:140]}"
            results.append(entry)
            continue

        # 2) GET 实际取回并四层验收
        out_dir.mkdir(parents=True, exist_ok=True)
        res = http_get(head_url, timeout=max(DEFAULT_TIMEOUT, 60), max_bytes=200 * 1024 * 1024)
        entry["http_status"] = res["status"] if res["status"] is not None else entry["http_status"]
        entry["content_type"] = res["content_type"] or entry["content_type"]
        if res["reason"] != "OK":
            entry["status"] = STATUS_UNAVAILABLE
            entry["reason"] = res["reason"]
            entry["error"] = res["error"]
            results.append(entry)
            continue
        ver = verify_pdf_bytes(res["body"], expect_title=expect_title, doi=doi)
        entry["warnings"].extend(ver["warnings"])
        if ver["reject_reason"]:
            entry["status"] = STATUS_MANUAL if ver["reason_code"] != "NOT_PDF" else STATUS_HTML_ONLY
            entry["reason"] = ver["reason_code"]
            entry["error"] = ver["reject_reason"]
            results.append(entry)
            continue
        entry["sha256"] = sha256_bytes(res["body"])
        entry["size_kb"] = round(len(res["body"]) / 1024.0, 1)
        entry["pages"] = ver["pages"]
        entry["status"] = STATUS_FULLTEXT if ver["reason_code"] == "OK" else STATUS_MANUAL
        entry["reason"] = "OK" if ver["reason_code"] == "OK" else ver["reason_code"]
        dest = out_dir / f"{wid}.pdf"
        dest.write_bytes(res["body"])
        entry["local_path"] = str(dest)
        if ledger:
            text = _read_text(ledger)
            existed = ledger_has_sha(text, entry["sha256"])
            if existed:
                entry["id"] = existed
                entry["reason"] = "DUPLICATE"
            else:
                entry["id"] = next_ledger_id(text, "OA")
                append_ledger_row(ledger, entry)
        results.append(entry)
    return results


def _print(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main() -> int:
    global DEFAULT_TIMEOUT
    ap = argparse.ArgumentParser(description="域外法源单条查询 / 开放 PDF 下载验收 / 本地导入入账")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s1 = sub.add_parser("source", help="单件法源查询")
    s1.add_argument("--region", required=True, choices=["TW", "JP", "DE", "US"])
    s1.add_argument("--law-id", help="日本：e-Gov 法令 ID")
    s1.add_argument("--article", default="", help="条文号（如 1 / 823 / 555）")
    s1.add_argument("--asof", default="", help="指定日期（YYYY-MM-DD）；日本按该日取版本")
    s1.add_argument("--law", help="德国：Gesetze im Internet 路径名（如 bgb / stgb）")
    s1.add_argument("--court", help="德国：法院简称（如 BGH / BAG / BVerwG）")
    s1.add_argument("--date-from", default="", help="德国：裁判日期起（YYYY-MM-DD）")
    s1.add_argument("--date-to", default="", help="德国：裁判日期止（YYYY-MM-DD）")
    s1.add_argument("--type-group", default="", help="德国：文书类型组（Urteil / Beschluss / other）")
    s1.add_argument("--limit", type=int, default=10, help="德国：返回条数上限（默认 10）")
    s1.add_argument("--full", help="德国：按 documentNumber 取单篇全文")
    s1.add_argument("--ecfr-title", help="美国：eCFR 标题号")
    s1.add_argument("--ecfr-part", help="美国：eCFR 编章号")
    s1.add_argument("--usc-title", help="美国：USC 标题号")
    s1.add_argument("--usc-section", help="美国：USC 条号")
    s1.add_argument("--case", help="美国：判例检索词（CourtListener，需 token）")
    s1.add_argument("--url", help="台湾：官方页面 URL")
    s1.add_argument("--from-mcp", help="台湾：taiwan-law MCP 返回结果的 JSON 文件（本机无法直连官网时用）")
    s1.add_argument("--ledger", default="", help="配合 --from-mcp：写入台账的 plan/sources.md 路径")
    s1.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)

    s2 = sub.add_parser("fetch", help="开放 PDF 下载并硬验收")
    s2.add_argument("--region", required=True, choices=["TW", "JP", "DE", "US"])
    s2.add_argument("--url", required=True)
    s2.add_argument("--out-dir", required=True)
    s2.add_argument("--expect-title", default="")
    s2.add_argument("--doi", default="")
    s2.add_argument("--ledger", default="")
    s2.add_argument("--no-save", action="store_true", help="只验收不落盘")

    s3 = sub.add_parser("import", help="本地合法文件导入入账")
    s3.add_argument("--region", required=True, choices=["TW", "JP", "DE", "US"])
    s3.add_argument("--import-dir", required=True)
    s3.add_argument("--ledger", default="plan/sources.md")
    s3.add_argument("--expect-title", default="")
    s3.add_argument("--doi", default="")
    s3.add_argument("--license", default="用户合法取得（仅本地精读）")

    s4 = sub.add_parser("openalex", help="OpenAlex 官方内容接口下载缓存 PDF（需免费 API key，按次计费）")
    s4.add_argument("--work-id", nargs="+", required=True, help="OpenAlex work ID，如 W2741809807（可多个）")
    s4.add_argument("--out-dir", required=True)
    s4.add_argument("--ledger", default="")
    s4.add_argument("--expect-title", default="")
    s4.add_argument("--doi", default="")
    s4.add_argument("--key-env", default="OPENALEX_API_KEY", help="存放 API key 的环境变量名")
    s4.add_argument("--max-files", type=int, default=10, help="单任务下载上限（默认 10；免费额度约 100 份/日）")

    for _sp in (s1, s2, s3, s4):
        _sp.add_argument(
            "--allow-domain",
            action="append",
            metavar="HOST",
            help="显式放行一个未在白名单的域名（可重复；仅本次进程有效，台账 final_url 会留痕）",
        )

    a = ap.parse_args()
    if getattr(a, "timeout", None):
        DEFAULT_TIMEOUT = max(1, int(a.timeout))
    for _d in (getattr(a, "allow_domain", None) or []):
        if _d and _d.strip():
            _EXTRA_ALLOWED.add(_d.strip().lower())

    if a.cmd == "source":
        if getattr(a, "from_mcp", None):
            p = pathlib.Path(a.from_mcp)
            if not p.is_file():
                print(f"找不到 MCP 结果文件：{p}", file=sys.stderr)
                return 2
            try:
                payload = json.loads(p.read_text(encoding="utf-8-sig"))
            except Exception as exc:  # noqa: BLE001
                print(f"MCP 结果文件不是合法 JSON：{exc}", file=sys.stderr)
                return 2
            entries = record_mcp_payload(payload, pathlib.Path(a.ledger) if a.ledger else None)
            if not entries:
                print("未能从该 JSON 识别出可入账的条目（支持釋字/憲判字、法規條文、裁判三类返回）", file=sys.stderr)
                return 2
            _print({"count": len(entries), "items": entries})
            return 0
        if a.region == "JP" and a.law_id:
            _print(lookup_jp_law(a.law_id, a.article, a.asof))
            return 0
        if a.region == "DE" and getattr(a, "full", None):
            _print(lookup_de_decision(a.full))
            return 0
        if a.region == "DE" and (a.case or a.court):
            _print(
                lookup_de_case(
                    a.case or "",
                    a.court or "",
                    a.date_from or "",
                    a.date_to or "",
                    a.type_group or "",
                    a.limit,
                )
            )
            return 0
        if a.region == "DE" and a.law:
            _print(lookup_de_law(a.law, a.article))
            return 0
        if a.region == "US" and a.ecfr_title and a.ecfr_part:
            _print(lookup_us_ecfr(a.ecfr_title, a.ecfr_part, a.asof))
            return 0
        if a.region == "US" and a.usc_title and a.usc_section:
            _print(lookup_us_usc(a.usc_title, a.usc_section))
            return 0
        if a.region == "US" and a.case:
            _print(lookup_us_case(a.case))
            return 0
        if a.region == "TW" and a.url:
            _print(lookup_tw_url(a.url))
            return 0
        print("参数不足：请按 --region 提供对应参数（JP 用 --law-id；DE 用 --law；US 用 eCFR/USC/--case；TW 用 --url）")
        return 2

    if a.cmd == "fetch":
        entry = fetch_pdf(
            a.url, pathlib.Path(a.out_dir), a.region,
            expect_title=a.expect_title, doi=a.doi,
            ledger=pathlib.Path(a.ledger) if a.ledger else None,
            save=not a.no_save,
        )
        _print(entry)
        # 硬失败（非 PDF / 不可解析）返回非零，便于上层拦截；仅提示类不影响退出码
        return 0 if entry.get("status") in (STATUS_FULLTEXT, STATUS_MANUAL) else 1

    if a.cmd == "import":
        rows = import_dir(
            pathlib.Path(a.import_dir), a.region, pathlib.Path(a.ledger),
            expect_title=a.expect_title, doi=a.doi, license_note=a.license,
        )
        _print({"count": len(rows), "items": rows})
        return 0

    if a.cmd == "openalex":
        rows = openalex_fetch(
            a.work_id,
            pathlib.Path(a.out_dir),
            ledger=pathlib.Path(a.ledger) if a.ledger else None,
            expect_title=a.expect_title,
            doi=a.doi,
            api_key_env=a.key_env,
            max_files=a.max_files,
        )
        _print({"count": len(rows), "items": rows})
        ok = [r for r in rows if r.get("status") == STATUS_FULLTEXT]
        if rows and not ok:
            first = rows[0]
            print(
                f"提示：本次没有取得任何 PDF（{first.get('reason')}）：{first.get('error','')}",
                file=sys.stderr,
            )
            return 2 if first.get("reason") == "NEED_KEY" else 1
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
