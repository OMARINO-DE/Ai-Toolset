#!/usr/bin/env python3
# confluence_to_openwebui_ingest.py

import os, re, io, json, asyncio, logging, unicodedata
from contextlib import suppress
from datetime import datetime, timezone
from typing import List, Dict, Optional, Tuple
import requests
from atlassian import Confluence

# ---- Optional language detection (soft dependency) ----
try:
    from langdetect import detect as _detect_lang
    def detect_lang(text: str) -> str:
        try:
            code = _detect_lang(text or "")
            return "de" if code == "de" else "en"
        except Exception:
            return "en"
except Exception:
    def detect_lang(_text: str) -> str:
        return "en"

# ---- Table-aware HTML conversion deps (bs4 + pandas + tabulate, with graceful fallback) ----
try:
    from bs4 import BeautifulSoup
    _HAVE_BS4 = True
except Exception:
    _HAVE_BS4 = False

try:
    import pandas as pd
    _HAVE_PANDAS = True
except Exception:
    _HAVE_PANDAS = False

try:
    import tabulate as _tabulate
    _HAVE_TABULATE = True
except Exception:
    _HAVE_TABULATE = False

try:
    from tqdm import tqdm
    _HAVE_TQDM = True
except Exception:
    _HAVE_TQDM = False

# -------- Logging --------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s — %(levelname)s — %(message)s"
)
log = logging.getLogger("ingest")

# -------- Config (env) --------
CONFLUENCE_URL = os.getenv("CONFLUENCE_URL", "https://your-domain.atlassian.net/wiki")
CONFLUENCE_USERNAME = os.getenv("CONFLUENCE_USERNAME")
CONFLUENCE_API_TOKEN = os.getenv("CONFLUENCE_API_TOKEN")
SPACE_KEYS = [s.strip() for s in os.getenv("CONFLUENCE_SPACES", "KUB,TEN,CUR").split(",") if s.strip()]

OPENWEBUI_URL = os.getenv("OPENWEBUI_URL", "http://localhost:8181")
OPENWEBUI_API_KEY = os.getenv("OPENWEBUI_API_KEY")
OPENWEBUI_KB_ID = os.getenv("OPENWEBUI_KB_ID")  # if empty, script creates a KB named "Crawl KB"

# ---- Table conversion settings ----
MAX_TABLE_ROWS_PER_CHUNK = int(os.getenv("MAX_TABLE_ROWS_PER_CHUNK", "50"))
UPLOAD_TABLES_AS_CSV = os.getenv("UPLOAD_TABLES_AS_CSV", "true").lower() in ("1", "true", "yes")
MARKDOWN_EXT = ".md"  # use .md to reflect Markdown content

# ---- Checkpoint settings ----
CHECKPOINT_PATH = os.getenv("CHECKPOINT_PATH", "openwebui_ingest_progress.json")
CHECKPOINT_INTERVAL_SEC = int(os.getenv("CHECKPOINT_INTERVAL_SEC", "300"))  # 5 minutes
CHECKPOINT_VERSION = 1

# ---- Fallback fragment size for stubborn uploads ----
FALLBACK_FRAGMENT_CHARS = int(os.getenv("FALLBACK_FRAGMENT_CHARS", "50000"))

# -------- Clients --------
if not OPENWEBUI_API_KEY:
    raise SystemExit("OPENWEBUI_API_KEY is required")

if not (CONFLUENCE_USERNAME and CONFLUENCE_API_TOKEN):
    log.warning("⚠️  CONFLUENCE_USERNAME / CONFLUENCE_API_TOKEN not set. Set them in env.")

conf = Confluence(url=CONFLUENCE_URL, username=CONFLUENCE_USERNAME, password=CONFLUENCE_API_TOKEN)

JSON_HEADERS = {
    "Authorization": f"Bearer {OPENWEBUI_API_KEY}",
    "Content-Type": "application/json",
    "Accept": "application/json",
}
FILE_HEADERS = {
    "Authorization": f"Bearer {OPENWEBUI_API_KEY}",
    "Accept": "application/json",
}

# -------- Helpers --------
def safe_filename(s: str, max_len: int = 100) -> str:
    # normalize & strip accents
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    # allow only safe chars (no parentheses or weird punctuation)
    s = "".join(ch for ch in s if ch.isalnum() or ch in (" ", "_", "-", ".",))
    s = re.sub(r"\s+", "_", s)
    s = re.sub(r"_+", "_", s).strip("._-")
    return (s[:max_len] or "page").strip("._-")

def with_ext(base: str, ext: str) -> str:
    base = re.sub(r"\.[A-Za-z0-9]+$", "", base)  # drop existing extension
    if not ext.startswith("."):
        ext = "." + ext
    return base + ext

def chunk_text(text: str, max_chars: int = 120_000) -> List[str]:
    """Chunk plain text into ~max_chars blocks (table blocks are pre-chunked in converter)."""
    return [text[i:i+max_chars] for i in range(0, len(text), max_chars)]

def classify_title(title: str):
    m = re.match(r"^\s*(\d+)\.\s*([^(]+?)\s*\(([^)]+)\)\s*$", title or "")
    if m:
        num, cat, grp = m.groups()
        return f"{num}. {cat.strip()} ({grp.strip()})", grp.strip()
    return None, None

