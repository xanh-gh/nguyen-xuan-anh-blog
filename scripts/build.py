#!/usr/bin/env python3
"""
Static Site Generator for Nguyễn Xuân Anh's Urban Design & Planning Archive.
Uses Python 3 standard library only (zero external dependencies).
Outputs a complete static website into dist/ ready for GitHub Pages / Cloudflare Pages.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import re
import shutil
from collections import defaultdict
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SITE_CONFIG_PATH = ROOT_DIR / "site.json"
ARTICLES_DIR = ROOT_DIR / "content" / "articles"
MEDIA_DIR = ROOT_DIR / "content" / "media"
ASSETS_DIR = ROOT_DIR / "assets"
DIST_DIR = ROOT_DIR / "dist"


def format_date_vi(iso_date: str) -> str:
    try:
        d = dt.date.fromisoformat(iso_date[:10])
        return d.strftime("%d/%m/%Y")
    except ValueError:
        return iso_date


def format_month_vi(iso_date: str) -> str:
    try:
        d = dt.date.fromisoformat(iso_date[:10])
        return f"Tháng {d.month:02d}/{d.year}"
    except ValueError:
        return iso_date


def estimate_reading_minutes(word_count: int) -> int:
    return max(1, round(word_count / 230))


def count_words(html_text: str) -> int:
    plain = re.sub(r"<[^>]+>", " ", html_text)
    return len(plain.split())


def inject_heading_ids_and_toc(body_html: str) -> tuple[str, list[dict]]:
    """Add id attributes to h2/h3 headings and return (updated_html, toc_items)."""
    toc: list[dict] = []
    counter = 0

    def repl(match: re.Match) -> str:
        nonlocal counter
        tag = match.group(1).lower()
        attrs = match.group(2) or ""
        inner = match.group(3)
        plain = re.sub(r"<[^>]+>", "", inner).strip()

        id_match = re.search(r'\bid=["\']([^"\']+)["\']', attrs)
        if id_match:
            sec_id = id_match.group(1)
        else:
            counter += 1
            sec_id = f"sec-{counter}"
            attrs = f'{attrs} id="{sec_id}"'

        toc.append({"level": int(tag[1]), "id": sec_id, "title": plain})
        return f"<{tag}{attrs}>{inner}</{tag}>"

    updated = re.sub(
        r"<(h[23])([^>]*)>(.*?)</\1>",
        repl,
        body_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return updated, toc


def build_citation_strings(author_name: str, article: dict) -> tuple[str, str]:
    year = article["date"][:4]
    title = article["title"]
    doi = article.get("doi", "").strip()
    doi_part = f" DOI: {doi}" if doi else ""
    apa = f"{author_name} ({year}). {title}. Lưu trữ nghiên cứu cá nhân.{doi_part}"

    slug_key = re.sub(r"[^a-zA-Z0-9]", "", article["slug"])[:16] or "essay"
    doi_line = f",\n  doi = {{{doi}}}" if doi else ""
    bibtex = (
        f"@misc{{nguyen{year}{slug_key},\n"
        f"  author = {{{author_name}}},\n"
        f"  title = {{{title}}},\n"
        f"  year = {{{year}}}{doi_line}\n"
        f"}}"
    )
    return apa, bibtex


def render_shell(
    *,
    page_title: str,
    meta_description: str,
    config: dict,
    body_html: str,
    root_prefix: str,
    active_nav: str,
    include_article_js: bool = False,
    show_progress_bar: bool = False,
) -> str:
    author = config["author"]
    site = config["site"]
    lic = config["license"]
    year_now = dt.date.today().year

    progress_html = (
        '<div class="reading-progress" aria-hidden="true">'
        '<div id="reading-progress-fill" class="reading-progress__fill"></div>'
        "</div>"
        if show_progress_bar
        else ""
    )
    js_tag = (
        f'<script src="{root_prefix}assets/js/article.js" defer></script>'
        if include_article_js
        else ""
    )

    home_cls = ' class="is-active"' if active_nav == "home" else ""
    about_cls = ' class="is-active"' if active_nav == "about" else ""

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(page_title)}</title>
  <meta name="description" content="{html.escape(meta_description)}" />
  <meta name="author" content="{html.escape(author['name'])}" />
  <link rel="stylesheet" href="{root_prefix}assets/css/style.css" />
  <link rel="alternate" type="application/rss+xml" title="{html.escape(site['shortTitle'])}" href="{root_prefix}feed.xml" />
</head>
<body>
  {progress_html}
  <div class="container">
    <header class="site-header">
      <div class="site-header__inner">
        <div>
          <a href="{root_prefix}index.html" class="site-brand__name">{html.escape(author['displayName'])}</a>
          <p class="site-brand__sub">{html.escape(author['affiliation'])}</p>
        </div>
        <nav class="site-nav" aria-label="Điều hướng chính">
          <a href="{root_prefix}index.html"{home_cls}>Bài viết</a>
          <a href="{root_prefix}about.html"{about_cls}>Giới thiệu &amp; Bản quyền</a>
        </nav>
      </div>
    </header>

    {body_html}

    <footer class="site-footer">
      <div>
        &copy; {year_now} {html.escape(author['name'])} &middot; Phát hành theo giấy phép
        <a href="{html.escape(lic['url'])}" target="_blank" rel="license noopener noreferrer">{html.escape(lic['code'])}</a>.
      </div>
      <div>
        Lưu trữ nghiên cứu phi thương mại &middot; Không dùng cookie theo dõi &middot;
        <a href="mailto:{html.escape(author['email'])}">{html.escape(author['email'])}</a>
      </div>
    </footer>
  </div>
  {js_tag}
</body>
</html>
"""


