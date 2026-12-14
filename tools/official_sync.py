#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同步「公安」「信访」两个学科的官方公开法律文本（只用标准库）。

来源
  国家法律法规数据库（全国人大）  https://flk.npc.gov.cn/
  中国政府网（规章 / 国务院公报） https://www.gov.cn/
  国家信访局                      https://www.gjxfj.gov.cn/

产物（与主站原有 data/ 下的目录、正文完全分开，避免被主站同步覆盖）
  data/official-catalog.json / official-catalog.js
  data/official-laws/<lawId>.json
  data/official-manifest.json
  data/official-sync-state.json
  data/official-last-check.json       每次运行都写，用于页面的“上次核对”
  data/official-last-update.json      有变化时写
  data/official-changelog/YYYY-MM-DD.json
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
OFFICIAL_LAWS_DIR = os.path.join(DATA_DIR, "official-laws")
CATALOG_JSON = os.path.join(DATA_DIR, "official-catalog.json")
CATALOG_JS = os.path.join(DATA_DIR, "official-catalog.js")
MANIFEST = os.path.join(DATA_DIR, "official-manifest.json")
STATE = os.path.join(DATA_DIR, "official-sync-state.json")
LAST_CHECK = os.path.join(DATA_DIR, "official-last-check.json")
LAST_UPDATE = os.path.join(DATA_DIR, "official-last-update.json")
CHANGELOG_DIR = os.path.join(DATA_DIR, "official-changelog")

TZ = timezone(timedelta(hours=8))
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
FLK_BASE = "https://flk.npc.gov.cn"
FLK_SEARCH = FLK_BASE + "/law-search/search/list"
FLK_DETAIL = FLK_BASE + "/law-search/search/flfgDetails"
FLK_DOWNLOAD = FLK_BASE + "/law-search/download/pc"
SXX_LABELS = {
    "1": "已废止",
    "2": "已修改",
    "3": "现行有效",
    "4": "尚未生效",
}

# ---------------------------------------------------------------- 配置：48 部法律

POLICE_GOV = "https://www.gov.cn/zhengce/"
XINFANG_GOV = "https://www.gjxfj.gov.cn/"

POLICE = [
    # 组织、执法与监督（7）
    ("中华人民共和国人民警察法", "flk", None),
    ("公安机关办理行政案件程序规定", "gov", "https://www.gov.cn/zhengce/2021-12/25/content_5712865.htm"),
    ("中华人民共和国人民警察使用警械和武器条例", "flk", None),
    ("公安机关督察条例", "flk", None),
    ("公安机关组织管理条例", "flk", None),
    ("中华人民共和国人民警察警衔条例", "flk", None),
    ("公安机关维护民警执法权威工作规定", "gov", "https://www.gov.cn/zhengce/2021-12/25/content_5712882.htm"),
    # 交通管理（5）
    ("中华人民共和国道路交通安全法", "flk", None),
    ("中华人民共和国道路交通安全法实施条例", "flk", None),
    ("道路交通事故处理程序规定", "gov", "https://www.gov.cn/zhengce/2021-12/25/content_5712900.htm"),
    ("机动车驾驶证申领和使用规定", "gazette", "https://www.gov.cn/gongbao/2025/issue_11866/202502/content_7004031.html"),
    ("机动车登记规定", "gov", "https://www.gov.cn/zhengce/2021-12/27/content_5712879.htm"),
    # 户政与出入境（4）
    ("中华人民共和国居民身份证法", "flk", None),
    ("中华人民共和国户口登记条例", "flk", None),
    ("中华人民共和国出境入境管理法", "flk", None),
    ("中华人民共和国护照法", "flk", None),
    # 禁毒、反诈与网络（5）
    ("中华人民共和国禁毒法", "flk", None),
    ("戒毒条例", "flk", None),
    ("中华人民共和国反电信网络诈骗法", "flk", None),
    ("中华人民共和国网络安全法", "flk", None),
    ("中华人民共和国数据安全法", "flk", None),
    # 危爆、场所与行业管理（7）
    ("中华人民共和国枪支管理法", "flk", None),
    ("民用爆炸物品安全管理条例", "flk", None),
    ("烟花爆竹安全管理条例", "flk", None),
    ("危险化学品安全管理条例", "flk", None),
    ("娱乐场所管理条例", "flk", None),
    ("旅馆业治安管理办法", "flk", None),
    ("保安服务管理条例", "flk", None),
    # 其他常用（5）
    ("中华人民共和国反恐怖主义法", "flk", None),
    ("中华人民共和国集会游行示威法", "flk", None),
    ("中华人民共和国未成年人保护法", "flk", None),
    ("中华人民共和国预防未成年人犯罪法", "flk", None),
    ("中华人民共和国突发事件应对法", "flk", None),
]

