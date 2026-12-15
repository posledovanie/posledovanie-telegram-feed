
import json
import re
import html
import requests

from bs4 import BeautifulSoup
from urllib.parse import urlparse

CHANNEL = "posledovanie"

url = f"https://t.me/s/{CHANNEL}"

headers = {
    "User-Agent": "Mozilla/5.0"
}

response = requests.get(
    url,
    headers=headers,
    timeout=30
)

response.raise_for_status()

soup = BeautifulSoup(response.text, "lxml")

all_posts = soup.select(".tgme_widget_message")

print("Всего найдено сообщений:", len(all_posts))

posts = []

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


for post in all_posts:

    text = ""
    formatted_html = ""

    text_block = post.select_one(
        ".tgme_widget_message_text"
    )

    if text_block:

        # Обычный текст для резервного использования
        text = text_block.get_text(
            "\n",
            strip=True
        )

        # HTML с сохранением форматирования и ссылок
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
        continue

    posts.append(
        {
            "text": text,
            "html": formatted_html,
            "url": post_url,
            "images": images
        }
    )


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
    f"Сохранено постов: {len(posts)}"
)