def render_home_page(config: dict, articles: list[dict]) -> str:
    author = config["author"]
    site = config["site"]

    by_year: dict[str, list[dict]] = defaultdict(list)
    for art in articles:
        year = art["date"][:4] if len(art["date"]) >= 4 else "Khác"
        by_year[year].append(art)

    years_sorted = sorted(by_year.keys(), reverse=True)
    total_articles = len(articles)
    latest_date = format_date_vi(articles[0]["date"]) if articles else "—"

    year_blocks: list[str] = []
    for yr in years_sorted:
        items_html: list[str] = []
        for art in by_year[yr]:
            wc = art["wordCount"]
            mins = estimate_reading_minutes(wc)
            src_ctx = html.escape(art.get("sourceContext", "") or "Tiểu luận nghiên cứu")
            doi_badge = (
                f'<span>&middot;</span><span>DOI: {html.escape(art["doi"])}</span>'
                if art.get("doi")
                else ""
            )
            abstract_html = (
                f'<p class="article-item__abstract">{html.escape(art["abstract"])}</p>'
                if art.get("abstract")
                else ""
            )
            wc_str = f"{wc:,}".replace(",", ".")
            items_html.append(
                f"""<li class="article-item">
                  <div class="article-item__date">{html.escape(format_month_vi(art['date']))}</div>
                  <div>
                    <h3 class="article-item__title">
                      <a href="articles/{html.escape(art['slug'])}.html">{html.escape(art['title'])}</a>
                    </h3>
                    {abstract_html}
                    <div class="article-item__meta">
                      <span>~{wc_str} từ ({mins} phút đọc)</span>
                      <span>&middot;</span>
                      <span>{src_ctx}</span>
                      {doi_badge}
                    </div>
                  </div>
                </li>"""
            )

        year_blocks.append(
            f"""<section class="year-group" aria-labelledby="year-{html.escape(yr)}">
              <div class="year-group__header">
                <h2 id="year-{html.escape(yr)}" class="year-group__title">{html.escape(yr)}</h2>
                <span class="year-group__count">{len(by_year[yr])} bài viết</span>
              </div>
              <ul class="article-list">
                {''.join(items_html)}
              </ul>
            </section>"""
        )

    orcid_html = (
        f'<span>ORCID: <a href="{html.escape(author["orcid"])}" target="_blank" rel="noopener noreferrer">{html.escape(author["orcid"])}</a></span>'
        if author.get("orcid")
        else ""
    )

    body_html = f"""<main>
      <section class="intro-card" aria-label="Giới thiệu tác giả">
        <div class="intro-card__body">
          <p class="intro-card__bio">{html.escape(author['bioVi'])}</p>
          <div class="intro-card__meta">
            <span>Email: <a href="mailto:{html.escape(author['email'])}">{html.escape(author['email'])}</a></span>
            {orcid_html}
            <span>Giấy phép: {html.escape(config['license']['code'])}</span>
          </div>
        </div>
        <div class="intro-card__stats">
          <strong>{total_articles} bài viết đã lưu</strong>
          <div>Sắp xếp theo thời gian</div>
          <div>Cập nhật: {html.escape(latest_date)}</div>
        </div>
      </section>

      {''.join(year_blocks) if year_blocks else '<p>Chưa có bài viết nào được xuất bản.</p>'}
    </main>"""

    return render_shell(
        page_title=site["title"],
        meta_description=site["description"],
        config=config,
        body_html=body_html,
        root_prefix="",
        active_nav="home",
    )