XINFANG = [
    # 信访核心法规（3）
    ("信访工作条例", "gjxfj", "https://www.gjxfj.gov.cn/2022-04/08/c_1310549186.htm"),
    ("依法分类处理信访诉求工作规则", "gjxfj", "https://www.gjxfj.gov.cn/2022-07/01/c_1211663283.htm"),
    ("信访事项办理群众满意度评价工作办法（试行）", "gjxfj", "https://www.gjxfj.gov.cn/2022-06/07/c_1310616142.htm"),
    # 常见信访诉求领域（12）
    ("中华人民共和国土地管理法", "flk", None),
    ("中华人民共和国土地管理法实施条例", "flk", None),
    ("国有土地上房屋征收与补偿条例", "flk", None),
    ("中华人民共和国城乡规划法", "flk", None),
    ("中华人民共和国劳动法", "flk", None),
    ("中华人民共和国劳动合同法", "flk", None),
    ("中华人民共和国劳动争议调解仲裁法", "flk", None),
    ("保障农民工工资支付条例", "flk", None),
    ("中华人民共和国社会保险法", "flk", None),
    ("中华人民共和国环境保护法", "flk", None),
    ("中华人民共和国农村土地承包法", "flk", None),
    ("中华人民共和国退役军人保障法", "flk", None),
]


def _entries():
    out = []
    for i, (title, kind, url) in enumerate(POLICE):
        out.append({
            "id": 900101 + i, "subjectId": 900001, "subjectTitle": "公安",
            "title": title, "sourceType": kind, "sourceUrl": url, "order": i,
        })
    for i, (title, kind, url) in enumerate(XINFANG):
        out.append({
            "id": 900201 + i, "subjectId": 900002, "subjectTitle": "信访",
            "title": title, "sourceType": kind, "sourceUrl": url, "order": i,
        })
    return out


ENTRIES = _entries()
assert len(POLICE) == 33 and len(XINFANG) == 15 and len(ENTRIES) == 48

# ---------------------------------------------------------------- 基础工具


def now_iso():
    return datetime.now(TZ).isoformat(timespec="seconds")


def today():
    return datetime.now(TZ).strftime("%Y-%m-%d")


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def atomic_write_bytes(path, data):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp." + str(os.getpid()) + "." + str(time.time_ns())
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        last = None
        for _ in range(8):
            try:
                os.replace(tmp, path)
                return
            except PermissionError as exc:
                last = exc
                time.sleep(0.15)
        if last:
            raise last
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def atomic_write_text(path, text):
    atomic_write_bytes(path, text.encode("utf-8"))


def write_json(path, obj, indent=2):
    atomic_write_text(path, json.dumps(obj, ensure_ascii=False, indent=indent) + "\n")


class HttpError(RuntimeError):
    pass


def _decode(raw, content_type=""):
    charset = ""
    m = re.search(r'charset\s*=\s*["\']?([\w-]+)', content_type or "", re.I)
    if m:
        charset = m.group(1)
    if not charset:
        m = re.search(br'charset\s*=\s*["\']?([\w-]+)', raw[:4096], re.I)
        if m:
            charset = m.group(1).decode("ascii", "ignore")
    for enc in ([charset] if charset else []) + ["utf-8", "gb18030"]:
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "replace")


