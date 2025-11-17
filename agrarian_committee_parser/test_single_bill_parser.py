import requests
from bs4 import BeautifulSoup
import os
import io
import docx
import openai
from datetime import datetime
from pprint import pprint

# --- КОНФІГУРАЦІЯ ---
TEST_BILL_URL = 'https://itd.rada.gov.ua/billinfo/Bills/Card/2440'
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36'
}
# Ваш API ключ
OPENAI_API_KEY = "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"
openai.api_key = OPENAI_API_KEY

# --- БЛОК ЗАВАНТАЖЕННЯ ТА ОБРОБКИ ФАЙЛІВ ---
def download_note_file(file_id: str):
    intermediate_page_url = f"https://itd.rada.gov.ua/billinfo/Bills/pubFile/{file_id}"
    download_api_url = "https://itd.rada.gov.ua/billinfo/api/file/download/"
    session = requests.Session()
    headers = HEADERS.copy()
    headers.update({'x-file-id': file_id, 'Referer': intermediate_page_url})
    try:
        session.get(intermediate_page_url, headers={'User-Agent': HEADERS['User-Agent']})
        response = session.get(download_api_url, headers=headers)
        response.raise_for_status()
        return response.content
    except requests.exceptions.RequestException as e:
        print(f"    [!] Помилка завантаження файлу ID {file_id}: {e}")
        return None

def extract_text_from_docx(file_bytes):
    try:
        document = docx.Document(io.BytesIO(file_bytes))
        return '\n'.join([para.text for para in document.paragraphs if para.text.strip()])
    except Exception as e:
        print(f"    [!] Не вдалося прочитати .docx файл: {e}")
        return None

# --- БЛОК АНАЛІЗУ ТЕКСТУ З РЕАЛЬНИМ GPT ---
def get_summary_from_gpt(text: str):
    if not text or len(text) < 150:
        return "Текст пояснювальної записки занадто короткий або відсутній для аналізу."
    
    print("    [i] Відправка тексту в OpenAI для реального аналізу...")
    
    # НОВИЙ, ПРОФЕСІЙНИЙ ПРОМПТ
    system_prompt = (
        "Ти — професійний юридичний та економічний аналітик, що спеціалізується на українському законодавстві. "
        "Твоє завдання — створити стисле, об'єктивне та професійне саммарі пояснювальної записки до законопроєкту обсягом 5-8 речень. "
        "Саммарі повинно чітко розкривати наступні аспекти, базуючись **виключно** на наданому тексті, без вигадок та домислів:\n"
        "1. **Суть і мета:** На вирішення якої проблеми спрямований законопроєкт?\n"
        "2. **Ключові зміни:** Що конкретно пропонується змінити, запровадити або скасувати?\n"
        "3. **Обґрунтування:** Які причини та аргументи наводить ініціатор для необхідності цих змін?\n"
        "4. **Очікувані результати:** Який позитивний ефект (соціальний, економічний, правовий) очікується від прийняття акту?"
    )

    try:
        # Використовуємо нову версію API
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model="gpt-4-turbo", # Використовуємо потужну модель для якісного аналізу
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text}
            ]
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"    [!!!] Помилка при зверненні до OpenAI API: {e}")
        return f"Помилка аналізу: {e}"

# --- БЛОКИ ПАРСИНГУ СТОРІНОК ---
def parse_deputy_page(deputy_url: str):
    try:
        response = requests.get(deputy_url, headers=HEADERS)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'lxml')
        
        faction_span = soup.find('span', string=lambda t: 'ФРАКЦІЯ:' in t if t else False)
        faction = faction_span.text.replace('ФРАКЦІЯ:', '').strip() if faction_span else 'Не вказано'
        
        committees_p = soup.select_one('div.des_inform p')
        committees = committees_p.text.strip() if committees_p else 'Не вказано'

        return {"faction": faction, "committees": committees}
    except Exception as e:
        print(f"    [!] Помилка парсингу сторінки депутата {deputy_url}: {e}")
        return {"faction": "Помилка", "committees": "Помилка"}

def main():
    print(f"--- Починаємо аналіз законопроєкту: {TEST_BILL_URL} ---")
    
    final_data = {}

    response = requests.get(TEST_BILL_URL, headers=HEADERS)
    if response.status_code != 200:
        print(f"[!!!] Не вдалося завантажити картку законопроєкту. Статус: {response.status_code}")
        return

    soup = BeautifulSoup(response.text, 'lxml')
    
    final_data['title'] = soup.find('h2', class_='h2 text').text.strip()
    
    number_date_div = soup.find('div', string=lambda t: 'Номер, дата реєстрації:' in t if t else False)
    number_date_text = number_date_div.find_next_sibling('div').text.strip()
    parts = number_date_text.split('від')
    final_data['number'] = f"№{parts[0].strip()}"
    final_data['registration_date'] = parts[1].strip()

    initiators_div = soup.find('div', string=lambda t: "Ініціатор(и) законопроекту:" in t if t else False)
    initiators_links = initiators_div.find_next_sibling('div').find_all('a')
    initiators_list = [i.text.strip().replace('(IX скликання)', '').replace(',', '').strip() for i in initiators_links]
    
    final_data['initiator'] = f"{initiators_list[0]} та ін." if len(initiators_list) > 1 else initiators_list[0]
        
    main_committee_div = soup.find('div', string=lambda t: "Головний комітет:" in t if t else False)
    committee_full_text = main_committee_div.find_next_sibling('div').text.strip()
    # ВИПРАВЛЕНО: більш надійно відрізаємо ПІБ
    committee_keyword = "Комітет"
    committee_start_index = committee_full_text.find(committee_keyword)
    final_data['main_committee'] = committee_full_text[committee_start_index:].strip() if committee_start_index != -1 else committee_full_text

    if initiators_links:
        # ВИПРАВЛЕНО: використовуємо абсолютне посилання напряму
        first_initiator_url = initiators_links[0]['href']
        print(f"\n> Парсимо сторінку першого ініціатора: {first_initiator_url}")
        deputy_info = parse_deputy_page(first_initiator_url)
        final_data['initiator_faction'] = deputy_info['faction']
        
        final_data['is_initiator_in_main_committee'] = final_data['main_committee'] in deputy_info['committees']
    
    note_link = soup.find('a', class_='downloadFile', string=lambda text: 'Пояснювальна записка' in text if text else False)
    if note_link:
        file_id = note_link.get('data-id')
        print(f"\n> Завантажуємо пояснювальну записку (File ID: {file_id})...")
        file_bytes = download_note_file(file_id)
        if file_bytes:
            text = extract_text_from_docx(file_bytes)
            final_data['summary'] = get_summary_from_gpt(text)
        else:
            final_data['summary'] = "Не вдалося завантажити файл пояснювальної записки."
    else:
        final_data['summary'] = "Пояснювальну записку не знайдено."

    final_data['analysis_date'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    print("\n" + "="*50)
    print("\n--- Контрольна перевірка цілісності даних ---")
    print("Назва законопроєкту (без форматування pprint):\n", final_data['title'])
    print("---------------------------------------------")
    print("РЕЗУЛЬТАТ АНАЛІЗУ ЗАКОНОПРОЄКТУ")
    print("="*50)
    pprint(final_data, sort_dicts=False)
    print("="*50)

if __name__ == "__main__":
    main()
