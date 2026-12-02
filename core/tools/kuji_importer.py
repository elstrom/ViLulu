"""Import Ichiban Kuji prize lists into ViLulu catalog by name or kuji-collection.com URL."""

from __future__ import annotations

import asyncio
import re
from typing import Any

import httpx
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS

from core.scripts import config
from core.telemetry.logger import get_logger

_log = get_logger("tools.kuji_importer")
_IGNORED_HEADINGS = {"report an error", "leave a review", "navigation", "support us", "all prizes", "photo gallery", "join the adventure"}


def _slug_sku(name: str, idx: int) -> str:
    clean = re.sub(r"[^A-Za-z0-9]+", "", name.upper())[:10] or "ITEM"
    return f"KUJI-{clean}-{idx:02d}"


async def fetch_kuji_prizes(name_or_url: str) -> tuple[str, str, str, list[dict[str, str]]]:
    """Resolve kuji-collection.com URL from name (or direct URL) and extract cover + prizes."""
    query = name_or_url.strip()
    if not query:
        raise ValueError("Nama Kuji tidak boleh kosong")

    target_url = query
    if not query.lower().startswith("http"):
        def _search() -> str:
            with DDGS() as ddgs:
                hits = list(ddgs.text(f"site:kuji-collection.com/en/ichiban-kuji {query}", max_results=8))
            if not hits:
                raise ValueError(f"Kuji tidak ditemukan di kuji-collection.com untuk: {query}")

            # Series pages on kuji-collection.com follow:
            #   /en/ichiban-kuji/<franchise>/<series-slug>/<numeric_id>
            # Prize subpages follow:
            #   /en/ichiban-kuji/<franchise>/<series-slug>/<prize-rank>/<prize-slug>/<id>
            query_tokens = {t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 2}
            series_pattern = re.compile(r"/en/ichiban-kuji/[^/]+/[^/]+/\d+/?$")

            def _score_hit(hit: dict[str, Any]) -> tuple[int, str]:
                href = str(hit.get("href", "")).rstrip("/")
                parts = [p for p in href.split("/") if p]
                slug_text = parts[parts.index("ichiban-kuji") + 2] if "ichiban-kuji" in parts and len(parts) > parts.index("ichiban-kuji") + 2 else href
                slug_tokens = set(re.findall(r"[a-z0-9]+", slug_text.lower()))
                overlap = len(query_tokens & slug_tokens)
                is_series_page = 100 if series_pattern.search(href) else 0
                is_prize_subpage = 20 if ("ichiban-kuji" in parts and len(parts) >= parts.index("ichiban-kuji") + 5) else 0
                return (overlap * 10 + is_series_page + is_prize_subpage, overlap, href)

            scored = [_score_hit(hit) for hit in hits]
            scored.sort(key=lambda x: x[0], reverse=True)
            best_score, best_overlap, best_href = scored[0]
            if query_tokens and best_overlap == 0:
                raise ValueError(f"Kuji '{query}' tidak ditemukan di kuji-collection.com. Gunakan URL langsung atau Tambah Manual.")
            return best_href

        target_url = await asyncio.to_thread(_search)

    async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
        resp = await client.get(target_url, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        # If ddgs only returned a prize subpage, follow its breadcrumb/parent link to the series page
        if not re.search(r"/en/ichiban-kuji/[^/]+/[^/]+/\d+/?$", target_url.rstrip("/")):
            sub_soup = BeautifulSoup(resp.text, "html.parser")
            for a_tag in sub_soup.select("a[href]"):
                href = str(a_tag.get("href", "")).strip()
                if re.search(r"/en/ichiban-kuji/[^/]+/[^/]+/\d+/?$", href.rstrip("/")):
                    parent_url = href if href.startswith("http") else f"https://www.kuji-collection.com{href}"
                    target_url = parent_url
                    resp = await client.get(target_url, headers={"User-Agent": "Mozilla/5.0"})
                    resp.raise_for_status()
                    break

    soup = BeautifulSoup(resp.text, "html.parser")
    page_title = soup.title.string.strip() if soup.title and soup.title.string else query
    og_img = soup.find("meta", property="og:image")
    cover_image_url = str(og_img.get("content", "")).strip() if og_img else ""
    if not cover_image_url:
        first_img = soup.select_one("main img, img")
        if first_img:
            src = first_img.get("src") or first_img.get("data-src") or ""
            if src:
                cover_image_url = src if str(src).startswith("http") else f"https://www.kuji-collection.com{src}"
    if not cover_image_url:
        cover_image_url = ""

    prizes: list[dict[str, str]] = []
    seen: set[str] = set()
    for el in soup.select("h3"):
        txt = el.get_text(" ", strip=True)
        if not txt or txt.lower() in _IGNORED_HEADINGS or txt in seen:
            continue
        seen.add(txt)
        img_url = ""
        parent = el.parent
        for _ in range(3):
            if parent is None:
                break
            img = parent.find("img")
            if img is not None:
                src = img.get("src") or img.get("data-src") or ""
                if src:
                    img_url = src if str(src).startswith("http") else f"https://www.kuji-collection.com{src}"
                    break
            parent = parent.parent
        prizes.append({"name": txt, "image_url": img_url})

    if not prizes:
        raise ValueError(f"Tidak ada daftar hadiah yang ditemukan pada {target_url}")

    _log.info("Fetched %d prizes from %s", len(prizes), target_url)
    return target_url, page_title, cover_image_url, prizes


def build_kuji_catalog_entries(
    existing_products: list[dict[str, Any]],
    series_title: str,
    prizes: list[dict[str, str]],
    default_price: int,
    default_stock: int,
) -> list[dict[str, Any]]:
    """Convert extracted prize items into ProductSchema-compatible catalog entries."""
    next_num = len(existing_products) + 1
    existing_names = {str(p.get("name", "")).lower() for p in existing_products}
    added: list[dict[str, Any]] = []

    for idx, prize in enumerate(prizes, start=1):
        prize_name = prize["name"]
        full_name = f"{prize_name} ({series_title.split('|')[0].strip()})"
        if full_name.lower() in existing_names:
            continue
        pid = f"PRD-{next_num:03d}"
        entry = {
            "id": pid,
            "sku": _slug_sku(prize_name, idx),
            "etalase_no": next_num,
            "name": full_name,
            "brand": "Ichiban Kuji",
            "category": "Ichiban Kuji",
            "variants": ["Original"],
            "normal_price": int(default_price),
            "promo_price": int(default_price),
            "discount_percent": 0,
            "stock": int(default_stock),
            "promo_tag": "ICHIBAN KUJI",
            "pitch_highlight": f"Hadiah resmi {prize_name} dari seri {series_title.split('|')[0].strip()}",
            "specs": {"seri": series_title.split("|")[0].strip(), "hadiah": prize_name},
            "image_url": prize["image_url"],
        }
        added.append(entry)
        existing_names.add(full_name.lower())
        next_num += 1
    return added