def http_bytes(url, data=None, headers=None, timeout=45, retries=3, retry_delay=1.5):
    h = {"User-Agent": UA, "Accept": "*/*"}
    if headers:
        h.update(headers)
    last = None
    for attempt in range(max(1, retries)):
        req = urllib.request.Request(url, data=data, headers=h,
                                     method="POST" if data is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code in (400, 401, 403, 404, 405, 410):
                raise HttpError("HTTP %s %s" % (exc.code, url)) from exc
            if attempt == retries - 1:
                raise
        except Exception as exc:
            last = exc
            if attempt == retries - 1:
                raise
        time.sleep(retry_delay * (attempt + 1))
    raise last or HttpError("request failed")


def http_json(url, payload=None, headers=None, timeout=45, retries=3):
    h = {"Accept": "application/json, text/plain, */*"}
    if headers:
        h.update(headers)
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        h.setdefault("Content-Type", "application/json;charset=UTF-8")
    raw, _ = http_bytes(url, data=body, headers=h, timeout=timeout, retries=retries)
    return json.loads(raw.decode("utf-8-sig"))


def http_text(url, timeout=45, retries=3):
    raw, headers = http_bytes(url, timeout=timeout, retries=retries)
    return _decode(raw, headers.get("Content-Type") or headers.get("content-type") or "")


# ---------------------------------------------------------------- 文本 / 结构解析

_NUM = r"[一二三四五六七八九十百千万零〇两\d]+"
TOP_RE = re.compile(r"^第\s*(" + _NUM + r")\s*(分编|编|章)\s*(.*)$")
SECTION_RE = re.compile(r"^第\s*(" + _NUM + r")\s*节\s*(.*)$")
ARTICLE_RE = re.compile(r"^第\s*(" + _NUM + r")\s*条(?:\s*之\s*(" + _NUM + r"))?\s*(.*)$")
_SPACE_RE = re.compile(r"[\s\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+")


def clean_text(value):
    return _SPACE_RE.sub(" ", str(value or "")).strip()


def norm_title(value):
    value = clean_text(value)
    value = value.replace("《", "").replace("》", "")
    value = value.replace("（", "(").replace("）", ")")
    return re.sub(r"\s+", "", value)


def titles_equal(a, b):
    a, b = norm_title(a), norm_title(b)
    if a == b:
        return True
    prefix = "中华人民共和国"
    if a.startswith(prefix) and a[len(prefix):] == b:
        return True
    if b.startswith(prefix) and b[len(prefix):] == a:
        return True
    return False


def heading_key(value):
    value = clean_text(value)
    m = TOP_RE.match(value) or SECTION_RE.match(value)
    if m:
        kind = m.group(2) if m.re is TOP_RE else "节"
        return "第%s%s" % (m.group(1), kind) + re.sub(r"\s+", "", m.group(3) if m.re is TOP_RE else m.group(2))
    return re.sub(r"\s+", "", value)


def normalize_line(value):
    """统一标题/条号格式，保证前端 RE_HEADING / RE_ARTICLE 能识别。"""
    s = clean_text(value)
    m = TOP_RE.match(s)
    if m:
        num, kind, rest = m.groups()
        rest = re.sub(r"\s+", "", rest)
        return "第%s%s%s" % (num, kind, (" " + rest) if rest else "")
    m = SECTION_RE.match(s)
    if m:
        num, rest = m.groups()
        rest = re.sub(r"\s+", "", rest)
        return "第%s节%s" % (num, (" " + rest) if rest else "")
    m = ARTICLE_RE.match(s)
    if m:
        num, alt, rest = m.groups()
        no = "第%s条%s" % (num, ("之" + alt) if alt else "")
        rest = clean_text(rest)
        return no + ((" " + rest) if rest else "")
    return s


def parse_document(entry, raw_paragraphs, history_override=None):
    """把官方网页/Word 的段落切成标题、题注、章节和条文。"""
    title = entry["title"]
    paras = []
    for p in raw_paragraphs:
        t = clean_text(p)
        if t:
            paras.append(t)

    target = norm_title(title)
    title_idx = None
    for i, p in enumerate(paras):
        if titles_equal(p, title):
            title_idx = i
            break
    if title_idx is None:
        for i, p in enumerate(paras):
            n = norm_title(p)
            if target and target in n and len(n) <= len(target) + 30:
                title_idx = i
                break
    after_title = title_idx + 1 if title_idx is not None else 0

    first_article = None
    for i in range(after_title, len(paras)):
        if ARTICLE_RE.match(paras[i]):
            first_article = i
            break

    preamble = []
    if first_article is None:
        body_start = after_title
        if history_override:
            preamble = [clean_text(history_override)]
    else:
        tops = [i for i in range(after_title, first_article) if TOP_RE.match(paras[i])]
        if tops:
            first_heading = tops[0]
            first_norm = heading_key(paras[first_heading])
            occ = [i for i in tops if heading_key(paras[i]) == first_norm]
            body_start = occ[-1]
            toc_marker = None
            for i in range(after_title, first_heading):
                if re.sub(r"\s+", "", clean_text(paras[i])) == "目录":
                    toc_marker = i
                    break
            preamble_end = first_heading
            if toc_marker is not None:
                preamble_end = min(preamble_end, toc_marker)
            preamble = paras[after_title:preamble_end]
        else:
            body_start = first_article
            preamble = [
                p for p in paras[after_title:body_start]
                if re.sub(r"\s+", "", clean_text(p)) != "目录"
            ]
        if history_override:
            preamble = [clean_text(history_override)]

    preamble = [clean_text(p) for p in preamble if clean_text(p)]
    # 有些页面在标题后带“（试行）”之类，保留题注；正文从第一个章节/条文开始。
    body_lines = [normalize_line(p) for p in paras[body_start:]]

    has_chapters = any(TOP_RE.match(line) and TOP_RE.match(line).group(2) == "章"
                       for line in body_lines)
    if not has_chapters:
        content = "\n\n".join([title] + preamble + body_lines)
        chapters = [{"id": entry["id"], "title": title, "content": content}]
        law = {
            "id": entry["id"], "title": title, "type": 1,
            "structured": False, "leafCount": 0, "sections": [],
            "order": entry["order"],
        }
        return {"law": law, "chapters": chapters, "structured": False}

    sections = []
    chapters = []
    seq = [entry["id"] * 1000]

    def new_id():
        seq[0] += 1
        return seq[0]

    current_group = None
    current_sub = None
    current_chapter = None
    pending = []

    def finish_chapter():
        nonlocal current_chapter
        if current_chapter is not None:
            chapters.append({
                "id": current_chapter["id"],
                "title": current_chapter["title"],
                "content": "\n\n".join(current_chapter["lines"]),
            })
            current_chapter = None

    for line in body_lines:
        m = TOP_RE.match(line)
        if m:
            kind = m.group(2)
            if kind == "章":
                finish_chapter()
                cid = new_id()
                node = {"id": cid, "title": line, "type": 4, "children": []}
                if current_sub is not None:
                    current_sub["children"].append(node)
                elif current_group is not None:
                    current_group["children"].append(node)
                else:
                    sections.append(node)
                prefix = pending
                pending = []
                current_chapter = {
                    "id": cid, "title": line,
                    "lines": prefix + [line],
                }
            else:
                finish_chapter()
                node = {"id": new_id(), "title": line,
                        "type": 2 if kind == "编" else 3, "children": []}
                if kind == "编":
                    sections.append(node)
                    current_group = node
                    current_sub = None
                else:
                    if current_group is not None:
                        current_group["children"].append(node)
                    elif current_sub is not None:
                        current_sub["children"].append(node)
                    else:
                        sections.append(node)
                    current_sub = node
                pending.append(line)
            continue

        if current_chapter is not None:
            current_chapter["lines"].append(line)
        else:
            pending.append(line)

    finish_chapter()
    if not chapters:
        # 理论上不会发生；保底走单章。
        content = "\n\n".join([title] + preamble + body_lines)
        chapters = [{"id": entry["id"], "title": title, "content": content}]
        sections = []

    # 标题/题注放进第一章开头
    if chapters:
        head = [title] + preamble
        chapters[0]["content"] = "\n\n".join(head + [chapters[0]["content"]])

    structured = bool(sections)
    law = {
        "id": entry["id"], "title": title, "type": 1,
        "structured": structured, "leafCount": len(chapters) if structured else 0,
        "sections": sections, "order": entry["order"],
    }
    return {"law": law, "chapters": chapters, "structured": structured}


# ---------------------------------------------------------------- HTML / Word

VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input",
             "link", "meta", "param", "source", "track", "wbr"}