def get_breadcrumbs(page: Dict) -> str:
    try:
        crumbs = []
        if "ancestors" in page and isinstance(page["ancestors"], list):
            crumbs = [a.get("title","").strip() for a in page["ancestors"] if a.get("title")]
        crumbs.append((page.get("title") or "").strip())
        crumbs = [c for c in crumbs if c]
        return " > ".join(crumbs) if crumbs else (page.get("title") or "")
    except Exception:
        return (page.get("title") or "")

def build_header(space_name: str, page_id: str, title: str, lang: str,
                 breadcrumbs: str, table_titles: Optional[List[str]] = None,
                 metadata: Optional[Dict] = None) -> str:
    customer_name = space_name or "unknown"   # customer == space name (dynamic)
    category, group = classify_title(title)
    path = f"{space_name} > {breadcrumbs}" if space_name else breadcrumbs
    tags = [customer_name.lower()]
    if group: tags.append(group.lower())
    if category: tags.extend(re.findall(r"[a-zA-Z]+", category.lower()))
    if table_titles: tags.append("table")
    
    # Add Confluence labels as tags
    if metadata and metadata.get("labels"):
        tags.extend([label.lower() for label in metadata["labels"]])
    
    tag_str = ", ".join(sorted(set(t for t in tags if t)))
    tables_section = ""
    if table_titles:
        listed = "\n  - " + "\n  - ".join(table_titles)
        tables_section = f"tables:{listed}\n"
    
    # Build metadata sections
    meta = metadata or {}
    author_section = f"author: {meta.get('author', 'unknown')}\n" if meta.get('author') else ""
    modified_by_section = f"last_modified_by: {meta.get('last_modified_by', 'unknown')}\n" if meta.get('last_modified_by') else ""
    version_section = f"version: {meta.get('version', 1)}\n" if meta.get('version') else ""
    labels_section = ""
    if meta.get("labels"):
        labels_list = "\n  - " + "\n  - ".join(meta["labels"])
        labels_section = f"confluence_labels:{labels_list}\n"
    mentions_section = ""
    if meta.get("mentions"):
        mentions_list = ", ".join(meta["mentions"])
        mentions_section = f"mentions: {mentions_list}\n"
    
    return (
        f"---\n"
        f"kb: {space_name or customer_name}\n"
        f"customer: {customer_name}\n"
        f"group: {group or 'unknown'}\n"
        f"category: {category or 'uncategorized'}\n"
        f"path: {path}\n"
        f"tags: {tag_str}\n"
        f"{tables_section}"
        f"{labels_section}"
        f"{author_section}"
        f"{modified_by_section}"
        f"{version_section}"
        f"{mentions_section}"
        f"confluence_page_id: {page_id}\n"
        f"source_url: {CONFLUENCE_URL}/pages/viewpage.action?pageId={page_id}\n"
        f"version_history_url: {CONFLUENCE_URL}/pages/viewpreviousversions.action?pageId={page_id}\n"
        f"updated_at: {datetime.now(timezone.utc).isoformat()}\n"
        f"lang: {lang}\n"
        f"---\n\n"
    )

def _convert_confluence_macros(soup: BeautifulSoup):
    """Convert Confluence-specific macros to markdown equivalents."""
    
    # Info/Note/Warning boxes
    for macro in soup.find_all("ac:structured-macro", {"ac:name": ["info", "note", "warning", "tip"]}):
        macro_type = macro.get("ac:name", "info").upper()
        body = macro.find("ac:rich-text-body")
        content = body.get_text(strip=True) if body else ""
        icon = {"info": "ℹ️", "note": "📝", "warning": "⚠️", "tip": "💡"}.get(macro.get("ac:name"), "ℹ️")
        md_block = f"\n> {icon} **{macro_type}**\n> {content}\n\n"
        macro.replace_with(soup.new_string(md_block))
    
    # Code blocks
    for macro in soup.find_all("ac:structured-macro", {"ac:name": "code"}):
        lang_param = macro.find("ac:parameter", {"ac:name": "language"})
        language = lang_param.get_text(strip=True) if lang_param else ""
        body = macro.find("ac:plain-text-body")
        code = body.get_text() if body else ""
        md_code = f"\n```{language}\n{code}\n```\n\n"
        macro.replace_with(soup.new_string(md_code))
    
    # Expand macro (collapsible sections)
    for macro in soup.find_all("ac:structured-macro", {"ac:name": "expand"}):
        title_param = macro.find("ac:parameter", {"ac:name": "title"})
        title = title_param.get_text(strip=True) if title_param else "Details"
        body = macro.find("ac:rich-text-body")
        content = body.get_text(strip=True) if body else ""
        md_expand = f"\n<details>\n<summary>{title}</summary>\n\n{content}\n\n</details>\n\n"
        macro.replace_with(soup.new_string(md_expand))
    
    # Draw.io/Gliffy diagrams
    for macro in soup.find_all("ac:structured-macro", {"ac:name": ["drawio", "gliffy"]}):
        name_param = macro.find("ac:parameter", {"ac:name": "name"})
        diagram_name = name_param.get_text(strip=True) if name_param else "Diagram"
        md_diagram = f"\n📊 **Diagram**: {diagram_name} *(Original diagram from Confluence)*\n\n"
        macro.replace_with(soup.new_string(md_diagram))
    
    # LaTeX math
    for macro in soup.find_all("ac:structured-macro", {"ac:name": "latex"}):
        body = macro.find("ac:plain-text-body")
        latex = body.get_text() if body else ""
        md_latex = f"\n$${latex}$$\n\n"
        macro.replace_with(soup.new_string(md_latex))
    
    # Embedded videos/iframes
    for macro in soup.find_all("ac:structured-macro", {"ac:name": ["widget", "iframe"]}):
        url_param = macro.find("ac:parameter", {"ac:name": "url"})
        url = url_param.get_text(strip=True) if url_param else ""
        md_video = f"\n🎥 **Embedded Content**: [{url}]({url})\n\n"
        macro.replace_with(soup.new_string(md_video))

