
import json
import re
import html
import requests

from bs4 import BeautifulSoup
from urllib.parse import urlparse

CHANNEL = "posledovanie"
BASE_URL = f"https://t.me/s/{CHANNEL}"

TARGET_POSTS = 10
MAX_PAGES = 10

headers = {
    "User-Agent": "Mozilla/5.0"
}

# Разрешённые HTML-теги форматирования
ALLOWED_TAGS = {
    "b", "strong",
    "i", "em",
    "u", "s", "del",
    "code", "pre",
    "br", "a"
}


def clean_html(element):

    result = BeautifulSoup(
        str(element),
        "html.parser"
    )

    for node in result.find_all(
        ["script", "style", "iframe", "object"]
    ):
        node.decompose()

    for tag in result.find_all(True):

        if tag.name not in ALLOWED_TAGS:
            tag.unwrap()
            continue

        if tag.name == "a":

            href = tag.get("href", "")
            parsed = urlparse(href)

            if parsed.scheme not in ("http", "https"):
                tag.unwrap()
                continue

            tag.attrs = {
                "href": href
            }

        else:
            tag.attrs = {}

    return result.decode_contents()


def get_post_id(post):

    # Сначала пробуем получить ID из data-post
    data_post = post.get("data-post", "")

    match = re.search(
        r"/(\d+)$",
        data_post
    )

    if match:
        return int(match.group(1))

    # Если его нет — пробуем получить ID из ссылки на дату
    date_link = post.select_one(
        ".tgme_widget_message_date"
    )

    if date_link:

        href = date_link.get("href", "")

        match = re.search(
            r"/(\d+)(?:\?.*)?$",
            href
        )

        if match:
            return int(match.group(1))

    return None


def extract_post(post):

    text = ""
    formatted_html = ""

    text_block = post.select_one(
        ".tgme_widget_message_text"
    )

    if text_block:

        text = text_block.get_text(
            "\n",
            strip=True
        )

        formatted_html = clean_html(text_block)

    post_url = ""

    date_link = post.select_one(
        ".tgme_widget_message_date"
    )

    if date_link:

        href = date_link.get("href")

        if href:
            post_url = href

    images = []

    photo_blocks = post.select(
        ".tgme_widget_message_photo_wrap"
    )

    print(
        "Пост:",
        post_url,
        "Фотографий найдено:",
        len(photo_blocks)
    )

    for image_block in photo_blocks:

        style = image_block.get(
            "style",
            ""
        )

        match = re.search(
            r"url\((.*?)\)",
            style
        )

        if not match:
            continue

        image_url = match.group(1).strip()
        image_url = image_url.strip("'\"")
        image_url = html.unescape(image_url)

        parsed = urlparse(image_url)

        if (
            parsed.scheme in ("http", "https")
            and image_url not in images
        ):
            images.append(image_url)

    if not post_url:
        return None

    return {
        "text": text,
        "html": formatted_html,
        "url": post_url,
        "images": images
    }


# Загружаем сообщения с постраничной подгрузкой

session = requests.Session()
session.headers.update(headers)

collected_posts = {}

before_id = None

for page_number in range(1, MAX_PAGES + 1):

    params = {}

    if before_id is not None:
        params["before"] = before_id

    print(f"\nЗагружаем страницу {page_number}...")

    response = session.get(
        BASE_URL,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "lxml"
    )

    all_posts = soup.select(
        ".tgme_widget_message"
    )

    print(
        "Сообщений на странице:",
        len(all_posts)
    )

    if not all_posts:
        print("Сообщений больше нет.")
        break

    page_ids = []

    for post in all_posts:

        post_id = get_post_id(post)

        if post_id is None:
            continue

        page_ids.append(post_id)

        if post_id in collected_posts:
            continue

        post_data = extract_post(post)

        if post_data:
            collected_posts[post_id] = post_data

    print(
        "Всего уникальных сообщений:",
        len(collected_posts)
    )

    if len(collected_posts) >= TARGET_POSTS:
        break

    if not page_ids:
        print("Не удалось определить ID сообщений.")
        break

    # Запрашиваем сообщения старше самого старого на странице
    next_before_id = min(page_ids)

    if next_before_id == before_id:
        print("Дальнейшая подгрузка остановлена.")
        break

    before_id = next_before_id


# Сортируем от новых к старым и оставляем 10 последних

sorted_posts = sorted(
    collected_posts.items(),
    key=lambda item: item[0],
    reverse=True
)

posts = [
    post_data
    for post_id, post_data in sorted_posts[:TARGET_POSTS]
]


# Сохраняем JSON

with open(
    "telegram.json",
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        posts,
        f,
        ensure_ascii=False,
        indent=2
    )


print(
    f"\nСохранено постов: {len(posts)}"
)
