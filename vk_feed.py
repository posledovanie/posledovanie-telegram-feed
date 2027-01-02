
import json
import re
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import requests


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
    value = re.sub(r"\s+", " ", value or "")
    return value.strip()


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
    month_name = match.group(2)
    year = int(match.group(3))
    hour = int(match.group(4) or 0)
    minute = int(match.group(5) or 0)

    month = MONTHS.get(month_name)

    if not month:
        return ""

    try:
        return datetime(
            year, month, day, hour, minute
        ).isoformat(timespec="seconds")
    except ValueError:
        return ""


def extract_photo_urls(style):
    if not style:
        return []

    urls = re.findall(
        r"background-image\s*:\s*url\(['\"]?(.*?)['\"]?\)",
        style,
        flags=re.IGNORECASE,
    )

    return [url.strip() for url in urls if url.strip()]


# ============================================================
# HTML-ПАРСЕР VK
# ============================================================

class VKWidgetParser(HTMLParser):

    def __init__(self):
        super().__init__(convert_charrefs=True)

        self.posts = []
        self.current = None

        self.post_depth = 0
        self.text_depth = 0
        self.date_depth = 0

        self.date_buffer = []
        self.text_buffer = []

    def handle_starttag(self, tag, attrs):

        attrs = dict(attrs)
        classes = attrs.get("class", "").split()

        # Начало публикации
        if self.current is None and "wcommunity_post" in classes:
            self.current = {
                "id": "",
                "owner_id": GROUP_ID,
                "date": "",
                "date_iso": "",
                "url": "",
                "text": "",
                "has_text": False,
                "photos": [],
                "photos_count": 0,
                "attachment_types": [],
            }

            self.post_depth = 1
            self.text_depth = 0
            self.date_depth = 0
            self.date_buffer = []
            self.text_buffer = []
            return

        if self.current is None:
            return

        if self.post_depth:
            self.post_depth += 1

        # Дата и ссылка публикации
        if tag == "a" and "wcommunity_post_date" in classes:

            href = attrs.get("href", "")

            self.current["url"] = urljoin(
                "https://vk.ru/",
                href.lstrip("/")
            )

            match = re.search(
                r"/wall(-?\d+_\d+)",
                href
            )

            if match:
                self.current["id"] = match.group(1)

            self.date_depth = 1
            self.date_buffer = []

        elif self.date_depth:
            self.date_depth += 1

        # Текст публикации
        if tag == "div" and (
            "wall_post_text" in classes
            or attrs.get("data-testid") == "wall_post_text"
        ):
            self.text_depth = 1
            self.text_buffer = []

        elif self.text_depth:
            self.text_depth += 1

        # Фотографии из CSS background-image
        style = attrs.get("style", "")

        for url in extract_photo_urls(style):
            full_url = urljoin("https://vk.ru/", url)

            if full_url not in self.current["photos"]:
                self.current["photos"].append(full_url)

        # Фотографии через img
        if tag == "img":
            src = attrs.get("src", "")

            if src:
                full_url = urljoin("https://vk.ru/", src)

                if full_url not in self.current["photos"]:
                    self.current["photos"].append(full_url)

    def handle_data(self, data):

        if self.current is None:
            return

        if self.date_depth:
            self.date_buffer.append(data)

        if self.text_depth:
            self.text_buffer.append(data)

    def handle_endtag(self, tag):

        if self.current is None:
            return

        # Завершение даты
        if self.date_depth:
            self.date_depth -= 1

            if self.date_depth == 0:
                date_text = clean_text(
                    "".join(self.date_buffer)
                )

                self.current["date"] = date_text
                self.current["date_iso"] = parse_date(
                    date_text
                )

        # Завершение текста
        if self.text_depth:
            self.text_depth -= 1

            if self.text_depth == 0:
                self.current["text"] = clean_text(
                    "".join(self.text_buffer)
                )

        # Завершение публикации
        if self.post_depth:
            self.post_depth -= 1

            if self.post_depth == 0:
                self.finish_post()

    def finish_post(self):

        post = self.current

        if not post:
            return

        post["has_text"] = bool(post["text"])
        post["photos_count"] = len(post["photos"])

        attachment_types = []

        if post["photos"]:
            attachment_types.append("photo")

        post["attachment_types"] = attachment_types

        if post["id"] and post["url"]:
            self.posts.append(post)

        self.current = None
        self.post_depth = 0
        self.text_depth = 0
        self.date_depth = 0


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

    response = requests.get(
        WIDGET_URL,
        headers=headers,
        timeout=TIMEOUT,
    )

    response.raise_for_status()
    response.encoding = response.apparent_encoding or "utf-8"

    html = response.text

    if not html.strip():
        raise RuntimeError("VK вернул пустую страницу.")

    if (
        "challenge.html" in response.url
        or "Проверяем, что вы не робот" in html
    ):
        raise RuntimeError(
            "VK показал проверку на робота. "
            "vk.json не будет изменён."
        )

    parser = VKWidgetParser()
    parser.feed(html)
    parser.close()

    # Сохраняем ВСЕ публикации первой порции.
    posts = parser.posts

    if not posts:
        raise RuntimeError(
            "В первой порции не обнаружены публикации. "
            "Возможно, VK изменил разметку виджета. "
            "Существующий vk.json сохранён."
        )

    return posts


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
            f"Готово: сохранено публикаций — {len(posts)}"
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
