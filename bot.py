import argparse
import html
import os
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable

import requests

VN_TZ = timezone(timedelta(hours=7))
REQUEST_TIMEOUT = 15
TELEGRAM_MAX_LEN = 4000
SUMMARY_MAX_LEN = 140
ITEMS_PER_SECTION = 5

DOMESTIC_FEEDS = [
    ("VnExpress", "https://vnexpress.net/rss/thoi-su.rss"),
    ("Tuổi Trẻ", "https://tuoitre.vn/rss/thoi-su.rss"),
]

WORLD_FEEDS = [
    ("VnExpress", "https://vnexpress.net/rss/the-gioi.rss"),
    ("Tuổi Trẻ", "https://tuoitre.vn/rss/the-gioi.rss"),
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
]


GEMINI_MODELS = ["gemini-3.5-flash-lite", "gemini-4-hydrogen"]


@dataclass
class NewsItem:
    source: str
    title: str
    link: str
    summary: str


def clean_text(raw: str) -> str:
    """Strip HTML tags, unescape entities, and normalize whitespace."""
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def truncate_text(text: str, max_len: int = SUMMARY_MAX_LEN) -> str:
    """Truncate text cleanly at word boundary."""
    if len(text) <= max_len:
        return text
    cut = text[:max_len].rsplit(" ", 1)[0].rstrip(".,;:")
    return f"{cut}..."


def fetch_rss_items(source: str, url: str, limit: int = 5) -> list[NewsItem]:
    """Fetch and parse items from an RSS feed URL."""
    headers = {"User-Agent": "Mozilla/5.0 (compatible; DailyNewsBot/1.0)"}
    resp = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()

    root = ET.fromstring(resp.content)
    items: list[NewsItem] = []

    for entry in root.findall(".//item"):
        title = clean_text(entry.findtext("title") or "")
        link = (entry.findtext("link") or "").strip()
        summary = truncate_text(clean_text(entry.findtext("description") or ""))
        if not title or not link:
            continue
        items.append(NewsItem(source=source, title=title, link=link, summary=summary))
        if len(items) >= limit:
            break

    return items


def collect_section_news(
    feeds: Iterable[tuple[str, str]], total_limit: int = ITEMS_PER_SECTION
) -> list[NewsItem]:
    """Collect balanced, deduplicated news items across multiple feeds."""
    per_feed: list[list[NewsItem]] = []
    for source, url in feeds:
        try:
            per_feed.append(fetch_rss_items(source, url, limit=total_limit))
        except Exception as exc:
            print(f"[WARN] Không lấy được RSS từ {source} ({url}): {exc}", file=sys.stderr)

    collected: list[NewsItem] = []
    seen_titles: set[str] = set()
    idx = 0

    # Round-robin across feeds so multiple sources are represented
    while len(collected) < total_limit:
        added_in_round = False
        for feed_items in per_feed:
            if idx < len(feed_items):
                item = feed_items[idx]
                key = item.title.lower()
                if key not in seen_titles:
                    seen_titles.add(key)
                    collected.append(item)
                    added_in_round = True
                    if len(collected) >= total_limit:
                        break
        if not added_in_round:
            break
        idx += 1

    return collected


def format_section(header: str, items: list[NewsItem]) -> str:
    """Format a news section in Telegram HTML."""
    lines = [f"<b>{html.escape(header)}</b>"]
    if not items:
        lines.append("<i>Không tải được tin cho mục này hôm nay.</i>")
        return "\n".join(lines)

    for i, item in enumerate(items, start=1):
        safe_title = html.escape(item.title)
        safe_link = html.escape(item.link, quote=True)
        safe_source = html.escape(item.source)
        entry = f'{i}. <a href="{safe_link}">{safe_title}</a> <i>[{safe_source}]</i>'
        if item.summary:
            entry += f"\n    {html.escape(item.summary)}"
        lines.append(entry)

    return "\n".join(lines)


def _format_items_for_prompt(items: list[NewsItem]) -> str:
    """Serialize news items into plain text for Gemini summarization."""
    lines: list[str] = []
    for i, item in enumerate(items, start=1):
        lines.append(
            f"{i}. [{item.source}] {item.title}\n"
            f"   Mô tả: {item.summary}\n"
            f"   Link: {item.link}"
        )
    return "\n".join(lines)


