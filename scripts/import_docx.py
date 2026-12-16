#!/usr/bin/env python3
"""
Convert Microsoft Word (.docx) essays into structured HTML articles + metadata JSON
for the static site generator. Uses Python standard library only (no external deps).

Preserves:
- Headings (h2, h3, h4) + smart bold numbered section headings
- Paragraphs, bold, italic, underline, superscript/subscript, hyperlinks
- Ordered and unordered lists
- Tables (including colspan/rowspan and preceding "Bảng ..." captions)
- Embedded images extracted to content/media/<slug>/ (with zoomable figure + caption)
- Footnotes and endnotes
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
INBOX_DIR = ROOT_DIR / "docx_inbox"
ARTICLES_DIR = ROOT_DIR / "content" / "articles"
MEDIA_DIR = ROOT_DIR / "content" / "media"

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "v": "urn:schemas-microsoft-com:vml",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
}

W = f"{{{NS['w']}}}"
R = f"{{{NS['r']}}}"
A = f"{{{NS['a']}}}"
V = f"{{{NS['v']}}}"
MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
WEB_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}


def slugify(text: str) -> str:
    """Convert Vietnamese or Unicode text into a clean ASCII URL slug."""
    text = text.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug[:80] or "bai-viet"


def read_xml_from_zip(zf: zipfile.ZipFile, member: str) -> ET.Element | None:
    if member not in zf.namelist():
        return None
    with zf.open(member) as f:
        return ET.fromstring(f.read())


def load_relationships(zf: zipfile.ZipFile, rel_path: str) -> dict[str, tuple[str, str]]:
    """Return {rId: (type, target)} from a .rels file."""
    root = read_xml_from_zip(zf, rel_path)
    rels: dict[str, tuple[str, str]] = {}
    if root is None:
        return rels
    for rel in root.findall("rel:Relationship", NS):
        rid = rel.attrib.get("Id", "")
        rtype = rel.attrib.get("Type", "")
        target = rel.attrib.get("Target", "")
        if rid:
            rels[rid] = (rtype, target)
    return rels


def load_style_map(zf: zipfile.ZipFile) -> dict[str, str]:
    """Map styleId -> lowercase style name (e.g. 'heading 1', 'caption')."""
    root = read_xml_from_zip(zf, "word/styles.xml")
    styles: dict[str, str] = {}
    if root is None:
        return styles
    for st in root.findall("w:style", NS):
        sid = st.attrib.get(f"{W}styleId", "")
        name_el = st.find("w:name", NS)
        sname = name_el.attrib.get(f"{W}val", "") if name_el is not None else sid
        if sid:
            styles[sid] = sname.lower()
    return styles


def load_numbering_map(zf: zipfile.ZipFile) -> dict[str, bool]:
    """Map numId -> True if ordered list, False if bullet."""
    root = read_xml_from_zip(zf, "word/numbering.xml")
    ordered_by_num_id: dict[str, bool] = {}
    if root is None:
        return ordered_by_num_id

    abstract_ordered: dict[str, bool] = {}
    for ab in root.findall("w:abstractNum", NS):
        ab_id = ab.attrib.get(f"{W}abstractNumId", "")
        lvl0 = ab.find("w:lvl[@w:ilvl='0']", NS)
        if lvl0 is None:
            lvl0 = ab.find("w:lvl", NS)
        is_ordered = False
        if lvl0 is not None:
            fmt_el = lvl0.find("w:numFmt", NS)
            fmt = fmt_el.attrib.get(f"{W}val", "") if fmt_el is not None else ""
            is_ordered = fmt not in ("bullet", "none", "")
        if ab_id:
            abstract_ordered[ab_id] = is_ordered

    for num in root.findall("w:num", NS):
        num_id = num.attrib.get(f"{W}numId", "")
        ab_ref = num.find("w:abstractNumId", NS)
        ab_id = ab_ref.attrib.get(f"{W}val", "") if ab_ref is not None else ""
        if num_id:
            ordered_by_num_id[num_id] = abstract_ordered.get(ab_id, False)
    return ordered_by_num_id


class DocxConverter:
    def __init__(self, docx_path: Path, slug: str):
        self.docx_path = docx_path
        self.slug = slug
        self.media_out_dir = MEDIA_DIR / slug
        self.footnotes: list[tuple[str, str]] = []
        self.footnote_counter = 0
        self.extracted_images: dict[str, str] = {}

    def _extract_image(self, zf: zipfile.ZipFile, rels: dict[str, tuple[str, str]], rid: str) -> str | None:
        if rid not in rels:
            return None
        _, target = rels[rid]
        # Normalize target path inside zip
        zip_member = target.lstrip("/")
        if not zip_member.startswith("word/"):
            zip_member = f"word/{zip_member}"
        if zip_member not in zf.namelist():
            return None

        if rid in self.extracted_images:
            return self.extracted_images[rid]

        self.media_out_dir.mkdir(parents=True, exist_ok=True)
        orig_name = Path(zip_member).name
        if Path(orig_name).suffix.lower() not in WEB_IMAGE_EXTS:
            return None
        out_path = self.media_out_dir / orig_name
        try:
            with zf.open(zip_member) as src:
                data = src.read()
        except zipfile.BadZipFile as exc:
            print(f"  [CANH BAO] Anh loi CRC trong '{self.docx_path.name}' ({zip_member}): {exc}")
            return None
        with open(out_path, "wb") as dst:
            dst.write(data)

        rel_src = f"../assets/media/{self.slug}/{orig_name}"
        self.extracted_images[rid] = rel_src
        return rel_src

    def _render_run(
        self,
        run_el: ET.Element,
        zf: zipfile.ZipFile,
        rels: dict[str, tuple[str, str]],
        notes_map: dict[str, str],
    ) -> tuple[str, list[str]]:
        """Render a w:r element to (inline_html, list_of_image_srcs)."""
        rpr = run_el.find("w:rPr", NS)
        is_bold = False
        is_italic = False
        is_underline = False
        vert_align = ""
        if rpr is not None:
            b_el = rpr.find("w:b", NS)
            if b_el is not None and b_el.attrib.get(f"{W}val", "true") not in ("0", "false"):
                is_bold = True
            i_el = rpr.find("w:i", NS)
            if i_el is not None and i_el.attrib.get(f"{W}val", "true") not in ("0", "false"):
                is_italic = True
            u_el = rpr.find("w:u", NS)
            if u_el is not None and u_el.attrib.get(f"{W}val", "single") != "none":
                is_underline = True
            va_el = rpr.find("w:vertAlign", NS)
            if va_el is not None:
                vert_align = va_el.attrib.get(f"{W}val", "")

        parts: list[str] = []
        images: list[str] = []

        for child in run_el:
            tag = child.tag
            if tag == f"{W}t":
                if child.text:
                    parts.append(html.escape(child.text))
            elif tag == f"{W}tab":
                parts.append(" ")
            elif tag == f"{W}br":
                parts.append("<br />")
            elif tag in (f"{W}footnoteReference", f"{W}endnoteReference"):
                nid = child.attrib.get(f"{W}id", "")
                if nid in notes_map:
                    self.footnote_counter += 1
                    idx = str(self.footnote_counter)
                    self.footnotes.append((idx, notes_map[nid]))
                    parts.append(
                        f'<sup class="fn-ref"><a href="#fn-{idx}" id="fnref-{idx}">[{idx}]</a></sup>'
                    )
            elif tag in (f"{W}drawing", f"{W}pict") or tag.endswith("AlternateContent"):
                # Collect unique web-safe images while avoiding mc:Fallback duplicates
                seen_rids: set[str] = set()
                for elem in child.iter():
                    if elem.tag == MC_FALLBACK:
                        break
                    if elem.tag == f"{A}blip":
                        rid = elem.attrib.get(f"{R}embed", "")
                        if rid and rid not in seen_rids:
                            seen_rids.add(rid)
                            img_src = self._extract_image(zf, rels, rid)
                            if img_src:
                                images.append(img_src)
                    elif elem.tag == f"{V}imagedata":
                        rid = elem.attrib.get(f"{R}id", "")
                        if rid and rid not in seen_rids:
                            seen_rids.add(rid)
                            img_src = self._extract_image(zf, rels, rid)
                            if img_src:
                                images.append(img_src)

        text_html = "".join(parts)
        if text_html:
            if vert_align == "superscript":
                text_html = f"<sup>{text_html}</sup>"
            elif vert_align == "subscript":
                text_html = f"<sub>{text_html}</sub>"
            if is_underline:
                text_html = f"<u>{text_html}</u>"
            if is_italic:
                text_html = f"<em>{text_html}</em>"
            if is_bold:
                text_html = f"<strong>{text_html}</strong>"

        return text_html, images

    def _render_paragraph_content(
        self,
        p_el: ET.Element,
        zf: zipfile.ZipFile,
        rels: dict[str, tuple[str, str]],
        notes_map: dict[str, str],
    ) -> tuple[str, list[str]]:
        """Render inline content of a paragraph, returning (html, images)."""
        parts: list[str] = []
        images: list[str] = []

        for child in p_el:
            if child.tag == f"{W}r":
                rh, imgs = self._render_run(child, zf, rels, notes_map)
                parts.append(rh)
                images.extend(imgs)
            elif child.tag == f"{W}hyperlink":
                rid = child.attrib.get(f"{R}id", "")
                anchor = child.attrib.get(f"{W}anchor", "")
                href = ""
                if rid and rid in rels:
                    href = rels[rid][1]
                elif anchor:
                    href = f"#{anchor}"
                link_inner: list[str] = []
                for sub in child.findall("w:r", NS):
                    rh, imgs = self._render_run(sub, zf, rels, notes_map)
                    link_inner.append(rh)
                    images.extend(imgs)
                inner_html = "".join(link_inner)
                if href:
                    safe_href = html.escape(href, quote=True)
                    ext = ' target="_blank" rel="noopener noreferrer"' if href.startswith("http") else ""
                    parts.append(f'<a href="{safe_href}"{ext}>{inner_html}</a>')
                else:
                    parts.append(inner_html)

        return "".join(parts).strip(), images

    def _load_notes(
        self, zf: zipfile.ZipFile, member: str, rels_member: str
    ) -> dict[str, str]:
        """Parse footnotes.xml or endnotes.xml into {id: plain_or_inline_html}."""
        root = read_xml_from_zip(zf, member)
        notes: dict[str, str] = {}
        if root is None:
            return notes
        note_rels = load_relationships(zf, rels_member)
        for note in root:
            nid = note.attrib.get(f"{W}id", "")
            ntype = note.attrib.get(f"{W}type", "")
            if not nid or ntype in ("separator", "continuationSeparator"):
                continue
            paras: list[str] = []
            for p in note.findall("w:p", NS):
                txt, _ = self._render_paragraph_content(p, zf, note_rels, {})
                if txt:
                    paras.append(txt)
            if paras:
                notes[nid] = " ".join(paras)
        return notes

    def _render_table(
        self,
        tbl_el: ET.Element,
        zf: zipfile.ZipFile,
        rels: dict[str, tuple[str, str]],
        notes_map: dict[str, str],
        caption_html: str = "",
    ) -> str:
        rows = tbl_el.findall("w:tr", NS)
        if not rows:
            return ""

        # First pass: collect cells and handle vMerge rowspans
        grid: list[list[dict | None]] = []
        for r_idx, tr in enumerate(rows):
            tr_pr = tr.find("w:trPr", NS)
            is_header_row = r_idx == 0 or (
                tr_pr is not None and tr_pr.find("w:tblHeader", NS) is not None
            )
            row_cells: list[dict | None] = []
            col_idx = 0
            for tc in tr.findall("w:tc", NS):
                tc_pr = tc.find("w:tcPr", NS)
                colspan = 1
                vmerge = None
                if tc_pr is not None:
                    gs = tc_pr.find("w:gridSpan", NS)
                    if gs is not None:
                        colspan = int(gs.attrib.get(f"{W}val", "1"))
                    vm = tc_pr.find("w:vMerge", NS)
                    if vm is not None:
                        vmerge = vm.attrib.get(f"{W}val", "continue")

                cell_paras: list[str] = []
                for p in tc.findall("w:p", NS):
                    ph, p_imgs = self._render_paragraph_content(p, zf, rels, notes_map)
                    for img_src in p_imgs:
                        cell_paras.append(
                            f'<div class="figure-zoom-wrap" style="margin:0.35rem 0;">'
                            f'<img src="{img_src}" alt="Hình minh họa" loading="lazy" />'
                            f"</div>"
                        )
                    if ph:
                        cell_paras.append(ph)
                cell_html = "<br />".join(cell_paras) if cell_paras else "&nbsp;"

                if vmerge == "continue" and grid:
                    # Find parent cell above in same column
                    for prev_r in range(len(grid) - 1, -1, -1):
                        if col_idx < len(grid[prev_r]) and grid[prev_r][col_idx] is not None:
                            grid[prev_r][col_idx]["rowspan"] += 1
                            break
                    row_cells.append(None)
                else:
                    row_cells.append(
                        {
                            "html": cell_html,
                            "colspan": colspan,
                            "rowspan": 1,
                            "is_header": is_header_row,
                        }
                    )
                for _ in range(colspan - 1):
                    row_cells.append(None)
                col_idx += colspan
            grid.append(row_cells)

        thead_rows: list[str] = []
        tbody_rows: list[str] = []
        for r_idx, row_cells in enumerate(grid):
            tds: list[str] = []
            row_is_header = False
            for cell in row_cells:
                if cell is None:
                    continue
                tag = "th" if cell["is_header"] else "td"
                if cell["is_header"]:
                    row_is_header = True
                attrs = ""
                if cell["colspan"] > 1:
                    attrs += f' colspan="{cell["colspan"]}"'
                if cell["rowspan"] > 1:
                    attrs += f' rowspan="{cell["rowspan"]}"'
                tds.append(f"<{tag}{attrs}>{cell['html']}</{tag}>")
            tr_html = f"<tr>{''.join(tds)}</tr>"
            if row_is_header and r_idx == 0:
                thead_rows.append(tr_html)
            else:
                tbody_rows.append(tr_html)

        caption_block = (
            f'<div class="table-caption">{caption_html}</div>' if caption_html else ""
        )
        thead_html = f"<thead>{''.join(thead_rows)}</thead>" if thead_rows else ""
        tbody_html = f"<tbody>{''.join(tbody_rows)}</tbody>" if tbody_rows else ""
        return (
            f'<div class="table-wrap">{caption_block}'
            f'<div class="table-scroll"><table>{thead_html}{tbody_html}</table></div></div>'
        )

    def convert(self) -> dict:
        with zipfile.ZipFile(self.docx_path, "r") as zf:
            doc_root = read_xml_from_zip(zf, "word/document.xml")
            if doc_root is None:
                raise ValueError(f"Không tìm thấy word/document.xml trong {self.docx_path}")

            rels = load_relationships(zf, "word/_rels/document.xml.rels")
            style_map = load_style_map(zf)
            numbering_map = load_numbering_map(zf)

            notes_map: dict[str, str] = {}
            notes_map.update(self._load_notes(zf, "word/footnotes.xml", "word/_rels/footnotes.xml.rels"))
            notes_map.update(self._load_notes(zf, "word/endnotes.xml", "word/_rels/endnotes.xml.rels"))

            core_root = read_xml_from_zip(zf, "docProps/core.xml")
            core_title = ""
            core_date = ""
            if core_root is not None:
                t_el = core_root.find("dc:title", NS)
                if t_el is not None and t_el.text:
                    core_title = t_el.text.strip()
                d_el = core_root.find("dcterms:created", NS)
                if d_el is not None and d_el.text:
                    core_date = d_el.text.strip()[:10]

            body = doc_root.find("w:body", NS)
            if body is None:
                raise ValueError("Tài liệu Word không có thẻ w:body")

            children = list(body)
            blocks: list[dict] = []

            for child in children:
                if child.tag == f"{W}p":
                    ppr = child.find("w:pPr", NS)
                    style_id = ""
                    num_id = ""
                    if ppr is not None:
                        pst = ppr.find("w:pStyle", NS)
                        if pst is not None:
                            style_id = pst.attrib.get(f"{W}val", "")
                        num_pr = ppr.find("w:numPr", NS)
                        if num_pr is not None:
                            nid_el = num_pr.find("w:numId", NS)
                            if nid_el is not None:
                                num_id = nid_el.attrib.get(f"{W}val", "")

                    style_name = style_map.get(style_id, style_id.lower())
                    inner_html, imgs = self._render_paragraph_content(child, zf, rels, notes_map)
                    plain_text = re.sub(r"<[^>]+>", "", inner_html).strip()

                    if not inner_html and not imgs:
                        continue

                    blocks.append(
                        {
                            "kind": "p",
                            "style": style_name,
                            "num_id": num_id,
                            "html": inner_html,
                            "plain": plain_text,
                            "images": imgs,
                        }
                    )
                elif child.tag == f"{W}tbl":
                    blocks.append({"kind": "tbl", "el": child})

            # Detect title from first Title / Heading1 / short lead paragraph
            detected_title = ""
            start_idx = 0
            if blocks and blocks[0]["kind"] == "p" and not blocks[0]["images"]:
                first = blocks[0]
                first_txt = first["plain"]
                if (
                    "title" in first["style"]
                    or first["style"] in ("heading 1", "heading1")
                    or (len(first_txt) <= 200 and not first_txt.endswith("."))
                ):
                    if first_txt.upper() in ("BÀI LUẬN", "TIỂU LUẬN") and len(blocks) > 1 and blocks[1]["kind"] == "p":
                        detected_title = blocks[1]["plain"]
                        start_idx = 2
                    else:
                        detected_title = re.sub(r"^Bài viết:\s*", "", first_txt, flags=re.IGNORECASE).strip()
                        start_idx = 1

            if not detected_title:
                detected_title = core_title or self.docx_path.stem.replace("-", " ").replace("_", " ").strip()

            mtime_date = dt.date.fromtimestamp(self.docx_path.stat().st_mtime).isoformat()

            # Build HTML output with smart figure captions, table captions, and grouped lists
            html_parts: list[str] = []
            i = start_idx
            list_open: str | None = None

            def close_list():
                nonlocal list_open
                if list_open:
                    html_parts.append(f"</{list_open}>")
                    list_open = None

            while i < len(blocks):
                blk = blocks[i]

                if blk["kind"] == "tbl":
                    close_list()
                    html_parts.append(self._render_table(blk["el"], zf, rels, notes_map))
                    i += 1
                    continue

                # Check if paragraph is a table caption immediately preceding a table
                if (
                    i + 1 < len(blocks)
                    and blocks[i + 1]["kind"] == "tbl"
                    and re.match(r"^(Bảng|Table)\s+\d+", blk["plain"], re.IGNORECASE)
                ):
                    close_list()
                    html_parts.append(
                        self._render_table(
                            blocks[i + 1]["el"], zf, rels, notes_map, caption_html=blk["html"]
                        )
                    )
                    i += 2
                    continue

                # Handle embedded images
                if blk["images"]:
                    close_list()
                    caption_html = ""
                    # Check if text in same paragraph or next paragraph looks like a figure caption
                    if blk["plain"]:
                        caption_html = blk["html"]
                    elif i + 1 < len(blocks) and blocks[i + 1]["kind"] == "p":
                        nxt = blocks[i + 1]
                        if "caption" in nxt["style"] or re.match(
                            r"^(Hình|Sơ đồ|Ảnh|Biểu đồ|Figure|Fig\.)\s*\d*",
                            nxt["plain"],
                            re.IGNORECASE,
                        ):
                            caption_html = nxt["html"]
                            i += 1

                    for img_src in blk["images"]:
                        alt_text = html.escape(
                            re.sub(r"<[^>]+>", "", caption_html) or detected_title, quote=True
                        )
                        cap_tag = f"<figcaption>{caption_html}</figcaption>" if caption_html else ""
                        html_parts.append(
                            f'<figure><div class="figure-zoom-wrap">'
                            f'<img src="{img_src}" alt="{alt_text}" loading="lazy" />'
                            f'<span class="figure-zoom-hint">Bấm để phóng to</span>'
                            f"</div>{cap_tag}</figure>"
                        )
                    i += 1
                    continue

                # Handle lists
                if blk["num_id"]:
                    tag = "ol" if numbering_map.get(blk["num_id"], False) else "ul"
                    if list_open and list_open != tag:
                        close_list()
                    if not list_open:
                        html_parts.append(f"<{tag}>")
                        list_open = tag
                    html_parts.append(f"<li>{blk['html']}</li>")
                    i += 1
                    continue

                close_list()
                st = blk["style"]
                if st in ("heading 1", "heading1", "heading 2", "heading2"):
                    html_parts.append(f"<h2>{blk['html']}</h2>")
                elif st in ("heading 3", "heading3", "heading 4", "heading4"):
                    html_parts.append(f"<h3>{blk['html']}</h3>")
                elif "quote" in st:
                    html_parts.append(f"<blockquote><p>{blk['html']}</p></blockquote>")
                elif (
                    len(blk["plain"]) <= 120
                    and blk["html"].startswith("<strong>")
                    and blk["html"].endswith("</strong>")
                    and re.match(r"^(\d+\.|[IVX]+\.)\s+", blk["plain"])
                ):
                    html_parts.append(f"<h2>{blk['plain']}</h2>")
                else:
                    html_parts.append(f"<p>{blk['html']}</p>")

                i += 1

            close_list()

            if self.footnotes:
                fn_items = "".join(
                    f'<li id="fn-{idx}">{content} <a href="#fnref-{idx}" title="Quay lại">&uarr;</a></li>'
                    for idx, content in self.footnotes
                )
                html_parts.append(
                    f'<section class="footnotes-section"><h3>Chú thích</h3><ol>{fn_items}</ol></section>'
                )

            body_html = "\n\n".join(html_parts)
            plain_all = re.sub(r"<[^>]+>", " ", body_html)
            word_count = len(plain_all.split())

            # First non-heading paragraph as default abstract if none provided
            first_para = ""
            for blk in blocks[start_idx:]:
                if blk["kind"] == "p" and not blk["images"] and len(blk["plain"]) > 60:
                    first_para = blk["plain"][:320].rstrip()
                    if len(blk["plain"]) > 320:
                        first_para += "..."
                    break

            return {
                "title": detected_title,
                "date": core_date or mtime_date,
                "abstract": first_para,
                "wordCount": word_count,
                "bodyHtml": body_html,
            }


def import_one(
    docx_path: Path,
    date_override: str | None = None,
    source_override: str | None = None,
    doi_override: str | None = None,
    slug_override: str | None = None,
) -> Path:
    ARTICLES_DIR.mkdir(parents=True, exist_ok=True)
    slug = slug_override or slugify(docx_path.stem)
    converter = DocxConverter(docx_path, slug)
    result = converter.convert()

    meta_path = ARTICLES_DIR / f"{slug}.json"
    html_path = ARTICLES_DIR / f"{slug}.html"

    existing_meta: dict = {}
    if meta_path.exists():
        existing_meta = json.loads(meta_path.read_text(encoding="utf-8"))

    today = dt.date.today().isoformat()
    meta = {
        "slug": slug,
        "title": existing_meta.get("title") or result["title"],
        "date": date_override or existing_meta.get("date") or result["date"],
        "updatedAt": today,
        "sourceContext": source_override
        or existing_meta.get("sourceContext")
        or "Tiểu luận nghiên cứu",
        "doi": doi_override if doi_override is not None else existing_meta.get("doi", ""),
        "publishedUrl": existing_meta.get("publishedUrl", ""),
        "abstract": existing_meta.get("abstract") or result["abstract"],
        "wordCount": result["wordCount"],
        "sourceDocx": docx_path.name,
    }

    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    html_path.write_text(result["bodyHtml"], encoding="utf-8")
    print(f"[OK] Da nhap '{docx_path.name}' -> {slug} ({result['wordCount']} tu)")
    return meta_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Chuyen file Word (.docx) thanh bai viet web.")
    parser.add_argument("files", nargs="*", help="Duong dan file .docx (bo trong de quet thu muc docx_inbox/)")
    parser.add_argument("--date", help="Ngay cong bo (YYYY-MM-DD)")
    parser.add_argument("--source", help="Ngu canh/an pham (vd: Tap chi, Hoi thao, Bao chi, Tu luan)")
    parser.add_argument("--doi", help="Ma DOI (neu co)")
    parser.add_argument("--slug", help="Ten duong dan tuy chinh")
    args = parser.parse_args()

    targets: list[Path] = []
    if args.files:
        targets = [Path(p) for p in args.files]
    else:
        INBOX_DIR.mkdir(parents=True, exist_ok=True)
        targets = sorted(p for p in INBOX_DIR.glob("*.docx") if not p.name.startswith("~$"))

    if not targets:
        print(f"Khong tim thay file .docx nao trong {INBOX_DIR}")
        return

    for p in targets:
        if not p.exists():
            print(f"[BO QUA] Khong tim thay file: {p}")
            continue
        try:
            import_one(
                p,
                date_override=args.date,
                source_override=args.source,
                doi_override=args.doi,
                slug_override=args.slug,
            )
        except Exception as exc:
            print(f"[LOI] Khong nhap duoc '{p.name}': {exc}")


if __name__ == "__main__":
    main()