def render_article_page(config: dict, article: dict) -> str:
    author = config["author"]
    lic = config["license"]
    wc = article["wordCount"]
    mins = estimate_reading_minutes(wc)

    processed_html, toc_items = inject_heading_ids_and_toc(article["bodyHtml"])
    toc_list_html = "".join(
        f'<li class="toc-level-{item["level"]}"><a href="#{html.escape(item["id"])}">{html.escape(item["title"])}</a></li>'
        for item in toc_items
    )
    toc_block = (
        f"""<aside class="toc-sidebar" aria-label="Mục lục bài viết">
          <h2 class="toc-sidebar__title">Mục lục</h2>
          <ul class="toc-list">
            {toc_list_html}
          </ul>
          <div class="toc-sidebar__cite-link">
            <a href="#citation-box">Trích dẫn &amp; Bản quyền &rarr;</a>
          </div>
        </aside>"""
        if toc_items
        else f"""<aside class="toc-sidebar" aria-label="Thông tin bài viết">
          <h2 class="toc-sidebar__title">Thông tin</h2>
          <p style="margin:0;color:var(--ink-muted);">Thời lượng đọc ước tính: {mins} phút.</p>
          <div class="toc-sidebar__cite-link">
            <a href="#citation-box">Trích dẫn &amp; Bản quyền &rarr;</a>
          </div>
        </aside>"""
    )

    abstract_block = (
        f"""<div class="abstract-box">
          <div class="abstract-box__label">Tóm tắt</div>
          <p>{html.escape(article['abstract'])}</p>
        </div>"""
        if article.get("abstract")
        else ""
    )

    doi_badge = (
        f'<span class="badge">DOI: {html.escape(article["doi"])}</span>'
        if article.get("doi")
        else ""
    )
    pub_url_badge = (
        f'<a class="badge" href="{html.escape(article["publishedUrl"])}" target="_blank" rel="noopener noreferrer">Liên kết ấn phẩm gốc &nearr;</a>'
        if article.get("publishedUrl")
        else ""
    )
    updated_str = (
        f"<span>&middot;</span><span>Cập nhật: {html.escape(format_date_vi(article['updatedAt']))}</span>"
        if article.get("updatedAt") and article["updatedAt"] != article["date"]
        else ""
    )

    apa_cite, bibtex_cite = build_citation_strings(author["name"], article)

    wc_str = f"{wc:,}".replace(",", ".")

    body_html = f"""
    <a href="../index.html" class="back-link">&larr; Quay lại danh sách bài viết</a>

    <article>
      <header class="article-header">
        <div class="article-header__dates">
          <span>Công bố: <strong>{html.escape(format_date_vi(article['date']))}</strong></span>
          {updated_str}
          <span>&middot;</span>
          <span>~{wc_str} từ ({mins} phút đọc)</span>
        </div>
        <h1 class="article-header__title">{html.escape(article['title'])}</h1>
        <div class="article-header__badges">
          <span class="badge badge--author">{html.escape(author['displayName'])}</span>
          <span class="badge">{html.escape(article.get('sourceContext') or 'Tiểu luận nghiên cứu')}</span>
          {doi_badge}
          {pub_url_badge}
        </div>
      </header>

      <div class="article-grid">
        {toc_block}

        <main class="article-prose">
          {abstract_block}

          {processed_html}

          <section id="citation-box" class="citation-box"
            data-apa="{html.escape(apa_cite, quote=True)}"
            data-bibtex="{html.escape(bibtex_cite, quote=True)}">
            <div class="citation-box__head">
              <h2 class="citation-box__title">Bản quyền &amp; Cách trích dẫn bài viết này</h2>
              <a href="{html.escape(lic['url'])}" target="_blank" rel="license noopener noreferrer" class="license-pill">
                {html.escape(lic['code'])}
              </a>
            </div>
            <div class="citation-box__code">{html.escape(apa_cite)}</div>
            <div class="citation-box__actions">
              <button type="button" class="btn btn--primary" data-copy-format="apa">Sao chép trích dẫn (APA)</button>
              <button type="button" class="btn btn--secondary" data-copy-format="bibtex">Sao chép BibTeX</button>
              <span id="copy-feedback" class="copy-feedback" hidden></span>
            </div>
            <p class="citation-box__legal">
              &copy; {html.escape(article['date'][:4])} {html.escape(author['name'])}. {html.escape(lic['summaryVi'])}
            </p>
          </section>
        </main>
      </div>
    </article>

    <div id="lightbox" class="lightbox" role="dialog" aria-modal="true" aria-hidden="true">
      <div class="lightbox__dialog">
        <div class="lightbox__bar">
          <strong>Xem chi tiết hình ảnh / bản đồ</strong>
          <div style="display:flex;gap:0.5rem;">
            <button type="button" id="lightbox-zoom-out" class="btn btn--secondary" title="Thu nhỏ">-</button>
            <button type="button" id="lightbox-zoom-in" class="btn btn--secondary" title="Phóng to">+</button>
            <button type="button" id="lightbox-close" class="btn btn--secondary">Đóng (ESC)</button>
          </div>
        </div>
        <div id="lightbox-content" class="lightbox__content"></div>
        <div id="lightbox-caption" class="lightbox__caption"></div>
      </div>
    </div>
    """

    return render_shell(
        page_title=f"{article['title']} — {author['name']}",
        meta_description=article.get("abstract") or article["title"],
        config=config,
        body_html=body_html,
        root_prefix="../",
        active_nav="home",
        include_article_js=True,
        show_progress_bar=True,
    )