BLOCK_TAGS = {"p", "div", "li", "tr", "td", "th", "h1", "h2", "h3", "h4",
              "h5", "h6", "blockquote", "section", "article", "br", "hr"}


class _ParagraphParser(HTMLParser):
    def __init__(self, target_id):
        super().__init__(convert_charrefs=True)
        self.target_id = target_id
        self.capturing = False
        self.depth = 0
        self.buf = []
        self.paras = []

    def flush(self):
        text = clean_text("".join(self.buf))
        self.buf = []
        if text:
            self.paras.append(text)

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if not self.capturing:
            if tag == "div" and dict(attrs).get("id") == self.target_id:
                self.capturing = True
                self.depth = 1
            return
        if tag in VOID_TAGS:
            if tag in ("br", "hr"):
                self.flush()
            return
        if tag in BLOCK_TAGS and tag != "div":
            self.flush()
        self.depth += 1

    def handle_startendtag(self, tag, attrs):
        if self.capturing and tag.lower() in ("br", "hr"):
            self.flush()

    def handle_endtag(self, tag):
        tag = tag.lower()
        if not self.capturing or tag in VOID_TAGS:
            return
        if tag in BLOCK_TAGS:
            self.flush()
        self.depth -= 1
        if self.depth <= 0:
            self.flush()
            self.capturing = False

    def handle_data(self, data):
        if self.capturing:
            self.buf.append(data)


def extract_paragraphs(html, target_id):
    parser = _ParagraphParser(target_id)
    parser.feed(html)
    parser.close()
    parser.flush()
    return parser.paras


