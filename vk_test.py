
import re
import requests
from bs4 import BeautifulSoup

URL = "https://vk.ru/posledovanie"

headers = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ru-RU,ru;q=0.9",
}

print("Проверяем публичную страницу ВК...")

try:
    response = requests.get(
        URL,
        headers=headers,
        timeout=30
    )

    print("HTTP:", response.status_code)
    print("Адрес:", response.url)
    print("Размер страницы:", len(response.text))

    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    print("\nЗАГОЛОВОК:")
    print(soup.title.get_text(strip=True) if soup.title else "Не найден")

    print("\nВОЗМОЖНЫЕ ПУБЛИКАЦИИ:")

    posts = soup.select(
        ".wall_post, .wall_post_text, .post_content"
    )

    print("Найдено элементов:", len(posts))

    for post in posts[:5]:
        text = post.get_text(" ", strip=True)
        if text:
            print("-", text[:300])

    print("\nССЫЛКИ НА ЗАПИСИ:")

    links = re.findall(
        r"wall-?\d+_\d+",
        response.text
    )

    links = list(dict.fromkeys(links))

    print("Найдено ссылок:", len(links))

    for link in links[:10]:
        print("-", link)

    print("\nПРОВЕРКА ЗАВЕРШЕНА")

except Exception as error:
    print("ОШИБКА:", repr(error))
