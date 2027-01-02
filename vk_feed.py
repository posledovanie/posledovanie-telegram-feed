
import json
import re
import sys
import html
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup


# ============================================================
# НАСТРОЙКИ
# ============================================================

WIDGET_URL = (
    "https://vk.ru/widget_community.php"
    "?app=0"
    "&width=1060px"
    "&gid=29982701"
    "&mode=2"
    "&color1=fbf8ee"
    "&color2=ba8b25"
    "&color3=ba8b25"
    "&height=1500"
)

GROUP_ID = -29982701
GROUP_URL = "https://vk.ru/posledovanie"

OUTPUT_FILE = Path("vk.json")
TIMEOUT = 40

MONTHS = {
    "января": 1,
    "февраля": 2,
    "марта": 3,
    "апреля": 4,
    "мая": 5,
    "июня": 6,
    "июля": 7,
    "августа": 8,
    "сентября": 9,
    "октября": 10,
    "ноября": 11,
    "декабря": 12,
}


# ============================================================
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ============================================================

def clean_text(value):
    return re.sub(r"\s+", " ", value or "").strip()


def parse_date(value):
    value = clean_text(value).lower()

    match = re.search(
        r"(\d{1,2})\s+([а-яё]+)\s+(\d{4})"
        r"(?:\s+в\s+(\d{1,2}):(\d{2}))?",
        value,
    )

    if not match:
        return ""

    day = int(match.group(1))
    month = MONTHS.get(match.group(2))
    year = int(match.group(3))
    hour = int(match.group(4) or 0)
    minute = int(match.group(5) or 0)

    if not month:
        return ""

    try:
        return datetime(
            year, month, day, hour, minute
        ).isoformat(timespec="seconds")
    except ValueError:
        return ""


def extract_photo_urls(post, page_url):
    photos = []

    # Фотографии, заданные через CSS background-image
    for element in post.select("[style]"):
        style = element.get("style", "")

        matches = re.findall(
            r"url\(\s*(['\"]?)(.*?)\1\s*\)",
            style,
            flags=re.IGNORECASE,
        )

        for _, raw_url in matches:
            add_photo(photos, raw_url, page_url)

    # Фотографии через img
    for element in post.select("img"):
        for attribute in ("src", "data-src"):
            raw_url = element.get(attribute)

            if raw_url:
                add_photo(photos, raw_url, page_url)

    return photos


def add_photo(photos, raw_url, page_url):
    raw_url = html.unescape(raw_url or "").strip().strip("'\"")

    if not raw_url or raw_url.startswith("data:"):
        return

    full_url = urljoin(page_url, raw_url)
    parsed = urlparse(full_url)

    if parsed.scheme not in ("http", "https"):
        return

    if full_url not in photos:
        photos.append(full_url)


# ============================================================
# ИЗВЛЕЧЕНИЕ ОДНОЙ ПУБЛИКАЦИИ
# ============================================================

def extract_post(post, page_url):

    date_link = post.select_one("a.wcommunity_post_date")

    if not date_link:
        return None

    href = date_link.get("href", "").strip()

    if not href:
        return None

    match = re.search(
        r"/wall(-?\d+_\d+)",
        href,
    )

    if not match:
        return None

    post_id = match.group(1)

    post_url = urljoin(page_url, href)

    date_text = clean_text(
        date_link.get_text(" ", strip=True)
    )

    text_block = post.select_one(
        "div.wall_post_text, [data-testid='wall_post_text']"
    )

    text = ""

    if text_block:
        text = clean_text(
            text_block.get_text(" ", strip=True)
        )

    photos = extract_photo_urls(post, page_url)

    attachment_types = []

    if photos:
        attachment_types.append("photo")

    return {
        "id": post_id,
        "owner_id": GROUP_ID,
        "date": date_text,
        "date_iso": parse_date(date_text),
        "url": post_url,
        "text": text,
        "has_text": bool(text),
        "photos": photos,
        "photos_count": len(photos),
        "attachment_types": attachment_types,
    }


# ============================================================
# ЗАГРУЗКА ПЕРВОЙ ПОРЦИИ VK
# ============================================================

def download_posts():

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": (
            "text/html,application/xhtml+xml,"
            "application/xml;q=0.9,*/*;q=0.8"
        ),
        "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
        "Referer": GROUP_URL,
    }

    session = requests.Session()
    session.headers.update(headers)

    print("Запрашиваю VK Community Widget...")

    response = session.get(
        WIDGET_URL,
        timeout=TIMEOUT,
    )

    response.raise_for_status()

    html_content = response.text

    if not html_content.strip():
        raise RuntimeError("VK вернул пустую страницу.")

    if (
        "challenge.html" in response.url
        or "Проверяем, что вы не робот" in html_content
        or "captcha" in html_content.lower()
    ):
        raise RuntimeError(
            "VK вернул страницу проверки. "
            "Существующий vk.json сохранён."
        )

    print("HTTP:", response.status_code)
    print("Размер ответа:", len(html_content), "символов")

    soup = BeautifulSoup(
        html_content,
        "lxml",
    )

    # Ищем все публикации в первоначальной выдаче.
    all_posts = soup.select(".wcommunity_post")

    print("Найдено блоков публикаций:", len(all_posts))

    if not all_posts:
        if "wcommunity_post" not in html_content:
            raise RuntimeError(
                "В ответе VK отсутствует разметка wcommunity_post. "
                "Возможно, VK вернул другую страницу или изменил виджет. "
                "Существующий vk.json сохранён."
            )

        raise RuntimeError(
            "Разметка публикаций обнаружена, "
            "но блоки публикаций не удалось разобрать. "
            "Существующий vk.json сохранён."
        )

    collected_posts = []
    seen_ids = set()

    for block in all_posts:

        post = extract_post(
            block,
            response.url,
        )

        if not post:
            continue

        if post["id"] in seen_ids:
            continue

        seen_ids.add(post["id"])
        collected_posts.append(post)

    if not collected_posts:
        raise RuntimeError(
            "Блоки публикаций найдены, "
            "но не удалось извлечь ни одной записи. "
            "Существующий vk.json сохранён."
        )

    print(
        "Успешно извлечено публикаций:",
        len(collected_posts),
    )

    return collected_posts


# ============================================================
# СОХРАНЕНИЕ VK.JSON
# ============================================================

def save_json(posts):

    result = {
        "source": "VK",
        "source_url": GROUP_URL,
        "updated": datetime.now().astimezone().isoformat(
            timespec="seconds"
        ),
        "posts_count": len(posts),
        "posts": posts,
    }

    temporary_file = OUTPUT_FILE.with_suffix(".json.tmp")

    try:
        with temporary_file.open(
            "w",
            encoding="utf-8",
        ) as file:
            json.dump(
                result,
                file,
                ensure_ascii=False,
                indent=2,
            )

        temporary_file.replace(OUTPUT_FILE)

    finally:
        if temporary_file.exists():
            temporary_file.unlink()


# ============================================================
# ЗАПУСК
# ============================================================

def main():

    try:
        print("Получаю первую порцию публикаций VK...")

        posts = download_posts()

        save_json(posts)

        print(
            f"Готово! Сохранено публикаций: {len(posts)}"
        )

        for post in posts:
            print(
                f"- {post['id']}: "
                f"{post['date']} "
                f"(фото: {post['photos_count']})"
            )

    except Exception as error:

        print(
            f"Ошибка: {error}",
            file=sys.stderr,
        )

        sys.exit(1)


if __name__ == "__main__":
    main()