def parse_docx(data):
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        xml = zf.read("word/document.xml")
    root = ET.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    out = []
    for p in root.findall(".//w:p", ns):
        text = "".join((t.text or "") for t in p.findall(".//w:t", ns))
        text = clean_text(text)
        if text:
            out.append(text)
    return out


# ---------------------------------------------------------------- 各官方来源

class FlkClient:
    def __init__(self, force=False):
        self.force = force
        self.last_search = 0.0

    def _wait_search(self):
        wait = 1.0 - (time.time() - self.last_search)
        if wait > 0:
            time.sleep(wait)
        self.last_search = time.time()

    def _search(self, title):
        payload = {
            "searchRange": 1, "sxrq": [], "gbrq": [], "sxx": [],
            "searchType": 1, "xgzlSearch": False, "searchContent": title,
            "pageNum": 1, "pageSize": 10,
        }
        last = None
        for attempt in range(4):
            self._wait_search()
            try:
                data = http_json(
                    FLK_SEARCH, payload,
                    headers={
                        "Referer": FLK_BASE + "/",
                        "Origin": FLK_BASE,
                        "Accept": "application/json, text/plain, */*",
                    },
                    timeout=40, retries=2,
                )
                rows = data.get("rows")
                if rows is None and isinstance(data.get("data"), dict):
                    rows = data["data"].get("rows")
                if rows is None:
                    raise HttpError("flk search returned no rows: %s" % str(data)[:200])
                rows = rows or []
                exact = [
                    row for row in rows
                    if titles_equal(re.sub(r"<[^>]+>", "", row.get("title") or ""), title)
                ]
                if not exact:
                    # 搜索接口偶尔返回模糊结果；这里不做“模糊猜测”，让调用方明确报错。
                    return []
                current = [r for r in exact if str(r.get("sxx")) == "3"]
                pool = current or exact
                pool.sort(
                    key=lambda r: (r.get("gbrq") or "", r.get("sxrq") or ""),
                    reverse=True,
                )
                return pool
            except Exception as exc:
                last = exc
                if attempt < 3:
                    time.sleep(4 + attempt * 5)
        raise last or HttpError("flk search failed")

    @staticmethod
    def same_version(a, b):
        if not isinstance(a, dict) or not isinstance(b, dict):
            return False
        keys = ("bbbs", "gbrq", "sxrq", "sxx")
        return all(str(a.get(k) or "") == str(b.get(k) or "") for k in keys)

    def fetch(self, entry, prev_version=None):
        rows = self._search(entry["title"])
        if not rows:
            raise RuntimeError("国家法律法规数据库未找到精确标题：%s" % entry["title"])
        row = rows[0]
        bbbs = row.get("bbbs")
        if not bbbs:
            raise RuntimeError("国家法律法规数据库结果缺少 bbbs：%s" % entry["title"])
        version = {
            "bbbs": bbbs, "gbrq": row.get("gbrq"), "sxrq": row.get("sxrq"),
            "sxx": row.get("sxx"),
        }
        # 标题、bbbs、公布/施行日期都没变：正文必然未变，直接复用旧 docx 结果。
        if prev_version and self.same_version(prev_version, version):
            return None, version, "https://flk.npc.gov.cn/"
        detail_url = "%s?%s" % (FLK_DETAIL, urllib.parse.urlencode({"bbbs": bbbs}))
        detail = http_json(
            detail_url,
            headers={"Referer": FLK_BASE + "/"},
            timeout=60, retries=3,
        )
        if not detail.get("data"):
            raise RuntimeError("flk detail 无内容：%s" % entry["title"])
        data = detail["data"]
        dl_url = "%s?%s" % (
            FLK_DOWNLOAD,
            urllib.parse.urlencode({"format": "docx", "bbbs": bbbs, "fileId": ""}),
        )
        dl = http_json(dl_url, headers={"Referer": FLK_BASE + "/"}, timeout=60, retries=3)
        url = ((dl.get("data") or {}).get("url")) if isinstance(dl.get("data"), dict) else None
        if not url:
            raise RuntimeError("flk 下载地址缺失：%s" % entry["title"])
        raw, _ = http_bytes(url, timeout=90, retries=3)
        if not raw.startswith(b"PK"):
            raise RuntimeError("flk 返回的不是 docx：%s" % entry["title"])
        paragraphs = parse_docx(raw)
        doc = parse_document(entry, paragraphs)
        status = SXX_LABELS.get(str(row.get("sxx")))
        if status:
            doc["law"]["sourceStatus"] = status
        return doc, version, "https://flk.npc.gov.cn/"


