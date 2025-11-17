import requests
from bs4 import BeautifulSoup
import os, sys, json, io, subprocess, re
from datetime import datetime, timezone
import docx, pdfplumber, openai, pytesseract
from pdf2image import convert_from_bytes
from striprtf.striprtf import rtf_to_text

# --- КОНФІГУРАЦІЯ ---
COMMITTEE_URL = "https://itd.rada.gov.ua/billinfo/Bills/commBillProcIdMain/5296?current=1"
COMMITTEE_PAGE_URL = ""
DATABASE_FILE, BOT_TOKEN, CHAT_ID = "", "", ""
HEADERS = { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36' }
BASE_URL = 'https://itd.rada.gov.ua'
FETCH_DEPUTIES_URL = 'http://w1.c1.rada.gov.ua/pls/site2/fetch_mps?skl_id=10'
KABMIN_URL = 'https://www.kmu.gov.ua/uryad-ta-organi-vladi/team'
OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY')
openai.api_key = OPENAI_API_KEY
FACTION_MAP = { "слуга народу": "СН", "європейська солідарність": "ЄС", "батьківщина": "Батьківщина", "голос": "Голос", "довіра": "Довіра", "за майбутнє": "За майбутнє", "платформа за життя та мир": "ПЗЖМ", "відновлення україни": "Відновлення", "опозиційна платформа - за життя": "ОПЗЖ" }
deputies_cache = None
prime_minister_cache = None

# --- ДОПОМІЖНІ ФУНКЦІЇ ---
def cache_all_deputies():
    global deputies_cache
    if deputies_cache is not None: return deputies_cache
    
    print("    [i] Вперше завантажую та кешую дані депутатів з XML API...")
    deputies_cache = {}
    try:
        response = requests.get(API_DEPUTIES_URL_XML, timeout=30); response.raise_for_status()
        soup = BeautifulSoup(response.content, "xml")
        
        for mp in soup.find_all('mp'):
            surname = mp.surname.text if mp.surname else ''
            firstname = mp.firstname.text if mp.firstname else ''
            patronymic = mp.patronymic.text if mp.patronymic else ''
            full_name = f"{surname} {firstname} {patronymic}".strip()
            if not full_name: continue

            faction, committee = "Позафракційний", "Не вказано"
            for post in mp.find_all('post_fr'):
                if post.find('is_fr') and post.find('is_fr').text == '1':
                    if post.find('association_name'): faction = post.find('association_name').text
                if post.find('type') and post.find('type').text == '2':
                    if post.find('association_name'): committee = post.find('association_name').text
            
            deputies_cache[full_name.lower()] = {
                "full_name": full_name,
                "faction": get_faction_abbreviation(faction),
                "committee": committee
            }
    except Exception as e: print(f"    [!!!] Критична помилка при кешуванні депутатів: {e}")
    print(f"    > Закешовано {len(deputies_cache)} депутатів.")
    return deputies_cache

# --- ДОПОМІЖНІ ФУНКЦІЇ ---
def get_current_prime_minister():
    global prime_minister_cache
    if prime_minister_cache is not None: return prime_minister_cache
    print("    [i] Вперше завантажую дані про Прем'єр-міністра...")
    try:
        response = requests.get(KABMIN_URL, headers=HEADERS, timeout=15); response.raise_for_status()
        soup = BeautifulSoup(response.text, 'lxml')
        pm_card = soup.find('div', class_='name', string=re.compile("Прем'єр-міністр"))
        if pm_card:
            pm_name = pm_card.find_next_sibling('div', class_='h3').text.strip()
            prime_minister_cache = pm_name
            print(f"    > Поточний Прем'єр-міністр: {pm_name}")
            return pm_name
    except Exception as e: print(f"    [!!!] Не вдалося отримати дані про Прем'єр-міністра: {e}")
    prime_minister_cache = "" # Кешуємо порожній результат, щоб не пробувати знову
    return ""

def cache_all_deputies():
    global deputies_cache
    if deputies_cache is not None: return deputies_cache
    
    print("    [i] Вперше завантажую та кешую список депутатів зі старого сайту (fetch_mps)...")
    deputies_cache = {}
    try:
        response = requests.get(FETCH_DEPUTIES_URL, headers=HEADERS, timeout=30)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'lxml', from_encoding='windows-1251')
        
        for item in soup.find_all('li'):
            link_tag = item.select_one('p.title > a')
            if not link_tag: continue
            
            full_name = ' '.join(link_tag.text.split())
            if not full_name: continue

            faction, committee = "Позафракційний", "Не вказано"
            for dt in item.find_all('dt'):
                dd = dt.find_next_sibling('dd')
                if not dd: continue
                dt_text, dd_text = dt.text.lower(), dd.text.lower()
                if 'фракція' in dt_text:
                    for key, value in FACTION_MAP.items():
                        if key in dd_text: faction = value; break
                if 'посада' in dt_text and 'комітет' in dd_text:
                    match = re.search(r'комітет.+з питань\s+(.*)', dd_text)
                    if match: committee = match.group(1).strip()
            
            deputies_cache[full_name.lower()] = {"full_name": full_name, "faction": faction, "committee": committee}
    except Exception as e: print(f"    [!!!] Критична помилка при кешуванні депутатів: {e}")
    print(f"    > Закешовано {len(deputies_cache)} депутатів.")
    return deputies_cache

