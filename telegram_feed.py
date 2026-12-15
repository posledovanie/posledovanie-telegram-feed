import json
import requests
from bs4 import BeautifulSoup

url = "https://t.me/s/posledovanie"

html = requests.get(url).text

soup = BeautifulSoup(html, "lxml")

posts = []

for post in soup.select(".tgme_widget_message")[:10]:

    text_block = post.select_one(".tgme_widget_message_text")
    link_block = post.select_one(".tgme_widget_message_date")

    text = text_block.get_text("\n", strip=True) if text_block else ""

    post_url = ""
    if link_block:
        post_url = link_block.get("href", "")

    posts.append({
        "text": text,
        "url": post_url
    })

with open("telegram.json", "w", encoding="utf-8") as f:
    json.dump(posts, f, ensure_ascii=False, indent=2)

print("Готово:", len(posts), "постов")