def fetch_gov(entry):
    html = http_text(entry["sourceUrl"], timeout=60, retries=3)
    paragraphs = extract_paragraphs(html, "UCAP-CONTENT")
    if not paragraphs:
        raise RuntimeError("中国政府网页面未提取到正文：%s" % entry["sourceUrl"])
    if entry["sourceType"] == "gazette":
        history = "（2021年12月27日公安部令第162号发布 根据2024年12月21日公安部令第172号修正）"
        doc = parse_document(entry, paragraphs, history_override=history)
        return doc, {"url": entry["sourceUrl"]}, entry["sourceUrl"]
    doc = parse_document(entry, paragraphs)
    return doc, {"url": entry["sourceUrl"]}, entry["sourceUrl"]


def fetch_gjxfj(entry):
    html = http_text(entry["sourceUrl"], timeout=60, retries=3)
    paragraphs = extract_paragraphs(html, "BodyLabel")
    if not paragraphs:
        raise RuntimeError("国家信访局页面未提取到正文：%s" % entry["sourceUrl"])
    # 页面前半截是索引信息 / 印发通知；正文标题后的段落才是规则本身。
    title_idx = None
    for i, p in enumerate(paragraphs):
        if titles_equal(p, entry["title"]):
            title_idx = i
            break
    if title_idx is None:
        raise RuntimeError("国家信访局页面找不到正文标题：%s" % entry["title"])
    doc = parse_document(entry, paragraphs[title_idx:])
    return doc, {"url": entry["sourceUrl"]}, entry["sourceUrl"]


def fetch_official(entry, client):
    kind = entry["sourceType"]
    if kind == "flk":
        return client.fetch(entry)
    if kind in ("gov", "gazette"):
        return fetch_gov(entry)
    if kind == "gjxfj":
        return fetch_gjxfj(entry)
    raise RuntimeError("未知来源类型：%s" % kind)


# ---------------------------------------------------------------- 同步主流程

