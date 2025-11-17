import requests
import os

def download_explanatory_note(file_id: str, file_name: str):
    """
    Завантажує файл пояснювальної записки з сайту ВРУ, імітуючи запит браузера.
    Повертає вміст файлу у вигляді байтів.
    """
    # URL проміжної сторінки, звідки ми нібито робимо запит.
    # Це потрібно, щоб отримати правильні сесійні cookie.
    intermediate_page_url = f"https://itd.rada.gov.ua/billinfo/Bills/pubFile/{file_id}"

    # URL самого API для завантаження
    download_api_url = "https://itd.rada.gov.ua/billinfo/api/file/download/"

    # Створюємо сесію, яка буде автоматично керувати cookies
    session = requests.Session()

    # Заголовки, які ми копіюємо з аналізу в браузері
    headers = {
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36',
        'Accept': '*/*',
        'x-file-id': file_id, # Найважливіший заголовок!
        'Referer': intermediate_page_url # Вказуємо, звідки ми "прийшли"
    }

    try:
        # 1. Заходимо на проміжну сторінку, щоб сесія отримала cookie.
        print(f"Крок 1: Отримання сесійних cookie зі сторінки {intermediate_page_url}")
        session.get(intermediate_page_url, headers={'User-Agent': headers['User-Agent']})
        print(">>> Cookies успішно отримано.")

        # 2. Робимо запит до API з повним набором заголовків.
        print(f"Крок 2: Запит на завантаження файлу з ID {file_id}...")
        response = session.get(download_api_url, headers=headers)

        response.raise_for_status() # Перевіряємо на помилки (404, 503 і т.д.)

        print(f">>> Успіх! Отримано файл розміром {len(response.content) / 1024:.2f} KB.")
        
        return response.content

    except requests.exceptions.RequestException as e:
        print(f"!!! Помилка під час виконання запиту: {e}")
        return None

# --- Точка входу в скрипт ---
if __name__ == "__main__":
    print("--- Починаємо тестове завантаження ---")
    
    # ID та назва файлу для законопроєкту №2065 (Пояснювальна записка)
    TARGET_FILE_ID = '18568'
    TARGET_FILE_NAME = 'Пояснювальна_записка_2065.docx'

    # Завантажуємо вміст файлу
    file_bytes = download_explanatory_note(TARGET_FILE_ID, TARGET_FILE_NAME)

    # Якщо вміст отримано, зберігаємо його у файл
    if file_bytes:
        # Створюємо папку 'downloads', якщо її немає
        if not os.path.exists('downloads'):
            os.makedirs('downloads')
        
        file_path = os.path.join('downloads', TARGET_FILE_NAME)
        
        with open(file_path, 'wb') as f:
            f.write(file_bytes)
        
        print(f">>> Файл успішно збережено за шляхом: {file_path}")
    else:
        print("!!! Не вдалося завантажити файл.")
        
    print("--- Тестове завантаження завершено ---")