def summarize_with_gemini(
    domestic: list[NewsItem], world: list[NewsItem], date_str: str, api_key: str
) -> str | None:
    """Use Gemini API to summarize domestic and world news in Telegram HTML."""
    try:
        from google import genai
    except ImportError:
        print("[WARN] Chưa cài google-genai, dùng bản tin RSS thường.", file=sys.stderr)
        return None

    prompt = f"""Bạn là biên tập viên bản tin sáng. Hãy tổng hợp và tóm tắt ngắn gọn, dễ đọc bằng tiếng Việt các tin tức ngày {date_str} dưới đây để gửi qua Telegram.

Yêu cầu định dạng BẮT BUỘC:
- Chỉ dùng các thẻ HTML được Telegram hỗ trợ: <b>, <i>, <a href="URL">...</a>. KHÔNG dùng Markdown (**, ##) và KHÔNG dùng thẻ <p>, <br>, <ul>, <li>.
- Mở đầu bằng: 📰 <b>BẢN TIN SÁNG {date_str}</b>
- Chia làm 2 mục:
  <b>🇻🇳 TIN TRONG NƯỚC</b>
  <b>🌍 TIN THẾ GIỚI</b>
- Với mỗi tin: tóm tắt súc tích trong 1–2 câu rõ ý chính (nếu tin tiếng Anh thì dịch sang tiếng Việt tự nhiên), gắn link gốc dạng <a href="URL">Đọc thêm</a> ở cuối mỗi mục.
- Tổng độ dài toàn bộ bản tin dưới 3200 ký tự.

Dữ liệu TIN TRONG NƯỚC:
{_format_items_for_prompt(domestic)}

Dữ liệu TIN THẾ GIỚI:
{_format_items_for_prompt(world)}
"""
    client = genai.Client(api_key=api_key)
    for model_name in GEMINI_MODELS:
        try:
            interaction = client.interactions.create(
                model=model_name,
                input=prompt,
                store=False,
            )
            text = (interaction.output_text or "").strip()
            if text:
                return text
        except Exception as exc:
            print(f"[WARN] Model {model_name} gặp lỗi ({exc}).", file=sys.stderr)

    print("[WARN] Chuyển về bản tin RSS thường.", file=sys.stderr)
    return None


def build_daily_digest(use_ai: bool = True) -> str:
    """Build the complete daily news message."""
    now_vn = datetime.now(VN_TZ)
    date_str = now_vn.strftime("%d/%m/%Y")

    domestic = collect_section_news(DOMESTIC_FEEDS, ITEMS_PER_SECTION)
    world = collect_section_news(WORLD_FEEDS, ITEMS_PER_SECTION)

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if use_ai and gemini_key:
        ai_digest = summarize_with_gemini(domestic, world, date_str, gemini_key)
        if ai_digest:
            return ai_digest

    parts = [
        f"📰 <b>BẢN TIN SÁNG {date_str}</b>",
        "",
        format_section("🇻🇳 TIN TRONG NƯỚC", domestic),
        "",
        format_section("🌍 TIN THẾ GIỚI", world),
    ]
    return "\n".join(parts)


def split_message(text: str, max_len: int = TELEGRAM_MAX_LEN) -> list[str]:
    """Split a long message on line boundaries to fit Telegram's limit."""
    if len(text) <= max_len:
        return [text]

    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for line in text.splitlines():
        line_len = len(line) + 1
        if current and current_len + line_len > max_len:
            chunks.append("\n".join(current))
            current = [line]
            current_len = line_len
        else:
            current.append(line)
            current_len += line_len

    if current:
        chunks.append("\n".join(current))
    return chunks


def send_telegram_message(token: str, chat_id: str, text: str) -> None:
    """Send one or more HTML messages via Telegram Bot API."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for chunk in split_message(text):
        payload = {
            "chat_id": chat_id,
            "text": chunk,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        resp = requests.post(url, json=payload, timeout=REQUEST_TIMEOUT)
        if resp.status_code == 400:
            # Fallback to plain text if AI-generated HTML has an invalid tag
            payload.pop("parse_mode", None)
            resp = requests.post(url, json=payload, timeout=REQUEST_TIMEOUT)
        if not resp.ok:
            raise RuntimeError(f"Telegram API error {resp.status_code}: {resp.text}")


def load_local_env(env_path: str = ".env") -> None:
    """Load KEY=VALUE pairs from a local .env file if present."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), env_path)
    if not os.path.isfile(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and value:
                os.environ.setdefault(key, value)


def main() -> int:
    load_local_env()
    parser = argparse.ArgumentParser(description="Gửi bản tin hàng ngày qua Telegram.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="In bản tin ra màn hình thay vì gửi lên Telegram.",
    )
    args = parser.parse_args()

    message = build_daily_digest()

    if args.dry_run:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(message)
        return 0

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print(
            "Thiếu biến môi trường TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID.",
            file=sys.stderr,
        )
        return 1

    send_telegram_message(token, chat_id, message)
    print("Đã gửi bản tin thành công lên Telegram.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