def normalize_committee_name(full_name: str):
    if not isinstance(full_name, str): return ""
    keyword = "з питань"; start_index = full_name.find(keyword)
    if start_index != -1: return full_name[start_index + len(keyword):].lower().strip()
    return full_name.lower().strip()

def get_faction_abbreviation(full_faction_name: str):
    if not isinstance(full_faction_name, str): return "Не вказано"
    for key, value in FACTION_MAP.items():
        if key.lower() in full_faction_name.lower(): return value
    return full_faction_name.replace("Член депутатської фракції політичної партії", "").strip()

def parse_deputy_page(deputy_url: str):
    global BASE_URL_PEOPLE, BASE_URL # <--- ДОДАЙТЕ ЦЕЙ РЯДОК
    try:
        if not deputy_url.startswith('http'):
            if deputy_url.startswith('/body'): deputy_url = BASE_URL_PEOPLE + deputy_url
            else: deputy_url = BASE_URL + deputy_url
        response = requests.get(deputy_url, headers=HEADERS, timeout=10); response.raise_for_status()
        soup = BeautifulSoup(response.text, 'lxml')
        faction_span = soup.find('div', class_='post', string=lambda t: 'Фракція' in t if t else False)
        full_faction = faction_span.text.replace('Фракція або група:', '').strip() if faction_span else 'Позафракційні'
        faction = get_faction_abbreviation(full_faction)
        committees_p = soup.find('div', class_='post', string=lambda t: 'Комітет:' in t if t else False)
        committees = committees_p.text.replace('Комітет:', '').strip() if committees_p else 'Не вказано'
        return {"faction": faction, "committees": committees}
    except Exception as e:
        print(f"      [!] Помилка парсингу сторінки депутата {deputy_url}: {e}")
        return None

# --- БЛОК TELEGRAM ---
def send_telegram_notification(bill_data):
    """Формує та відправляє сповіщення в Telegram (фінальна версія)."""
    print(f"    > Відправка сповіщення в Telegram...")
    
    # Визначаємо тип документа
    doc_type = "Новий проєкт постанови" if "постанови" in bill_data.get('title', '').lower() else "Новий законопроєкт"
    # Очищуємо назву комітету від дублювання
    committee_name = bill_data.get('main_committee', '').replace("Комітет Верховної Ради України ", "")

    is_member_text = "є членом" if bill_data.get('is_initiator_in_main_committee') else "не є членом"
    initiator_faction_text = bill_data.get('initiator_faction', 'N/A')
    
    # Не показуємо деталі для не-депутатів
    if initiator_faction_text == "N/A":
        initiator_line = f"<b>Ініціатор:</b> {bill_data.get('initiator', 'Не вказано')}"
    else:
        initiator_name = bill_data.get('initiator', 'Не вказано').replace(" та ін.", "").strip()
        initiator_details = f"<i>({initiator_faction_text}, {is_member_text} профільного комітету)</i>"
        initiator_line = f"<b>Ініціатор:</b> {initiator_name} {initiator_details}"
        if " та ін." in bill_data.get('initiator', ''):
            initiator_line += " та ін."
    
    summary = bill_data.get('summary', 'Саммарі відсутнє.')
    summary_block = "" if "не знайдено" in summary.lower() or "не вдалося" in summary.lower() or len(summary) < 20 else f"<blockquote expandable>{summary}</blockquote>"

    main_text = (
        f"📄 <b>{doc_type} на розгляді Комітету ВРУ {committee_name}</b>\n\n"
        f'<a href="{bill_data.get("url", "")}"><b>{bill_data.get("title", "")} ({bill_data.get("number", "")} від {bill_data.get("registration_date", "")})</b></a>\n\n'
        f"{initiator_line}\n\n"
        f"{summary_block}\n\n"
        f"<i>ℹ️ Сформовано ШІ без перевірки людиною.</i>"
    )

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {'chat_id': CHAT_ID, 'text': main_text, 'parse_mode': 'HTML', 'disable_web_page_preview': True}
    
    try:
        response = requests.post(url, json=payload, timeout=10)
        if response.status_code == 200 and response.json().get("ok"):
            print("    > Сповіщення успішно відправлено!")
        else:
            print(f"    [!!!] Помилка відправки в Telegram: {response.text}")
    except Exception as e:
        print(f"    [!!!] Критична помилка під час відправки в Telegram: {e}")