def _simple_strip_html(html: str) -> str:
    html = re.sub(r"<ac:.*?</ac:[^>]+>", "", html or "", flags=re.DOTALL)
    html = re.sub(r"<script.*?>.*?</script>", "", html, flags=re.DOTALL)
    html = re.sub(r"<style.*?>.*?</style>", "", html, flags=re.DOTALL)
    html = re.sub(r"<.*?>", "", html)
    text = re.sub(r"\n{3,}", "\n\n", html).strip()
    return text

# ---- HTML → Markdown with tables (and optional CSV) ----
def html_to_markdown_with_tables(html: str) -> Tuple[str, List[Tuple[str, bytes]], List[str]]:
    if not _HAVE_BS4:
        return _simple_strip_html(html), [], []
    parser = "lxml"
    try:
        soup = BeautifulSoup(html or "", parser)
    except Exception:
        soup = BeautifulSoup(html or "", "html.parser")
    csv_blobs: List[Tuple[str, bytes]] = []
    table_titles: List[str] = []
    for bad in soup.select("script, style"):
        bad.decompose()
    
    # Convert Confluence macros to markdown
    _convert_confluence_macros(soup)
    
    for macro in soup.select("ac\\:structured-macro, ac\\:placeholder, ac\\:link-body"):
        macro.unwrap()
    table_counter = 0
    for tbl in list(soup.find_all("table")):
        table_counter += 1
        caption = ""
        cap_tag = tbl.find("caption")
        if cap_tag:
            caption = cap_tag.get_text(strip=True)
        if not caption:
            caption = f"Table {table_counter}"
        table_titles.append(caption)
        def _cells(tr):
            return [td.get_text(separator=" ", strip=True) for td in tr.find_all(["td","th"])]
        headers = []
        thead = tbl.find("thead")
        if thead:
            hdr_trs = thead.find_all("tr")
            if hdr_trs:
                headers = [_cells(hdr_trs[-1])]
        body_rows = []
        tbody = tbl.find("tbody")
        trs = (tbody.find_all("tr") if tbody else tbl.find_all("tr"))
        if trs:
            if not headers and trs and trs[0].find("th"):
                headers = [_cells(trs[0])]
                trs = trs[1:]
            for tr in trs:
                row = _cells(tr)
                if any(cell != "" for cell in row):
                    body_rows.append(row)
        if _HAVE_PANDAS:
            col_count = 0
            if headers:
                col_count = max(len(headers[0]), max((len(r) for r in body_rows), default=0))
            else:
                col_count = max((len(r) for r in body_rows), default=0)
            cols = (headers[0] if headers else [f"col_{i+1}" for i in range(col_count)])
            cols = cols + [f"col_{i+1}" for i in range(len(cols), col_count)]
            body_rows = [r + [""] * (len(cols) - len(r)) for r in body_rows]
            try:
                df = pd.DataFrame(body_rows, columns=cols)
                md_parts = []
                for start in range(0, len(df), MAX_TABLE_ROWS_PER_CHUNK or 50):
                    part = df.iloc[start:start+(MAX_TABLE_ROWS_PER_CHUNK or 50)]
                    if len(df) == 0:
                        continue
                    if _HAVE_TABULATE:
                        md_parts.append(_tabulate.tabulate(part, headers="keys", tablefmt="github", showindex=False))
                    else:
                        try:
                            md_parts.append(part.to_markdown(index=False))
                        except Exception as e:
                            log.warning(f"pandas failed on table '{caption}': {e}; falling back to simple markdown.")
                            head = list(part.columns)
                            rows = part.values.tolist()
                            md = []
                            if head:
                                md.append("| " + " | ".join(map(str, head)) + " |")
                                md.append("| " + " | ".join(["---"] * len(head)) + " |")
                            for r in rows:
                                md.append("| " + " | ".join(map(lambda x: str(x) if x is not None else "", r)) + " |")
                            md_parts.append("\n".join(md))
                md_blocks = []
                total_parts = len(md_parts) or 1
                if md_parts:
                    for i, md_part in enumerate(md_parts, start=1):
                        title = caption if total_parts == 1 else f"{caption} (part {i}/{total_parts})"
                        md_blocks.append(f"\n### {title}\n\n{md_part}\n")
                else:
                    md_blocks.append(f"\n### {caption}\n\n*(empty table)*\n")
                if UPLOAD_TABLES_AS_CSV and len(body_rows) > 0:
                    from io import StringIO
                    csv_buf = StringIO()
                    df.to_csv(csv_buf, index=False)
                    csv_name = f"{caption.replace(' ', '_').lower()}.csv"
                    csv_blobs.append((csv_name, csv_buf.getvalue().encode("utf-8")))
                marker = soup.new_string("\n".join(md_blocks))
                tbl.replace_with(marker)
            except Exception as e:
                log.warning(f"pandas failed on table '{caption}': {e}; falling back to simple markdown.")
                head = headers[0] if headers else []
                rows = body_rows
                md = []
                if head:
                    md.append("| " + " | ".join(head) + " |")
                    md.append("| " + " | ".join(["---"] * len(head)) + " |")
                for r in rows:
                    md.append("| " + " | ".join(r) + " |")
                md_block = f"\n### {caption}\n\n" + ("\n".join(md) if md else "*(empty table)*") + "\n"
                tbl.replace_with(soup.new_string(md_block))
        else:
            head = headers[0] if headers else []
            rows = body_rows
            if _HAVE_TABULATE and rows:
                try:
                    if head:
                        md_tbl = _tabulate.tabulate(rows, headers=head, tablefmt="github", showindex=False)
                    else:
                        md_tbl = _tabulate.tabulate(rows, tablefmt="github", showindex=False)
                    md_block = f"\n### {caption}\n\n{md_tbl}\n"
                except Exception:
                    md_block = f"\n### {caption}\n\n" + "\n".join(
                        ["| " + " | ".join(head) + " |",
                         "| " + " | ".join(["---"] * len(head)) + " |"] +
                        ["| " + " | ".join(r) + " |" for r in rows]
                    ) + "\n"
            else:
                md = []
                if head:
                    md.append("| " + " | ".join(head) + " |")
                    md.append("| " + " | ".join(["---"] * len(head)) + " |")
                for r in rows:
                    md.append("| " + " | ".join(r) + " |")
                md_block = f"\n### {caption}\n\n" + ("\n".join(md) if md else "*(empty table)*") + "\n"
            tbl.replace_with(soup.new_string(md_block))
    for lvl in range(6, 0, -1):
        for h in soup.find_all(f"h{lvl}"):
            txt = h.get_text(" ", strip=True)
            h.insert_before(soup.new_string("\n" + "#"*lvl + " " + txt + "\n"))
            h.decompose()
    for a in soup.find_all("a"):
        a.replace_with(a.get_text(" ", strip=True))
    for br in soup.find_all(["br", "hr"]):
        br.replace_with("\n")
    text = soup.get_text("\n", strip=False)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text, csv_blobs, table_titles

