import requests
from bs4 import BeautifulSoup
import os
import json
import time
import re
from datetime import datetime
import io
import docx
import pdfplumber
import openai
import subprocess
import pytesseract
from pdf2image import convert_from_bytes
from striprtf.striprtf import rtf_to_text

# --- КОНФІГУРАЦІЯ ТА ДОПОМІЖНІ ФУНКЦІЇ ---
HEADERS = { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36' }
BASE_URL = 'https://itd.rada.gov.ua'
DEPUTIES_LIST_URL = 'https://people.rada.gov.ua/body/view/vr-mps'
OPENAI_API_KEY = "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"
openai.api_key = OPENAI_API_KEY
FACTION_MAP = { "СЛУГА НАРОДУ": "СН", "ЄВРОПЕЙСЬКА СОЛІДАРНІСТЬ": "ЄС", "Батьківщина": "Батьківщина", "ГОЛОС": "Голос", "ДОВІРА": "Довіра", "За майбутнє": "За майбутнє", "Платформа за життя та мир": "ПЗЖМ", "Відновлення України": "Відновлення", "ОПОЗИЦІЙНА ПЛАТФОРМА - ЗА ЖИТТЯ": "ОПЗЖ", "Позафракційні": "Позафракційний" }
deputies_cache = None

def get_deputies_list():
    global deputies_cache
    if deputies_cache is not None: return deputies_cache
    print("    [i] Вперше завантажую загальний список депутатів...")
    deputies_cache = {}
    try:
        response = requests.get(DEPUTIES_LIST_URL, headers=HEADERS, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'lxml')
        for li in soup.find_all('li', class_='mp-card'):
            link = li.find('a', href=True)
            full_name_text = ' '.join(li.find('h3').text.split())
            if link and full_name_text:
                deputies_cache[full_name_text] = link['href']
    except Exception as e: print(f"    [!!!] Не вдалося завантажити список депутатів: {e}")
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
    try:
        if not deputy_url.startswith('http'):
            if deputy_url.startswith('/body'): deputy_url = 'https://people.rada.gov.ua' + deputy_url
            else: deputy_url = 'https://itd.rada.gov.ua' + deputy_url
        response = requests.get(deputy_url, headers=HEADERS, timeout=10); response.raise_for_status()
        soup = BeautifulSoup(response.text, 'lxml')
        faction_span = soup.find('span', string=lambda t: 'ФРАКЦІЯ:' in t if t else False)
        if not faction_span: faction_span = soup.find('div', class_='post', string=lambda t: 'Фракція' in t if t else False)
        full_faction = faction_span.text.replace('Фракція або група:', '').replace('ФРАКЦІЯ:', '').strip() if faction_span else 'Позафракційні'
        faction = get_faction_abbreviation(full_faction)
        committees_p = soup.select_one('div.des_inform p')
        if not committees_p: committees_p = soup.find('div', class_='post', string=lambda t: 'Комітет:' in t if t else False)
        committees = committees_p.text.replace('Комітет:', '').strip() if committees_p else 'Не вказано'
        return {"faction": faction, "committees": committees}
    except Exception as e:
        print(f"      [!] Помилка парсингу сторінки депутата {deputy_url}: {e}")
        return None

# ЗАМІНІТЬ СТАРУ ФУНКЦІЮ НА ЦЮ
def get_initiator_url_from_bill_page(bill_url: str):
    try:
        response = requests.get(bill_url, headers=HEADERS, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'lxml')
        
        initiators_div = soup.find('div', string=lambda t: "Ініціатор(и) законопроекту:" in t if t else False)
        if not initiators_div: return None

        container = initiators_div.find_next_sibling('div')
        first_link = container.find('a')
        
        if first_link and first_link.has_attr('href'):
            return first_link['href']

        raw_name = ' '.join(container.text.split()) # Очищуємо від зайвих пробілів
        if not raw_name: return None
        
        # Беремо перші два слова (Прізвище та Ім'я) для пошуку
        name_parts_to_search = raw_name.split()[:2]
        if len(name_parts_to_search) < 2: 
            # Якщо тільки одне слово (прізвище)
            if len(name_parts_to_search) == 1:
                search_tuple = (name_parts_to_search[0].lower(),)
            else:
                return None
        else:
            search_tuple = (name_parts_to_search[0].lower(), name_parts_to_search[1].lower())

        deputies = get_deputies_list()
        found_deputies = []
        for full_name_from_cache, url in deputies.items():
            cache_name_parts = full_name_from_cache.lower().split()
            
            # Порівнюємо прізвище та ім'я
            if len(search_tuple) == 2:
                if len(cache_name_parts) >= 2 and cache_name_parts[0] == search_tuple[0] and cache_name_parts[1] == search_tuple[1]:
                    found_deputies.append(url)
            # Порівнюємо тільки прізвище
            elif len(search_tuple) == 1:
                 if len(cache_name_parts) >= 1 and cache_name_parts[0] == search_tuple[0]:
                    found_deputies.append(url)

        if len(found_deputies) == 1:
            print(f"      * Знайдено унікальний URL для '{' '.join(name_parts_to_search)}' у загальному списку.")
            return found_deputies[0]
        elif len(found_deputies) > 1:
            print(f"      [!] Знайдено кілька депутатів для '{' '.join(name_parts_to_search)}'. Пропускаємо.")
            return None
        
        return None
    except Exception:
        return None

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


# --- ЗАГЛУШКИ ДЛЯ ФУНКЦІЙ, ЯКІ НЕ ПОТРІБНІ ДЛЯ ОНОВЛЕННЯ ---
def extract_text_from_file(file_bytes, extension: str): return None
def get_summary_from_gpt(text: str): return ""

# --- ГОЛОВНА ЛОГІКА ОНОВЛЕННЯ ---
def main():
    print("--- Запуск скрипта РОЗУМНОГО ОНОВЛЕННЯ баз даних (v6) ---")
    
    db_files = [f for f in os.listdir('.') if f.endswith('_database.json')]
    if not db_files:
        print("Не знайдено файлів баз даних для оновлення.")
        return
    print(f"Знайдено {len(db_files)} баз даних для перевірки.")

    get_deputies_list() # Попередньо завантажуємо список депутатів один раз

    for db_file in db_files:
        print(f"\n--- Перевірка бази: {db_file} ---")
        database = []
        try:
            with open(db_file, 'r', encoding='utf-8') as f:
                database = json.load(f)
        except Exception as e:
            print(f"    [!] Не вдалося прочитати {db_file}: {e}. Пропускаємо.")
            continue

        needs_saving = False
        for bill_data in database:
            bill_number = bill_data.get("number", "N/A")
            
            # Визначаємо, чи потрібно оновлювати
            summary_text = bill_data.get("summary", "")
            summary_is_problematic = "не знайдено" in summary_text.lower() or len(summary_text) < 20
            initiator_is_problematic = not bill_data.get("initiator_faction") or "Помилка" in bill_data.get("initiator_faction", "")

            # Якщо з цим записом все гаразд, йдемо далі
            if not summary_is_problematic and not initiator_is_problematic:
                continue

            needs_saving = True
            print(f"  > Оновлюю запис для ЗП {bill_number} (Причина: проблема з саммарі: {summary_is_problematic}, проблема з ініціатором: {initiator_is_problematic})...")
            
            try:
                response = requests.get(bill_data['url'], headers=HEADERS, timeout=15)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, 'lxml')
                
                # --- Блок 1: ЗАВЖДИ намагаємось оновити інформацію про ініціатора ---
                initiator_url = get_initiator_url_from_bill_page(bill_data['url'])
                
                if initiator_url:
                    deputy_info = parse_deputy_page(initiator_url)
                    if deputy_info:
                        bill_data['initiator_faction'] = deputy_info.get('faction', 'N/A')
                        normalized_main = normalize_committee_name(bill_data.get('main_committee', ''))
                        normalized_deputy = normalize_committee_name(deputy_info.get('committees', ''))
                        new_is_member = normalized_main in normalized_deputy
                        
                        if bill_data.get('is_initiator_in_main_committee') != new_is_member:
                            print(f"      * ОНОВЛЕНО ЧЛЕНСТВО: Стало: {new_is_member} (Було: {bill_data.get('is_initiator_in_main_committee')})")
                        bill_data['is_initiator_in_main_committee'] = new_is_member
                        print(f"      * Успішно оновлено дані депутата.")
                else:
                    # Якщо URL не знайдено, записуємо ім'я і заглушки
                    container = soup.find('div', string=lambda t: "Ініціатор(и) законопроекту:" in t if t else False)
                    if container:
                        container = container.find_next_sibling('div')
                        bill_data['initiator'] = ' '.join(container.text.split())
                    
                    bill_data['initiator_faction'] = "N/A"
                    bill_data['is_initiator_in_main_committee'] = False
                    print(f"      * Ініціатор не є активним депутатом. Записано ім'я.")

                # --- Блок 2: Оновлюємо саммарі, ТІЛЬКИ ЯКЩО воно проблемне ---
                if summary_is_problematic:
                    note_link = soup.find('a', class_='downloadFile', string=lambda text: 'Пояснювальна записка' in text if text else False)
                    if not note_link:
                        note_link = soup.find('a', class_='downloadFile', string=re.compile(r"Про[еє]кт Постанови"))
                    
                    if note_link:
                        file_id = note_link.get('data-id'); file_ext = note_link.get('data-ext', '.unknown')
                        print(f"      > Завантажую документ для аналізу (File ID: {file_id})...")
                        file_bytes = download_note_file(file_id)
                        if file_bytes:
                            text = extract_text_from_file(file_bytes, file_ext)
                            new_summary = get_summary_from_gpt(text)
                            if "Помилка аналізу" not in new_summary:
                                bill_data['summary'] = new_summary
                                print(f"      * Успішно оновлено саммарі.")
                        else:
                            bill_data['summary'] = "Не вдалося завантажити файл для аналізу (оновлено)."
                    else:
                        bill_data['summary'] = "Документ для аналізу не знайдено (оновлено)."
                
                time.sleep(1) # Пауза, щоб не перевантажувати сайт

            except Exception as e:
                print(f"    [!!!] Помилка при оновленні {bill_number}: {e}")

        if needs_saving:
            print(f"    > Зберігаємо оновлену базу {db_file}...")
            with open(db_file, 'w', encoding='utf-8') as f:
                json.dump(database, f, ensure_ascii=False, indent=4)
        else:
            print("    > В цій базі не було записів, що потребують оновлення.")
            
    print("\n--- Розумне оновлення всіх баз даних завершено! ---")

if __name__ == "__main__":
    main()