def doc_hash(title, chapters):
    payload = json.dumps(
        {"title": title, "chapters": chapters},
        ensure_ascii=False, sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def law_chars(chapters):
    return sum(len(ch.get("content") or "") for ch in chapters)


def build_official_catalog(laws_by_subject, generated_at):
    subjects = []
    for sid, stitle, order in ((900001, "公安", 8), (900002, "信访", 9)):
        laws = laws_by_subject.get(sid, [])
        laws.sort(key=lambda x: x.get("order", 0))
        subjects.append({
            "id": sid, "title": stitle, "order": order, "laws": laws,
        })
    law_count = sum(len(s["laws"]) for s in subjects)
    return {
        "meta": {
            "source": "全国人大国家法律法规数据库 / 中国政府网 / 国务院公报 / 国家信访局",
            "generatedAt": generated_at,
            "subjectCount": len(subjects),
            "lawCount": law_count,
        },
        "subjects": subjects,
    }


def _empty_state():
    return {"lastCheckedAt": None, "generatedAt": None, "lawCount": 0}


def run_official_sync(force=False, with_content=True, progress=None, dry_run=False):
    """同步官方目录与正文。返回值包含 changed/content/errors 等，供 server 汇总。"""
    started = time.time()
    checked_at = now_iso()
    old_catalog = read_json(CATALOG_JSON, {}) or {}
    old_manifest = read_json(MANIFEST, {}) or {}
    old_laws_manifest = old_manifest.get("laws") or {}
    old_catalog_laws = {}
    for subject in old_catalog.get("subjects") or []:
        for law in subject.get("laws") or []:
            old_catalog_laws[str(law.get("id"))] = law

    client = FlkClient(force=force)
    new_laws_manifest = {}
    laws_by_subject = {900001: [], 900002: []}
    errors = []
    changed_law_ids = []
    written = 0
    reused = 0

    for idx, entry in enumerate(ENTRIES, 1):
        lid = entry["id"]
        key = str(lid)
        prev_m = old_laws_manifest.get(key) if isinstance(old_laws_manifest, dict) else None
        prev_law = old_catalog_laws.get(key)
        doc_path = os.path.join(OFFICIAL_LAWS_DIR, key + ".json")
        if progress:
            try:
                progress(idx, len(ENTRIES), entry["title"])
            except Exception:
                pass
        try:
            doc = None
            version = None
            source_url = entry.get("sourceUrl") or "https://flk.npc.gov.cn/"
            if entry["sourceType"] == "flk" and not force and prev_m and prev_law \
                    and os.path.exists(doc_path) and prev_m.get("sourceVersion"):
                doc_info, version, source_url = client.fetch(
                    entry, prev_version=prev_m.get("sourceVersion"))
            else:
                doc_info, version, source_url = fetch_official(entry, client)
            if doc_info is None:
                # flk 版本未变，沿用旧文件与旧目录结构。
                law = dict(prev_law)
                law.update({
                    "title": entry["title"],
                    "order": entry["order"],
                    "catalogSource": "official",
                    "sourceType": entry["sourceType"],
                    "sourceUrl": source_url,
                    "contentPath": "data/official-laws/%s.json" % key,
                })
                status = SXX_LABELS.get(str((version or {}).get("sxx")))
                if status:
                    law["sourceStatus"] = status
                new_laws_manifest[key] = dict(prev_m)
                new_laws_manifest[key]["sourceVersion"] = version
                laws_by_subject[entry["subjectId"]].append(law)
                reused += 1
                continue
            law = doc_info["law"]
            chapters = doc_info["chapters"]
            title = law["title"]
            h = doc_hash(title, chapters)
            chars = law_chars(chapters)
            # 更新 law 元信息
            law.update({
                "catalogSource": "official",
                "sourceType": entry["sourceType"],
                "sourceUrl": source_url,
                "contentPath": "data/official-laws/%s.json" % key,
            })
            status = SXX_LABELS.get(str((version or {}).get("sxx")))
            if status:
                law["sourceStatus"] = status

            unchanged = bool(prev_m and prev_m.get("hash") == h and os.path.exists(doc_path))
            if unchanged and prev_law:
                # 正文没变：沿用旧文件，目录结构也沿用旧目录（保持排序等稳定）。
                new_law = dict(prev_law)
                new_law.update({
                    "title": title,
                    "order": entry["order"],
                    "catalogSource": "official",
                    "sourceType": entry["sourceType"],
                    "sourceUrl": source_url,
                    "contentPath": "data/official-laws/%s.json" % key,
                })
                # 效力状态可能随版本变化而正文不变（如废止），不能跟随旧目录丢掉。
                if status:
                    new_law["sourceStatus"] = status
                else:
                    new_law.pop("sourceStatus", None)
                if (prev_law.get("sourceStatus") or None) != (status or None):
                    # 正文没变但效力状态变了，也要记为一次目录更新。
                    changed_law_ids.append(lid)
                law = new_law
                h = prev_m.get("hash") or h
                chars = prev_m.get("chars", chars)
            else:
                written += 1
                if not dry_run:
                    doc = {
                        "id": lid, "title": title,
                        "subjectId": entry["subjectId"],
                        "subjectTitle": entry["subjectTitle"],
                        "chapters": chapters,
                        "hash": h, "chars": chars,
                        "fetchedAt": checked_at,
                        "sourceType": entry["sourceType"],
                        "sourceUrl": source_url,
                    }
                    write_json(doc_path, doc)

            new_laws_manifest[key] = {
                "id": lid, "title": title,
                "subjectId": entry["subjectId"], "subjectTitle": entry["subjectTitle"],
                "hash": h, "chars": chars, "chapters": len(chapters),
                "fetchedAt": checked_at if not unchanged else (prev_m.get("fetchedAt") or checked_at),
                "sourceType": entry["sourceType"], "sourceUrl": source_url,
                "sourceVersion": version,
            }
            laws_by_subject[entry["subjectId"]].append(law)
            if not unchanged:
                changed_law_ids.append(lid)
        except Exception as exc:
            errors.append({"id": lid, "title": entry["title"], "error": str(exc)})
            # 失败时优先保留上一次已发布的数据，避免因为一个源临时波动而整站缺一部法律。
            if prev_m and prev_law and os.path.exists(doc_path):
                laws_by_subject[entry["subjectId"]].append(prev_law)
                new_laws_manifest[key] = prev_m
                reused += 1
            else:
                # 首次抓取失败必须报错，否则会把不完整的目录发布出去。
                pass

    if not with_content:
        # 仅检查模式：不覆盖正文，只写核对记录。
        pass

    generated_at = old_catalog.get("meta", {}).get("generatedAt") or checked_at
    if changed_law_ids or not old_catalog:
        generated_at = checked_at
    new_catalog = build_official_catalog(laws_by_subject, generated_at)
    if not old_catalog.get("meta", {}).get("generatedAt"):
        generated_at = checked_at
    new_catalog["meta"]["generatedAt"] = generated_at

    # 检查是否有任何一部没拿到正文且没有旧数据。
    missing = [e for e in errors
               if not (old_laws_manifest.get(str(e["id"]))
                       and os.path.exists(os.path.join(OFFICIAL_LAWS_DIR, str(e["id"]) + ".json")))]
    valid = new_catalog["meta"]["lawCount"] == len(ENTRIES) and not missing
    changed = bool(changed_law_ids) or (not old_catalog.get("meta", {}).get("generatedAt")) \
        or old_catalog.get("meta", {}).get("lawCount") != len(ENTRIES)

    if not valid:
        # 不发布残缺目录；将本次检查记下来，然后抛错让 CI / 服务端看到。
        check = {
            "checkedAt": checked_at, "changed": False, "ok": False,
            "lawCount": new_catalog["meta"]["lawCount"],
            "errors": errors, "durationMs": int((time.time() - started) * 1000),
        }
        if not dry_run:
            write_json(LAST_CHECK, check)
        first = errors[0] if errors else {"error": "unknown"}
        raise RuntimeError(
            "官方数据同步不完整：%d/%d（%s）"
            % (new_catalog["meta"]["lawCount"], len(ENTRIES), first.get("error") or first)
        )

    if dry_run:
        return {
            "ok": True, "changed": changed, "lawCount": new_catalog["meta"]["lawCount"],
            "errors": errors, "durationMs": int((time.time() - started) * 1000),
        }

    write_json(CATALOG_JSON, new_catalog)
    atomic_write_text(
        CATALOG_JS,
        "window.OFFICIAL_LAW_CATALOG = " + json.dumps(new_catalog, ensure_ascii=False, indent=2) + ";\n",
    )
    write_json(MANIFEST, {
        "generatedAt": generated_at,
        "lawCount": new_catalog["meta"]["lawCount"],
        "totalChars": sum(v.get("chars", 0) for v in new_laws_manifest.values()),
        "laws": new_laws_manifest,
    })
    write_json(STATE, {
        "lastCheckedAt": checked_at,
        "upstreamVersion": "official",
        "generatedAt": generated_at,
        "lawCount": new_catalog["meta"]["lawCount"],
        "errors": errors,
    })
    write_json(LAST_CHECK, {
        "checkedAt": checked_at,
        "changed": changed,
        "ok": True,
        "lawCount": new_catalog["meta"]["lawCount"],
        "errors": errors,
        "durationMs": int((time.time() - started) * 1000),
    })
    if changed or not os.path.exists(LAST_UPDATE):
        write_json(LAST_UPDATE, {
            "at": checked_at,
            "ok": True,
            "changed": changed,
            "changedLawIds": changed_law_ids,
            "lawCount": new_catalog["meta"]["lawCount"],
            "durationMs": int((time.time() - started) * 1000),
        })
    if changed_law_ids:
        write_json(os.path.join(CHANGELOG_DIR, today() + ".json"), {
            "at": checked_at,
            "changedLawIds": changed_law_ids,
            "errors": errors,
        })
    total_chars = sum(v.get("chars", 0) for v in new_laws_manifest.values())
    result = {
        "ok": True, "changed": changed,
        "version": "official",
        "meta": new_catalog["meta"],
        "lawCount": new_catalog["meta"]["lawCount"],
        "written": written,
        "reused": reused,
        "errors": errors,
        "durationMs": int((time.time() - started) * 1000),
        "info": {
            "changedLawIds": changed_law_ids,
            "chars": total_chars,
        },
    }
    return result


def main():
    parser = argparse.ArgumentParser(description="同步公安 / 信访官方数据")
    parser.add_argument("--once", action="store_true", help="运行一次后退出")
    parser.add_argument("--force", action="store_true", help="忽略缓存，全部重新下载")
    parser.add_argument("--dry-run", action="store_true", help="只抓取校验，不写文件")
    parser.add_argument("--only", default="", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.only:
        # 诊断便利：--only 只同步标题包含该关键词的条目（不用于生产）。
        global ENTRIES
        ENTRIES = [e for e in ENTRIES if args.only in e["title"]]
    try:
        result = run_official_sync(force=args.force, with_content=True, dry_run=args.dry_run)
    except Exception as exc:
        print("官方数据同步失败：%s" % exc)
        sys.exit(1)
    print("官方数据同步完成：%d 部，写入 %d 部，复用 %d 部，用时 %d ms" % (
        result.get("lawCount", 0), result.get("written", 0),
        result.get("reused", 0), result.get("durationMs", 0)))
    if result.get("errors"):
        print("警告 / 错误：")
        for item in result["errors"]:
            print("  - %s：%s" % (item.get("title"), item.get("error")))


if __name__ == "__main__":
    main()
