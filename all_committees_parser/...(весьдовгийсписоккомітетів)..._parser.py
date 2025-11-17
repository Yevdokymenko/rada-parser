import requests
from bs4 import BeautifulSoup
import os
import sys
import json
import io
import docx
import pdfplumber
import openai
import subprocess
from datetime import datetime
import pytesseract
from pdf2image import convert_from_bytes
from striprtf.striprtf import rtf_to_text

# --- КОНФІГУРАЦІЯ ---
# Цей URL буде автоматично замінено скриптом-генератором
# Унікальний URL для цього комітету
COMMITTEE_URL = ''

# Глобальні змінні, які будуть заповнені з конфігурації
DATABASE_FILE = ""
BOT_TOKEN = ""
CHAT_ID = ""

HEADERS = { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36' }
BASE_URL = 'https://itd.rada.gov.ua'
OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY')
openai.api_key = OPENAI_API_KEY

FACTION_MAP = { "СЛУГА НАРОДУ": "СН", "ЄВРОПЕЙСЬКА СОЛІДАРНІСТЬ": "ЄС", "Батьківщина": "Батьківщина", "ГОЛОС": "Голос", "ДОВІРА": "Довіра", "За майбутнє": "За майбутнє", "Платформа за життя та мир": "ПЗЖМ", "Відновлення України": "Відновлення", "ОПОЗИЦІЙНА ПЛАТФОРМА - ЗА ЖИТТЯ": "ОПЗЖ", "Позафракційні": "Позафракційний" }

# --- БЛОК TELEGRAM ---
def send_telegram_notification(bill_data):
    """Формує та відправляє сповіщення в Telegram."""
    print(f"    > Відправка сповіщення в Telegram...")
    
    is_member_text = "є членом" if bill_data.get('is_initiator_in_main_committee') else "не є членом"
    initiator_details = f"<i>({bill_data.get('initiator_faction', '')}, {is_member_text} профільного комітету)</i>"
    initiator_name = bill_data.get('initiator', 'Не вказано').replace(" та ін.", "").strip()
    initiator_line = f"<b>Ініціатор:</b> {initiator_name} {initiator_details}"
    if " та ін." in bill_data.get('initiator', ''):
        initiator_line += " та ін."

    main_text = (
        f"📄 <b>Новий законопроєкт на розгляді Комітету ВРУ {bill_data.get('main_committee', '')}</b>\n\n"
        f'<a href="{bill_data.get("url", "")}"><b>{bill_data.get("title", "")} ({bill_data.get("number", "")} від {bill_data.get("registration_date", "")})</b></a>\n\n'
        f"{initiator_line}\n\n"
        f"<blockquote expandable>🔍 <b>КОРОТКЕ САММАРІ:</b>\n\n{bill_data.get('summary', 'Не вдалося згенерувати.')}</blockquote>\n\n"
        f"<i>ℹ️ Сформовано ШІ без перевірки людиною.</i>"
    )

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        'chat_id': CHAT_ID,
        'text': main_text,
        'parse_mode': 'HTML',
        'disable_web_page_preview': True
    }
    
    try:
        response = requests.post(url, json=payload, timeout=10)
        if response.status_code == 200 and response.json().get("ok"):
            print("    > Сповіщення успішно відправлено!")
        else:
            print(f"    [!!!] Помилка відправки в Telegram: {response.text}")
    except Exception as e:
        print(f"    [!!!] Критична помилка під час відправки в Telegram: {e}")

# --- БЛОК РОБОТИ З ДАНИМИ ТА ФАЙЛАМИ ---
def load_database():
    if not os.path.exists(DATABASE_FILE): return []
    try:
        with open(DATABASE_FILE, 'r', encoding='utf-8') as f: return json.load(f)
    except json.JSONDecodeError: return []

def save_to_database(bill_data, database):
    database.append(bill_data)
    with open(DATABASE_FILE, 'w', encoding='utf-8') as f: json.dump(database, f, ensure_ascii=False, indent=4)

def download_note_file(file_id: str):
    intermediate_page_url = f"{BASE_URL}/billinfo/Bills/pubFile/{file_id}"; download_api_url = f"{BASE_URL}/billinfo/api/file/download/"
    session = requests.Session(); headers = HEADERS.copy(); headers.update({'x-file-id': file_id, 'Referer': intermediate_page_url})
    try:
        session.get(intermediate_page_url, headers={'User-Agent': HEADERS['User-Agent']}); response = session.get(download_api_url, headers=headers); response.raise_for_status()
        return response.content
    except requests.exceptions.RequestException: return None

def extract_text_from_docx(file_bytes):
    try: return '\n'.join([p.text for p in docx.Document(io.BytesIO(file_bytes)).paragraphs if p.text.strip()])
    except Exception: return None

def extract_text_from_doc(file_bytes):
    try:
        process = subprocess.run(['antiword', '-'], input=file_bytes, capture_output=True, text=True, check=True)
        return process.stdout
    except Exception: return None
        