# -------- Open WebUI API --------
def ensure_knowledge(space_key: str = None) -> str:
    """Return existing or create new knowledge base.
    Uses Confluence space *name* (not key) for KB naming: 'Confluence - <Space Name>'.
    Falls back to key if name cannot be resolved. If OPENWEBUI_KB_ID provided, returns it (legacy mode).
    """
    if OPENWEBUI_KB_ID:
        return OPENWEBUI_KB_ID

    # Resolve space name via Confluence API
    space_name = space_key
    try:
        if space_key:
            space_info = conf.get_space(space_key)
            if isinstance(space_info, dict):
                space_name = space_info.get("name") or space_key
    except Exception as e:
        log.warning(f"Could not resolve space name for '{space_key}': {e}; using key.")

    kb_name = f"Confluence - {space_name}" if space_name else "Crawl KB"
    kb_desc = f"Pages from Confluence space '{space_name}'" if space_name else "Pages ingested by Confluence crawler"

    # Check if knowledge base already exists
    try:
        list_r = requests.get(f"{OPENWEBUI_URL}/api/v1/knowledge/list", headers=JSON_HEADERS, timeout=30)
        if list_r.status_code == 200:
            try:
                kb_items = list_r.json()
                # Support both list response or wrapped {'data': [...]} style
                if isinstance(kb_items, dict) and "data" in kb_items:
                    kb_items = kb_items.get("data", [])
                if isinstance(kb_items, list):
                    for kb in kb_items:
                        name = kb.get("name") or kb.get("title")
                        if name == kb_name:
                            existing_id = kb.get("id") or kb.get("_id")
                            if existing_id:
                                log.info(f"Reusing existing Knowledge '{kb_name}' → {existing_id}")
                                return existing_id
            except Exception as e:
                log.warning(f"Unexpected KB list format when checking existing: {e}")
        else:
            log.warning(f"KB list request returned {list_r.status_code}: {list_r.text[:120]}")
    except Exception as e:
        log.warning(f"Failed to list existing KBs: {e}")

    log.info(f"Creating Knowledge '{kb_name}' ...")
    r = requests.post(f"{OPENWEBUI_URL}/api/v1/knowledge/create",
                      headers=JSON_HEADERS,
                      json={"name": kb_name, "description": kb_desc})
    r.raise_for_status()
    kbid = r.json().get("id") or r.json().get("_id")
    log.info(f"Created Knowledge: {kbid} for space {space_key or 'default'} (KB name: {kb_name})")
    return kbid