def load_database():
    """Завантажує базу даних законопроєктів."""
    if not os.path.exists(DATABASE_FILE):
        return []
    try:
        with open(DATABASE_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except json.JSONDecodeError:
        print(f"    [!] Помилка читання {DATABASE_FILE}. Створюється нова база.")
        return []

def save_to_database(bill_data, database):
    """Додає дані нового законопроєкту в базу і зберігає її."""
    database.append(bill_data)
    with open(DATABASE_FILE, 'w', encoding='utf-8') as f:
        json.dump(database, f, ensure_ascii=False, indent=4)

def download_note_file(file_id: str):
    """Завантажує файл. Повертає вміст у вигляді байтів."""
    intermediate_page_url = f"{BASE_URL}/billinfo/Bills/pubFile/{file_id}"
    download_api_url = f"{BASE_URL}/billinfo/api/file/download/"
    session = requests.Session()
    headers = HEADERS.copy()
    headers.update({'x-file-id': file_id, 'Referer': intermediate_page_url})
    try:
        session.get(intermediate_page_url, headers={'User-Agent': HEADERS['User-Agent']})
        response = session.get(download_api_url, headers=headers)
        response.raise_for_status()
        return response.content
    except requests.exceptions.RequestException:
        return None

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

# --- ОСНОВНА ФУНКЦІЯ ОБРОБКИ (ОНОВЛЕНО) ---
def process_single_bill(bill_url: str):
    print(f"\n--- Обробка законопроєкту: {bill_url} ---")
    try:
        response = requests.get(bill_url, headers=HEADERS, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'lxml')
        
        bill_data = {'url': bill_url}
        bill_data['title'] = soup.find('h2', class_='h2 text').text.strip()
        
        number_date_div = soup.find('div', string=lambda t: t and 'Номер, дата реєстрації:' in t)
        if number_date_div:
            number_date_text = number_date_div.find_next_sibling('div').text.strip()
            parts = number_date_text.split('від')
            bill_data['number'] = f"№{parts[0].strip()}"
            bill_data['registration_date'] = parts[1].strip() if len(parts) > 1 else "N/A"
        else:
            bill_data['number'] = "N/A"
            bill_data['registration_date'] = "N/A"

        main_committee_div = soup.find('div', string=lambda t: t and "Головний комітет:" in t)
        if main_committee_div:
            committee_full_text = main_committee_div.find_next_sibling('div').text.strip()
            committee_keyword = "Комітет"
            committee_start_index = committee_full_text.find(committee_keyword)
            bill_data['main_committee'] = committee_full_text[committee_start_index:].strip() if committee_start_index != -1 else committee_full_text
        else:
            bill_data['main_committee'] = "Не вказано"
        
        # --- ФІНАЛЬНА ЛОГІКА ІДЕНТИФІКАЦІЇ ІНІЦІАТОРА ---
        initiators_div = soup.find('div', string=lambda t: t and "Ініціатор(и) законопроекту:" in t)
        if initiators_div:
            container = initiators_div.find_next_sibling('div')
            raw_name = ' '.join(container.text.split())
            
            # Очищуємо ім'я першого ініціатора для пошуку
            clean_first_initiator_name = raw_name.split(',')[0].replace('(IX скликання)', '').strip()
            
            initiators_links = container.find_all('a')
            if len(initiators_links) > 1:
                bill_data['initiator'] = f"{clean_first_initiator_name} та ін."
            else:
                bill_data['initiator'] = clean_first_initiator_name

            is_president = "президент" in raw_name.lower() or "зеленський" in raw_name.lower()
            current_pm = get_current_prime_minister()
            is_pm = current_pm and current_pm.lower() in raw_name.lower()

            if is_president:
                bill_data['initiator'] = "Президент України Володимир Зеленський"
                bill_data['initiator_faction'] = "N/A"
                bill_data['is_initiator_in_main_committee'] = False
            elif is_pm:
                bill_data['initiator'] = f"Прем'єр-міністр України {raw_name}"
                bill_data['initiator_faction'] = "N/A"
                bill_data['is_initiator_in_main_committee'] = False
            else:
                # Пошук депутата в кеші
                search_name_lower = ' '.join(clean_first_initiator_name.split()[:3]).lower()
                deputy_data = deputies_cache.get(search_name_lower)
                
                if deputy_data:
                    bill_data['initiator_faction'] = deputy_data['faction']
                    normalized_main = normalize_committee_name(bill_data.get('main_committee', ''))
                    normalized_deputy = normalize_committee_name(deputy_data.get('committee', ''))
                    bill_data['is_initiator_in_main_committee'] = normalized_main in normalized_deputy
                else:
                    bill_data['initiator_faction'] = "N/A"
                    bill_data['is_initiator_in_main_committee'] = False
        else:
            bill_data['initiator'] = "Не вказано"
            bill_data['initiator_faction'] = "N/A"
            bill_data['is_initiator_in_main_committee'] = False
            
        # --- Логіка пошуку файлу для аналізу ---
        note_link = soup.find('a', class_='downloadFile', string=lambda text: text and 'Пояснювальна записка' in text)
        if not note_link:
            print("    [i] Пояснювальну записку не знайдено, шукаю Проект/Проєкт Постанови...")
            note_link = soup.find('a', class_='downloadFile', string=re.compile(r"Про[еє]кт Постанови"))
        
        if note_link:
            file_id = note_link.get('data-id'); file_ext = note_link.get('data-ext', '.unknown')
            print(f"    > Завантажую документ для аналізу (File ID: {file_id}, Тип: {file_ext})...")
            file_bytes = download_note_file(file_id)
            if file_bytes:
                text = extract_text_from_file(file_bytes, file_ext)
                bill_data['summary'] = get_summary_from_gpt(text)
            else:
                bill_data['summary'] = "Не вдалося завантажити файл для аналізу."
        else:
            bill_data['summary'] = "Документ для аналізу не знайдено."
        
        bill_data['analysis_date'] = datetime.now(timezone.utc).isoformat()
        return bill_data
    except Exception as e:
        print(f"    [!!!] Критична помилка при обробці {bill_url}: {e}")
        return None

# --- ГОЛОВНА ЛОГІКА ---
def main():
    global COMMITTEE_URL, DATABASE_FILE, BOT_TOKEN, CHAT_ID, COMMITTEE_PAGE_URL
    script_name = os.path.basename(sys.argv[0])
    try:
        with open('telegram_config.json', 'r', encoding='utf-8') as f:
            config = json.load(f).get(script_name)
        if not config:
            print(f"[!!!] Не знайдено конфігурацію для {script_name}")
            return
        
        BOT_TOKEN = config['bot_token']
        CHAT_ID = config['chat_id']
        COMMITTEE_PAGE_URL = config.get('committee_page_url', '') # Цей рядок може бути відсутнім у старій версії
        DATABASE_FILE = script_name.replace('_parser.py', '_database.json')

        with open(script_name, 'r') as f:
            for line in f:
                if 'COMMITTEE_URL = "' in line and '""' not in line:
                    COMMITTEE_URL = line.split('"')[1]
                    break
        if not COMMITTEE_URL:
            print(f"[!!!] Не вдалося знайти COMMITTEE_URL у файлі {script_name}")
            return

    except Exception as e:
        print(f"[!!!] Помилка завантаження конфігурації: {e}")
        return
    
    print(f"--- Запуск парсера для {script_name} ---")
    
    # Кешуємо депутатів один раз на початку
    cache_all_deputies()
    
    database = load_database()
    processed_urls = {item.get('url') for item in database}
    print(f"В базі вже є {len(processed_urls)} законопроєктів.")
    
    try:
        response = requests.get(COMMITTEE_URL, headers=HEADERS)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        print(f"[!!!] Не вдалося завантажити головну сторінку комітету ({COMMITTEE_URL}): {e}")
        return
        
    soup = BeautifulSoup(response.text, 'lxml')
    bill_tables = soup.find_all('table', class_='table-hover')
    if not bill_tables:
        print("[!!!] Не знайдено таблиць.")
        return
    
    all_bills_urls = [BASE_URL + a['href'] for table in bill_tables for a in table.find_all('a', class_='link-blue', href=True)]
    unique_urls = list(dict.fromkeys(all_bills_urls))
    print(f"Знайдено {len(unique_urls)} унікальних посилань.")
    
    new_bills_found = 0
    for bill_url in reversed(unique_urls):
        if bill_url in processed_urls:
            continue
        new_bills_found += 1
        bill_data = process_single_bill(bill_url)
        if bill_data:
            save_to_database(bill_data, database)
            processed_urls.add(bill_data['url'])
            print(f"    > Успішно оброблено та збережено в базу: {bill_data.get('number', 'N/A')}")
            
            # СПОВІЩЕННЯ УВІМКНЕНО!
            if "не знайдено" not in bill_data.get('summary', '').lower() and "не вдалося" not in bill_data.get('summary', '').lower():
                send_telegram_notification(bill_data)
    
    if new_bills_found == 0:
        print("\nНових законопроєктів не знайдено.")
    else:
        print(f"\nЗавершено. Оброблено та додано в базу {new_bills_found} нових законопроєктів.")

if __name__ == "__main__":
    main()