def render_about_page(config: dict) -> str:
    author = config["author"]
    lic = config["license"]

    body_html = f"""<main class="about-prose">
      <h1>Giới thiệu &amp; Tuyên bố Bản quyền</h1>

      <section class="about-card">
        <h2>Tác giả</h2>
        <p><strong>{html.escape(author['displayName'])}</strong></p>
        <p>{html.escape(author['affiliation'])}</p>
        <p>{html.escape(author['bioVi'])}</p>
        <p style="color:var(--ink-muted);font-style:italic;">{html.escape(author['bioEn'])}</p>
        <p style="margin-bottom:0;">
          <strong>Liên hệ học thuật:</strong>
          <a href="mailto:{html.escape(author['email'])}">{html.escape(author['email'])}</a>
        </p>
      </section>

      <section class="about-card">
        <h2>Quy chế công bố, Sở hữu trí tuệ &amp; Tuân thủ pháp lý</h2>
        <p>
          <strong>1. Mục đích phi thương mại:</strong> Trang web này là không gian lưu trữ và công bố cá nhân các bài tiểu luận, bài báo khoa học, tham luận hội thảo và bản thảo nghiên cứu về kiến trúc, thiết kế đô thị và quy hoạch đô thị – vùng. Trang không đăng quảng cáo, không kinh doanh và không thu thập dữ liệu người đọc.
        </p>
        <p>
          <strong>2. Quyền tác giả ({html.escape(lic['code'])}):</strong> {html.escape(lic['summaryVi'])}
        </p>
        <p>
          <strong>3. Nguyên tắc tự lưu trữ ấn phẩm:</strong> Đối với các bài viết đã đăng trên báo chí, kỷ yếu hội thảo hoặc tạp chí khoa học, tác giả chỉ lưu trữ bản thảo phù hợp với quy định bản quyền của đơn vị xuất bản và luôn ghi rõ nguồn gốc công bố.
        </p>
        <p style="margin-bottom:0;">
          <strong>4. Tính chất chỉ đọc (Read-only):</strong> Trang không mở chức năng bình luận công khai, diễn đàn hay tổng hợp tin tức từ bên thứ ba. Mọi trao đổi chuyên môn xin gửi trực tiếp qua email tác giả.
        </p>
      </section>
    </main>"""

    return render_shell(
        page_title=f"Giới thiệu & Bản quyền — {author['name']}",
        meta_description=author["bioVi"],
        config=config,
        body_html=body_html,
        root_prefix="",
        active_nav="about",
    )