def _try_upload_bytes(data: bytes, filename: str, content_type: str) -> str:
    files = {"file": (filename, io.BytesIO(data), content_type)}
    r = requests.post(f"{OPENWEBUI_URL}/api/v1/files/", headers=FILE_HEADERS, files=files, timeout=300)
    if r.status_code >= 400:
        # bubble up full body for debugging
        raise requests.HTTPError(f"{r.status_code} {r.reason}: {r.text}", response=r)
    return r.json()["id"]

def upload_text_file(text: str, filename: str) -> str:
    """
    Robust uploader for text: tries application/octet-stream + .md/.txt and text/plain.
    """
    base = safe_filename(filename)
    variants = [
        (with_ext(base, ".md"), b"text/markdown"),
        (with_ext(base, ".md"), b"application/octet-stream"),
        (with_ext(base, ".txt"), b"application/octet-stream"),
        (with_ext(base, ".txt"), b"text/plain"),
    ]
    data = text.encode("utf-8", errors="replace")
    last_err = None
    for fname, ctype in variants:
        try:
            return _try_upload_bytes(data, fname, ctype.decode())
        except requests.HTTPError as e:
            last_err = e
            log.warning(f"[warn] upload fail {fname} ({ctype.decode()}): {getattr(e.response,'status_code','?')} {getattr(e.response,'text','')[:200]}")
        except Exception as e:
            last_err = e
            log.warning(f"[warn] upload exception {fname}: {e}")
    if last_err:
        raise last_err
    raise RuntimeError("Unknown upload error")

def upload_bytes_as_file(data: bytes, filename: str, content_type: str = "application/octet-stream") -> str:
    base = safe_filename(filename)
    variants = [
        (base, content_type),
        (with_ext(base, ".bin"), "application/octet-stream"),
        (with_ext(base, ".txt"), "text/plain"),
    ]
    last_err = None
    for fname, ctype in variants:
        try:
            return _try_upload_bytes(data, fname, ctype)
        except requests.HTTPError as e:
            last_err = e
            log.warning(f"[warn] bin upload fail {fname} ({ctype}): {getattr(e.response,'status_code','?')} {getattr(e.response,'text','')[:200]}")
        except Exception as e:
            last_err = e
            log.warning(f"[warn] bin upload exception {fname}: {e}")
    if last_err:
        raise last_err
    raise RuntimeError("Unknown upload error")

def attach_file_to_kb(kb_id: str, file_id: str):
    r = requests.post(f"{OPENWEBUI_URL}/api/v1/knowledge/{kb_id}/file/add",
                      headers=JSON_HEADERS, json={"file_id": file_id}, timeout=120)
    if r.status_code >= 400:
        raise requests.HTTPError(f"{r.status_code} {r.reason}: {r.text}", response=r)

def attach_text_as_fragments(kb_id: str, base_name: str, text: str, fragment_len: int = FALLBACK_FRAGMENT_CHARS) -> int:
    n = 0
    for i in range(0, len(text), fragment_len):
        frag = text[i:i+fragment_len]
        fname = f"{base_name}__frag_{i//fragment_len+1:03d}.txt"
        file_id = upload_text_file(frag, fname)
        attach_file_to_kb(kb_id, file_id)
        n += 1
    return n

# -------- Confluence traversal --------
def list_space_pages(space_key: str) -> List[Dict]:
    pages, start = [], 0
    while True:
        batch = conf.get_all_pages_from_space(space=space_key, start=start, limit=100)
        if not batch:
            break
        pages.extend(batch)
        start += 100
    return pages

def fetch_page_raw(page_id: str) -> Optional[Dict]:
    try:
        page = conf.get_page_by_id(page_id, expand="ancestors,body.storage,version,space,metadata.labels,history.lastUpdated")
        title = (page.get("title") or "").strip()
        space_name = (page.get("space") or {}).get("name", "") or "unknown"
        html = page.get("body", {}).get("storage", {}).get("value", "")
        if not title or not html:
            log.warning(f"Skip page {page_id}: missing title/content")
            return None
        
        # Extract enhanced metadata
        metadata = {}
        
        # Version info
        version_info = page.get("version", {})
        metadata["version"] = version_info.get("number", 1)
        
        # Author (creator)
        history = page.get("history", {})
        created_by = history.get("createdBy", {})
        metadata["author"] = created_by.get("displayName") or created_by.get("username", "unknown")
        
        # Last modified by
        last_updated = history.get("lastUpdated", {})
        last_updated_by = last_updated.get("by", {})
        metadata["last_modified_by"] = last_updated_by.get("displayName") or last_updated_by.get("username", "unknown")
        
        # Labels/tags
        labels_data = page.get("metadata", {}).get("labels", {}).get("results", [])
        metadata["labels"] = [label.get("name", "") for label in labels_data if label.get("name")]
        
        # Extract @mentions from HTML
        mentions = re.findall(r'<ri:user[^>]*ri:username="([^"]+)"', html or "")
        mentions.extend(re.findall(r'<ac:link><ri:user[^>]*ri:username="([^"]+)"', html or ""))
        metadata["mentions"] = list(set(mentions)) if mentions else []
        
        return {
            "page": page,
            "title": title,
            "space_name": space_name,
            "html": html,
            "metadata": metadata
        }
    except Exception as e:
        log.error(f"Error fetching page {page_id}: {e}")
        return None

