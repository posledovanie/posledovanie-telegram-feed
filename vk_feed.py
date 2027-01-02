
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright


WIDGET_URL = (
    "https://vk.ru/widget_community.php"
    "?app=0&width=1060px&gid=29982701&mode=2"
    "&color1=fbf8ee&color2=ba8b25&color3=ba8b25&height=1500"
)

OUTPUT_FILE = Path("vk.json")
HTML_DEBUG_FILE = Path("vk-browser-page.html")
SCREENSHOT_FILE = Path("vk-browser-screenshot.png")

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


def parse_date(value):
    """Преобразует дату VK в ISO-формат."""
    if not value:
        return None

    value = " ".join(value.replace("\xa0", " ").split())

    match = re.search(
        r"(\d{1,2})\s+([а-яё]+)\s+(\d{4})\s+в\s+(\d{1,2}):(\d{1,2})",
        value,
        re.IGNORECASE,
    )

    if not match:
        return None

    day, month_name, year, hour, minute = match.groups()
    month = MONTHS.get(month_name.lower())

    if not month:
        return None

    try:
        result = datetime(
            int(year),
            month,
            int(day),
            int(hour),
            int(minute),
        )
        return result.isoformat()
    except ValueError:
        return None


def extract_photos(post):
    """Собирает изображения из публикации."""
    photos = []

    def add_photo(url):
        if not url:
            return

        url = url.strip().strip("\"'")
        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("/"):
            url = urljoin("https://vk.ru", url)

        if url.startswith("http") and url not in photos:
            photos.append(url)

    for element in post.select("[style]"):
        style = element.get("style", "")
        for match in re.findall(
            r"background-image\s*:\s*url\((.*?)\)",
            style,
            re.IGNORECASE,
        ):
            add_photo(match)

    for image in post.select("img"):
        add_photo(image.get("src"))
        add_photo(image.get("data-src"))

    return photos


def parse_posts(html):
    soup = BeautifulSoup(html, "lxml")
    elements = soup.select(".wcommunity_post")
    posts = []

    for element in elements:
        date_element = element.select_one("a.wcommunity_post_date")

        if not date_element:
            continue

        date_text = date_element.get_text(" ", strip=True)
        post_url = urljoin(
            "https://vk.ru",
            date_element.get("href", ""),
        )

        id_match = re.search(r"/wall(-?\d+_\d+)", post_url)

        if not id_match:
            continue

        post_id = id_match.group(1)
        owner_id = post_id.split("_", 1)[0]

        text_element = (
            element.select_one(".wall_post_text")
            or element.select_one("[data-testid='wall_post_text']")
        )

        text = (
            text_element.get_text("\n", strip=True)
            if text_element
            else ""
        )

        photos = extract_photos(element)

        attachment_types = []
        if photos:
            attachment_types.append("photo")
        if text:
            attachment_types.append("text")

        posts.append({
            "id": post_id,
            "owner_id": owner_id,
            "date": date_text,
            "date_iso": parse_date(date_text),
            "url": post_url,
            "text": text,
            "has_text": bool(text),
            "photos": photos,
            "photos_count": len(photos),
            "attachment_types": attachment_types,
        })

    return posts


def main():
    print("Получаю публикации VK через графический браузер...")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=False,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
        )

        page = browser.new_page(
            viewport={"width": 1400, "height": 1100},
            locale="ru-RU",
        )

        try:
            print("Открываю VK Community Widget...")
            page.goto(
                WIDGET_URL,
                wait_until="domcontentloaded",
                timeout=90000,
            )

            print("Ожидаю загрузки публикаций...")
            time.sleep(25)

            page.screenshot(
                path=str(SCREENSHOT_FILE),
                full_page=True,
            )

            html = page.content()
            HTML_DEBUG_FILE.write_text(html, encoding="utf-8")

            body_text = page.locator("body").inner_text()

            if (
                "Проверяем, что вы не робот" in body_text
                or "captcha" in body_text.lower()
                or "challenge.html" in html.lower()
            ):
                raise RuntimeError(
                    "VK показал страницу проверки вместо виджета."
                )

            posts = parse_posts(html)

            print(f"Найдено публикаций: {len(posts)}")

            if not posts:
                print("Текст страницы:")
                print(body_text[:2500])
                raise RuntimeError(
                    "Публикации не найдены. Старый vk.json сохранён."
                )

            data = {
                "source": "VK Community Widget",
                "source_url": WIDGET_URL,
                "updated": datetime.now().astimezone().isoformat(),
                "posts_count": len(posts),
                "posts": posts,
            }

            temporary_file = OUTPUT_FILE.with_suffix(".json.tmp")
            temporary_file.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporary_file.replace(OUTPUT_FILE)

            print(f"Успешно сохранено публикаций: {len(posts)}")
            print(f"Файл {OUTPUT_FILE} обновлён.")

        finally:
            browser.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ОШИБКА: {error}")
        print("Существующий vk.json не изменён.")
        sys.exit(1)
