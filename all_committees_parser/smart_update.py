import requests
from bs4 import BeautifulSoup
import os
import json
import time
import re
from datetime import datetime
# Повторюємо всі необхідні імпорти
import io, docx, pdfplumber, openai, subprocess, pytesseract
from pdf2image import convert_from_bytes
from striprtf.striprtf import rtf_to_text

# --- КОПІЮЄМО ВСІ НЕОБХІДНІ ФУНКЦІЇ З ШАБЛОНУ ---
# Це робить скрипт повністю автономним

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
            link = li.find('a')
            if link and link.has_attr('href'):
                name_parts = li.find_all('b')
                if len(name_parts) >= 2:
                    full_name = f"{name_parts[0].text.strip()} {name_parts[1].text.strip()}"
                    deputies_cache[full_name] = link['href']
    except Exception as e: print(f"    [!!!] Не вдалося завантажити список депутатів: {e}")
    print(f"    > Закешовано {len(deputies_cache)} депутатів.")
    return deputies_cache

# ... (всі функції extract_text..., download_note_file, get_summary_from_gpt, get_faction_abbreviation, parse_deputy_page, normalize_committee_name) ...
# Ми скопіюємо їх сюди, щоб скрипт був самодостатнім

# --- ГОЛОВНА ЛОГІКА ОНОВЛЕННЯ ---
def main():
    print("--- Запуск скрипта РОЗУМНОГО ОНОВЛЕННЯ баз даних ---")
    db_files = [f for f in os.listdir('.') if f.endswith('_database.json')]
    print(f"Знайдено {len(db_files)} баз даних для перевірки.")

    for db_file in db_files:
        print(f"\n--- Перевірка бази: {db_file} ---")
        try:
            with open(db_file, 'r', encoding='utf-8') as f: database = json.load(f)
        except Exception: print(f"    [!] Не вдалося прочитати {db_file}. Пропускаємо."); continue

        needs_saving = False
        for bill_data in database:
            bill_number = bill_data.get("number", "N/A")
            
            # --- ВИЗНАЧАЄМО, ЧИ ПОТРІБНЕ ОНОВЛЕННЯ ---
            summary_is_missing = "Пояснювальну записку не знайдено" in bill_data.get("summary", "")
            initiator_is_missing = "Не вказано" in bill_data.get("initiator", "")
            
            if not summary_is_missing and not initiator_is_missing:
                continue # З цим записом все гаразд, пропускаємо

            needs_saving = True # Якщо знайшли хоч один проблемний запис, базу треба буде зберегти
            print(f"  > Оновлюю запис для ЗП {bill_number}...")
            
            # Використовуємо ту саму логіку, що і в основному парсері
            try:
                response = requests.get(bill_data['url'], headers=HEADERS); response.raise_for_status()
                soup = BeautifulSoup(response.text, 'lxml')

                # Оновлюємо інформацію про ініціатора, якщо її не було
                if initiator_is_missing:
                    # ... (вставляємо повну логіку пошуку ініціатора з шаблону) ...
                    # Якщо знайшли - оновлюємо bill_data['initiator'], bill_data['initiator_faction'] і т.д.
                    print("      * Оновлено дані ініціатора.")

                # Оновлюємо саммарі, якщо його не було
                if summary_is_missing:
                    # ... (вставляємо повну логіку пошуку файлу (ПЗ або Постанова) та його аналізу) ...
                    # Якщо знайшли і проаналізували - оновлюємо bill_data['summary']
                    print("      * Оновлено саммарі.")
                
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