# -------- Checkpoint utilities --------
def _atomic_write_json(path: str, data: dict):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)

def _load_checkpoint(path: str) -> Optional[dict]:
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        log.warning(f"Could not read checkpoint '{path}': {e}")
        return None

def _snapshot(progress: dict) -> dict:
    # Build per-space stats for UI dashboard
    spaces_struct = {}
    raw_spaces = progress.get("spaces", {})
    for sk, meta in raw_spaces.items():
        total_pages = meta.get("total_pages", 0)
        done_pages = meta.get("done_pages", [])
        spaces_struct[sk] = {
            "total_pages": total_pages,
            "done_pages": done_pages,
            "done_count": len(done_pages),
            "remaining": max(0, total_pages - len(done_pages))
        }

    snap = {
        "version": CHECKPOINT_VERSION,
        "space_kb_map": progress.get("space_kb_map", {}),
        "spaces": spaces_struct,
        "started_at": progress.get("started_at"),
        "last_update": datetime.now(timezone.utc).isoformat(),
        "discovered_total": progress.get("discovered_total", 0),
        "completed": sorted(list(progress.get("completed", set()))),
        "failed_count": len(progress.get("failed", {})),
        "csv_failed_count": len(progress.get("csv_failed", {})),
        "skipped_count": len(progress.get("skipped", set())),
        "stats": {
            "done": progress.get("done", 0),
            "skipped": len(progress.get("skipped", set())),
            "failed": len(progress.get("failed", {})),
            "remaining_estimate": max(0, progress.get("discovered_total", 0) - progress.get("done", 0)),
        },
    }
    if progress.get("failed"):
        snap["failed"] = {k: (v[:200] + "…") if isinstance(v, str) and len(v) > 200 else v
                           for k, v in progress["failed"].items()}
    if progress.get("csv_failed"):
        snap["csv_failed"] = {k: (v[:200] + "…") if isinstance(v, str) and len(v) > 200 else v
                               for k, v in progress["csv_failed"].items()}
    return snap

async def _periodic_checkpoint(progress: dict, lock: asyncio.Lock, path: str, interval_sec: int):
    try:
        while True:
            await asyncio.sleep(interval_sec)
            async with lock:
                _atomic_write_json(path, _snapshot(progress))
                log.info(f"💾 Progress checkpoint saved → {path}")
    except asyncio.CancelledError:
        return