def extract_text_from_rtf(file_bytes):
    try: return rtf_to_text(file_bytes.decode('utf-8', errors='ignore'))
    except Exception: return None

def extract_text_from_pdf(file_bytes):
    try:
        text = "";
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text();
                if page_text: text += page_text + "\n"
        if len(text.strip()) > 100: print("    [i] Текст успішно вилучено з PDF (текстовий шар)."); return text
    except Exception: pass
    print("    [!] Текстовий шар у PDF відсутній або не читається. Запускаємо повільний процес OCR...")
    full_text_ocr = ""
    try:
        images = convert_from_bytes(file_bytes);
        for i, image in enumerate(images):
            print(f"        > Розпізнавання сторінки {i+1}/{len(images)}...")
            full_text_ocr += pytesseract.image_to_string(image, lang='ukr') + "\n"
        return full_text_ocr
    except Exception as e: print(f"    [!!!] Помилка під час OCR: {e}"); return None

def extract_text_from_file(file_bytes, extension: str):
    if extension == '.docx': return extract_text_from_docx(file_bytes)
    if extension == '.doc': return extract_text_from_doc(file_bytes)
    if extension == '.rtf': return extract_text_from_rtf(file_bytes)
    if extension == '.pdf': return extract_text_from_pdf(file_bytes)
    print(f"    [!] Невідоме розширення файлу: {extension}. Обробка неможлива.")
    return None