def render_rss_feed(config: dict, articles: list[dict]) -> str:
    site = config["site"]
    base_url = site.get("baseUrl", "").rstrip("/")
    items: list[str] = []
    for art in articles[:20]:
        link = f"{base_url}/articles/{art['slug']}.html" if base_url else f"articles/{art['slug']}.html"
        items.append(
            f"""  <item>
    <title>{html.escape(art['title'])}</title>
    <link>{html.escape(link)}</link>
    <pubDate>{html.escape(art['date'])}</pubDate>
    <description>{html.escape(art.get('abstract', ''))}</description>
  </item>"""
        )

    return f"""<?xml version="1.0" encoding="UTF-8" ?>
<rss version="2.0">
<channel>
  <title>{html.escape(site['title'])}</title>
  <link>{html.escape(base_url or '.')}</link>
  <description>{html.escape(site['description'])}</description>
{''.join(items)}
</channel>
</rss>
"""


def load_articles() -> list[dict]:
    articles: list[dict] = []
    if not ARTICLES_DIR.exists():
        return articles

    for meta_path in ARTICLES_DIR.glob("*.json"):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("draft", False):
            continue
        slug = meta.get("slug") or meta_path.stem
        html_path = ARTICLES_DIR / f"{slug}.html"
        if not html_path.exists():
            continue
        body_html = html_path.read_text(encoding="utf-8")
        wc = meta.get("wordCount") or count_words(body_html)
        articles.append(
            {
                **meta,
                "slug": slug,
                "wordCount": wc,
                "bodyHtml": body_html,
            }
        )

    articles.sort(key=lambda a: (a.get("date", ""), a["slug"]), reverse=True)
    return articles


def build() -> None:
    config = json.loads(SITE_CONFIG_PATH.read_text(encoding="utf-8"))
    articles = load_articles()

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    (DIST_DIR / "articles").mkdir(parents=True, exist_ok=True)
    (DIST_DIR / "assets").mkdir(parents=True, exist_ok=True)

    # Copy static assets
    if ASSETS_DIR.exists():
        for sub in ("css", "js"):
            src_sub = ASSETS_DIR / sub
            if src_sub.exists():
                shutil.copytree(src_sub, DIST_DIR / "assets" / sub, dirs_exist_ok=True)

    if MEDIA_DIR.exists():
        shutil.copytree(MEDIA_DIR, DIST_DIR / "assets" / "media", dirs_exist_ok=True)

    # Write HTML pages
    (DIST_DIR / "index.html").write_text(
        render_home_page(config, articles), encoding="utf-8"
    )
    (DIST_DIR / "about.html").write_text(
        render_about_page(config), encoding="utf-8"
    )
    for art in articles:
        (DIST_DIR / "articles" / f"{art['slug']}.html").write_text(
            render_article_page(config, art), encoding="utf-8"
        )

    # Write RSS feed
    (DIST_DIR / "feed.xml").write_text(
        render_rss_feed(config, articles), encoding="utf-8"
    )

    print(f"[BUILD OK] Da tao {len(articles)} bai viet trong thu muc: {DIST_DIR}")


if __name__ == "__main__":
    build()