# -------- Ingestion --------
async def ingest_spaces(space_keys: List[str], kb_id_override: str = None, concurrency: int = 3):
    # Map each space to its own KB ID
    space_kb_map: Dict[str, str] = {}

    if kb_id_override:
        for sk in space_keys:
            space_kb_map[sk] = kb_id_override
        log.info(f"Using provided KB ID {kb_id_override} for all spaces")
    else:
        for sk in space_keys:
            if not sk:
                continue
            kb_id = ensure_knowledge(sk)
            space_kb_map[sk] = kb_id
            log.info(f"Space '{sk}' → KB ID: {kb_id}")

    # Progress structure now tracks per-space totals and done_pages for UI dashboard
    progress = {
        "space_kb_map": space_kb_map,
        "spaces": {},  # will become {space_key: {total_pages:int, done_pages:[page_id]}}
        "started_at": datetime.now(timezone.utc).isoformat(),
        "discovered_total": 0,
        "completed": set(),
        "failed": {},          # fatal page failures (no content uploaded)
        "csv_failed": {},      # non-fatal CSV attachment failures
        "skipped": set(),
        "done": 0,
    }
    progress_lock = asyncio.Lock()

    ckpt = _load_checkpoint(CHECKPOINT_PATH)
    if ckpt and "completed" in ckpt:
        progress["completed"] = set(map(str, ckpt.get("completed", [])))
        log.info(f"🔁 Resuming: {len(progress['completed'])} pages already completed (from {CHECKPOINT_PATH}).")

    # Discover pages per space and build routing & per-space stats
    page_to_space: Dict[str, str] = {}
    all_page_ids: List[str] = []
    for sk in space_keys:
        if not sk:
            continue
        items = list_space_pages(sk)
        ids = [str(p.get("id")) for p in items if p.get("id")]
        log.info(f"[{sk}] pages discovered: {len(ids)}")
        progress["spaces"][sk] = {"total_pages": len(ids), "done_pages": []}
        for pid in ids:
            page_to_space[pid] = sk
        all_page_ids.extend(ids)

    # Reconcile resume state into per-space done_pages
    if progress["completed"]:
        for pid in list(progress["completed"]):
            sk = page_to_space.get(pid)
            if sk and sk in progress["spaces"]:
                progress["spaces"][sk]["done_pages"].append(pid)

    to_process = [pid for pid in all_page_ids if pid not in progress["completed"]]
    progress["discovered_total"] = len(all_page_ids)
    log.info(f"Total discovered: {len(all_page_ids)} | To process (after resume): {len(to_process)}")

    # Write initial checkpoint so UI can show totals immediately
    async with progress_lock:
        _atomic_write_json(CHECKPOINT_PATH, _snapshot(progress))
        log.info(f"💾 Initial progress checkpoint saved → {CHECKPOINT_PATH}")

    cp_task = asyncio.create_task(_periodic_checkpoint(progress, progress_lock, CHECKPOINT_PATH, CHECKPOINT_INTERVAL_SEC))
    sem = asyncio.Semaphore(concurrency)

    # Initialize progress bar
    pbar = None
    if _HAVE_TQDM:
        pbar = tqdm(total=len(to_process), desc="Ingesting pages", unit="page",
                    bar_format="{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}, {rate_fmt}]")

    async def worker(pid: str, idx: int):
        async with sem:
            raw = fetch_page_raw(pid)
            if not raw:
                async with progress_lock:
                    progress["skipped"].add(pid)
                if pbar:
                    pbar.update(1)
                return False

            title = raw["title"]
            space_name = raw["space_name"]
            html = raw["html"]
            page = raw["page"]
            metadata = raw.get("metadata", {})
            
            # Get the correct KB ID for this page's space
            space_key = page_to_space.get(pid)
            page_kb_id = space_kb_map.get(space_key)
            if not page_kb_id:
                log.error(f"No KB ID found for page {pid} in space {space_key}")
                async with progress_lock:
                    progress["skipped"].add(pid)
                if pbar:
                    pbar.update(1)
                return False

            md_body, csv_blobs, table_titles = html_to_markdown_with_tables(html)
            lang = detect_lang(md_body)
            breadcrumbs = get_breadcrumbs(page)
            # Ensure non-empty body to avoid API 400 for empty content
            if not (md_body or "").strip():
                md_body = "\n_(No visible text content extracted from Confluence page.)_\n"
            header = build_header(space_name, pid, title, lang, breadcrumbs, 
                                table_titles=table_titles or None, metadata=metadata)
            body = header + md_body

            chunks = chunk_text(body, max_chars=120_000)
            base_root = safe_filename(f"{space_name}__{title}__{pid}")
            ok_chunks = 0

            for i, chunk in enumerate(chunks, 1):
                base = base_root if len(chunks) == 1 else f"{base_root}_{i:03d}"
                try:
                    file_id = upload_text_file(chunk, with_ext(base, ".md"))
                    attach_file_to_kb(page_kb_id, file_id)
                    log.info(f"[ok] {idx}/{len(to_process)} {pid} → {base}.md → file_id={file_id}")
                    ok_chunks += 1
                    await asyncio.sleep(0.15)
                    continue
                except requests.HTTPError as e:
                    if getattr(e.response, "status_code", None) == 400:
                        log.warning(f"[warn] .md path failed for {base} (400). Trying .txt path...")
                    else:
                        msg = f"[HTTP {getattr(e.response,'status_code','??')}] {pid} {title} (.md) → {getattr(e.response,'text','')[:200]}"
                        log.error(msg)

                # try .txt upload path directly
                try:
                    file_id = upload_text_file(chunk, with_ext(base, ".txt"))
                    attach_file_to_kb(page_kb_id, file_id)
                    log.info(f"[ok] {idx}/{len(to_process)} {pid} → {base}.txt → file_id={file_id}")
                    ok_chunks += 1
                    await asyncio.sleep(0.15)
                    continue
                except Exception as e:
                    log.warning(f"[warn] .txt path also failed for {base}: {e}. Falling back to fragments.")

                # final: fragments
                try:
                    frags_ok = attach_text_as_fragments(page_kb_id, base, chunk, fragment_len=FALLBACK_FRAGMENT_CHARS)
                    if frags_ok > 0:
                        log.info(f"[ok] {idx}/{len(to_process)} {pid} → {frags_ok} fragments attached")
                        ok_chunks += 1
                        await asyncio.sleep(0.1)
                    else:
                        raise RuntimeError("No fragments attached.")
                except Exception as e:
                    msg = f"[!] Fragment fallback failed {pid} {title}: {e}"
                    log.error(msg)
                    async with progress_lock:
                        progress["failed"][pid] = msg

            # CSV companions (robust)
            if csv_blobs:
                for csv_name, csv_bytes in csv_blobs:
                    # Skip empty/near-empty CSV files (only header or whitespace)
                    try:
                        text = csv_bytes.decode("utf-8") if isinstance(csv_bytes, (bytes, bytearray)) else str(csv_bytes)
                    except Exception:
                        try:
                            text = csv_bytes.decode("latin-1", errors="replace")
                        except Exception:
                            text = ""
                    stripped = (text or "").strip()
                    if not stripped:
                        log.warning(f"[skip] {idx}/{len(to_process)} {pid} → {csv_name} (empty CSV)")
                        continue
                    lines = [ln.strip() for ln in stripped.splitlines() if ln.strip()]
                    if len(lines) <= 1:
                        log.warning(f"[skip] {idx}/{len(to_process)} {pid} → {csv_name} (header-only CSV)")
                        continue
                    csv_file = f"{safe_filename(title)}__{csv_name}"
                    try:
                        csv_id = upload_bytes_as_file(csv_bytes, csv_file, content_type="text/csv")
                        attach_file_to_kb(page_kb_id, csv_id)
                        log.info(f"[ok] {idx}/{len(to_process)} {pid} → {csv_file} (CSV) → file_id={csv_id}")
                        await asyncio.sleep(0.1)
                        continue
                    except Exception as e:
                        log.warning(f"[warn] CSV text/csv failed: {e}")
                    try:
                        csv_id = upload_bytes_as_file(csv_bytes, with_ext(csv_file, ".txt"), content_type="text/plain")
                        attach_file_to_kb(page_kb_id, csv_id)
                        log.info(f"[ok] {idx}/{len(to_process)} {pid} → {csv_file}.txt (text/plain) → file_id={csv_id}")
                        await asyncio.sleep(0.1)
                        continue
                    except Exception as e:
                        log.warning(f"[warn] CSV text/plain failed: {e}")
                    try:
                        try:
                            csv_text = csv_bytes.decode("utf-8")
                        except UnicodeDecodeError:
                            csv_text = csv_bytes.decode("latin-1", errors="replace")
                        md_fallback = f"### {csv_name} (CSV)\n\n```csv\n{csv_text}\n```\n"
                        md_name = csv_file.replace(".csv", "_csv.md")
                        md_id = upload_text_file(md_fallback, md_name)
                        attach_file_to_kb(page_kb_id, md_id)
                        log.info(f"[ok] {idx}/{len(to_process)} {pid} → {md_name} (CSV→MD fallback) → file_id={md_id}")
                        await asyncio.sleep(0.1)
                    except Exception as e:
                        msg = f"[!] CSV upload error {pid} {title}: {e}"
                        log.error(msg)
                        async with progress_lock:
                            # CSV errors are non-fatal for the page; track separately
                            progress["csv_failed"][pid] = msg

            if ok_chunks > 0:
                async with progress_lock:
                    progress["completed"].add(pid)
                    progress["done"] = len(progress["completed"])
                    # If this page had temporary failure entries, clear them
                    if pid in progress["failed"]:
                        progress["failed"].pop(pid, None)
                    sk_done = page_to_space.get(pid)
                    if sk_done and sk_done in progress["spaces"]:
                        progress["spaces"][sk_done]["done_pages"].append(pid)
                    # Write incremental checkpoint for UI real-time updates
                    _atomic_write_json(CHECKPOINT_PATH, _snapshot(progress))
            else:
                async with progress_lock:
                    progress["skipped"].add(pid)
                    sk_skip = page_to_space.get(pid)
                    if sk_skip and sk_skip in progress["spaces"]:
                        # skipped pages are not added to done_pages but we still flush checkpoint
                        _atomic_write_json(CHECKPOINT_PATH, _snapshot(progress))

            if pbar:
                pbar.update(1)

            return ok_chunks > 0

    try:
        tasks = [worker(pid, i) for i, pid in enumerate(to_process, 1)]
        for fut in asyncio.as_completed(tasks):
            with suppress(Exception):
                await fut
    finally:
        if pbar:
            pbar.close()
        cp_task.cancel()
        with suppress(asyncio.CancelledError):
            await cp_task
        async with progress_lock:
            _atomic_write_json(CHECKPOINT_PATH, _snapshot(progress))
            log.info(f"💾 Final progress checkpoint saved → {CHECKPOINT_PATH}")

    done = len(progress["completed"])
    skipped = len(progress["skipped"])
    failed = len(progress["failed"])  # fatal failures only
    csv_failed = len(progress.get("csv_failed", {}))
    log.info(
        f"✅ Ingestion finished. Pages ok: {done}, skipped: {skipped}, failed: {failed}, csv_failed: {csv_failed}, total discovered: {progress['discovered_total']}"
    )

# -------- CLI --------
if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser("Confluence → Open WebUI Knowledge ingester (table-aware, resumable, robust uploads)")
    ap.add_argument("--spaces", help="Comma-separated Confluence space keys (overrides CONFLUENCE_SPACES)")
    ap.add_argument("--kb-id", help="Open WebUI Knowledge ID (overrides OPENWEBUI_KB_ID)")
    ap.add_argument("--concurrency", type=int, default=3, help="Parallel uploads (default 3)")
    args = ap.parse_args()

    if args.spaces:
        SPACE_KEYS = [s.strip() for s in args.spaces.split(",") if s.strip()]
    
    # If kb_id provided, use it for all spaces. Otherwise, create per-space KBs
    kb_id_override = args.kb_id or OPENWEBUI_KB_ID
    
    if kb_id_override:
        log.info(f"Using single KB ID {kb_id_override} for all spaces (legacy mode)")
    else:
        log.info("Creating separate knowledge base for each Confluence space")

    asyncio.run(ingest_spaces(SPACE_KEYS, kb_id_override=kb_id_override, concurrency=args.concurrency))