def get_summary_from_gpt(text: str):
    if not text or len(str(text).strip()) < 150: return "Текст пояснювальної записки занадто короткий, відсутній, або не вдалося розпізнати."
    print("    [i] Відправка тексту в OpenAI для реального аналізу...")
    system_prompt = (
        "Ти — асистент-аналітик, що створює стислий виклад (саммарі) пояснювальної записки до законопроєкту.\n\n"
        "**Інструкції:**\n"
        "1. Уважно прочитай наданий текст.\n"
        "2. На основі тексту, своїми словами опиши:\n"
        "   - Яку проблему вирішує законопроєкт.\n"
        "   - Які основні зміни пропонуються.\n"
        "   - Чому, на думку авторів, ці зміни необхідні.\n"
        "   - Якого результату очікують автори.\n\n"
        "**Вимоги до стилю та формату:**\n"
        "- **Перспектива:** Напиши саммарі так, ніби його готує досвідчений юрист та економічний аналітик для швидкого огляду. Текст має бути змістовним, структурованим та по суті.\n"
        "- **Формат:** Відповідь має бути у формі суцільного, зв'язного тексту з 5-8 речень.\n"
        "- **ЗАБОРОНЕНО** використовувати нумеровані або марковані списки.\n\n"
        "**СУВОРІ ОБМЕЖЕННЯ:**\n"
        "- **ЗАБОРОНЕНО** аналізувати, критикувати, давати рекомендації, власні оцінки або будь-яку інформацію, якої немає в тексті.\n"
        "- Твій результат — це **виключно** стислий, нейтральний переказ фактів з наданого документа."
    )
    try:
        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(model="gpt-5-nano", messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": text}])
        return response.choices[0].message.content.strip()
    except Exception as e: return f"Помилка аналізу: {e}"

def get_faction_abbreviation(full_faction_name: str):
    for key, value in FACTION_MAP.items():
        if key.lower() in full_faction_name.lower(): return value
    return full_faction_name.replace("Член депутатської фракції політичної партії", "").strip()

def parse_deputy_page(deputy_url: str):
    try:
        response = requests.get(deputy_url, headers=HEADERS); response.raise_for_status(); soup = BeautifulSoup(response.text, 'lxml')
        faction_span = soup.find('span', string=lambda t: 'ФРАКЦІЯ:' in t if t else False)
        full_faction = faction_span.text.replace('ФРАКЦІЯ:', '').strip() if faction_span else 'Позафракційні'
        faction = get_faction_abbreviation(full_faction); committees_p = soup.select_one('div.des_inform p'); committees = committees_p.text.strip() if committees_p else 'Не вказано'
        return {"faction": faction, "committees": committees}
    except Exception: return {"faction": "Помилка парсингу", "committees": "Помилка парсингу"}

def process_single_bill(bill_url: str):
    print(f"\n--- Обробка нового законопроєкту: {bill_url} ---")
    try:
        response = requests.get(bill_url, headers=HEADERS); response.raise_for_status(); soup = BeautifulSoup(response.text, 'lxml')
        bill_data = {'url': bill_url}; bill_data['title'] = soup.find('h2', class_='h2 text').text.strip()
        number_date_div = soup.find('div', string=lambda t: 'Номер, дата реєстрації:' in t if t else False).find_next_sibling('div')
        number_date_text = number_date_div.text.strip() if number_date_div else "N/A від N/A"
        parts = number_date_text.split('від'); bill_data['number'] = f"№{parts[0].strip()}"; bill_data['registration_date'] = parts[1].strip() if len(parts) > 1 else "N/A"
        initiators_div = soup.find('div', string=lambda t: "Ініціатор(и) законопроекту:" in t if t else False)
        if initiators_div:
            initiators_links = initiators_div.find_next_sibling('div').find_all('a'); initiators_list = [i.text.strip().replace('(IX скликання)', '').replace(',', '').strip() for i in initiators_links]
            bill_data['initiator'] = f"{initiators_list[0]} та ін." if len(initiators_list) > 1 else (initiators_list[0] if initiators_list else "Не вказано")
        else: initiators_links = []; bill_data['initiator'] = "Не вказано"
        main_committee_div = soup.find('div', string=lambda t: "Головний комітет:" in t if t else False)
        if main_committee_div:
            committee_full_text = main_committee_div.find_next_sibling('div').text.strip(); committee_keyword = "Комітет"; committee_start_index = committee_full_text.find(committee_keyword)
            bill_data['main_committee'] = committee_full_text[committee_start_index:].strip() if committee_start_index != -1 else committee_full_text
        else: bill_data['main_committee'] = "Не вказано"
        if initiators_links:
            print(f"    > Парсимо сторінку першого ініціатора..."); deputy_info = parse_deputy_page(initiators_links[0]['href'])
            bill_data['initiator_faction'] = deputy_info['faction']; bill_data['is_initiator_in_main_committee'] = bill_data['main_committee'] in deputy_info['committees']
        note_link = soup.find('a', class_='downloadFile', string=lambda text: 'Пояснювальна записка' in text if text else False)
        if note_link:
            file_id = note_link.get('data-id'); file_ext = note_link.get('data-ext', '.unknown')
            print(f"    > Завантажуємо пояснювальну записку (File ID: {file_id}, Тип: {file_ext})..."); file_bytes = download_note_file(file_id)
            if file_bytes:
                text = extract_text_from_file(file_bytes, file_ext); bill_data['summary'] = get_summary_from_gpt(text)
            else: bill_data['summary'] = "Не вдалося завантажити файл пояснювальної записки."
        else: bill_data['summary'] = "Пояснювальну записку не знайдено."
        bill_data['analysis_date'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return bill_data
    except Exception as e: print(f"    [!!!] Критична помилка при обробці {bill_url}: {e}"); return None

# --- ГОЛОВНА ЛОГІКА ---
def main():
    script_name = os.path.basename(sys.argv[0])
    try:
        with open('telegram_config.json', 'r', encoding='utf-8') as f:
            config = json.load(f).get(script_name)
        if not config:
            print(f"[!!!] Не знайдено конфігурацію для {script_name} у telegram_config.json")
            return
        
        global BOT_TOKEN, CHAT_ID
        BOT_TOKEN = config['bot_token']
        CHAT_ID = config['chat_id']

        global DATABASE_FILE
        DATABASE_FILE = script_name.replace('_parser.py', '_database.json')

    except FileNotFoundError:
        print("[!!!] Файл конфігурації telegram_config.json не знайдено.")
        return
    except Exception as e:
        print(f"[!!!] Помилка завантаження конфігурації: {e}")
        return
    
    print(f"--- Запуск парсера для {script_name} ---")
    database = load_database(); processed_urls = {item.get('url') for item in database}
    print(f"В базі вже є {len(processed_urls)} законопроєктів.")
    
    try:
        response = requests.get(COMMITTEE_URL, headers=HEADERS); response.raise_for_status()
    except requests.exceptions.RequestException as e:
        print(f"[!!!] Не вдалося завантажити головну сторінку комітету ({COMMITTEE_URL}): {e}"); return
        
    soup = BeautifulSoup(response.text, 'lxml'); bill_tables = soup.find_all('table', class_='table-hover')
    if not bill_tables: print("[!!!] Не знайдено таблиць із законопроєктами на сторінці."); return
    
    all_bills_urls = [BASE_URL + a['href'] for table in bill_tables for a in table.find_all('a', class_='link-blue', href=True)]
    unique_urls = list(dict.fromkeys(all_bills_urls))
    print(f"Знайдено {len(unique_urls)} унікальних посилань на законопроєкти.")
    
    new_bills_found = 0
    for bill_url in reversed(unique_urls):
        if bill_url in processed_urls: continue
        
        new_bills_found += 1
        bill_data = process_single_bill(bill_url)
        
        if bill_data:
            save_to_database(bill_data, database)
            processed_urls.add(bill_url)
            print(f"    > Успішно оброблено та збережено в базу: {bill_data.get('number', 'N/A')}")
#            if "Пояснювальну записку не знайдено" not in bill_data.get('summary', '') and "Текст пояснювальної записки" not in bill_data.get('summary', ''):
#               send_telegram_notification(bill_data)

    if new_bills_found == 0: print("\nНових законопроєктів не знайдено.")
    else: print(f"\nЗавершено. Оброблено та додано в базу {new_bills_found} нових законопроєктів.")

if __name__ == "__main__":
    main()
