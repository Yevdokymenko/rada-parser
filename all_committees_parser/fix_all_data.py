import requests
from bs4 import BeautifulSoup
import os
import json
import time
import re
from datetime import datetime

# --- КОНФІГУРАЦІЯ ТА ДОПОМІЖНІ ФУНКЦІЇ ---
HEADERS = { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36' }
API_DEPUTIES_URL_XML = "https://data.rada.gov.ua/ogd/mps/skl9/mps-data.xml"
KABMIN_URL = 'https://www.kmu.gov.ua/uryad-ta-organi-vladi/team'
FACTION_MAP = { "слуга народу": "СН", "європейська солідарність": "ЄС", "батьківщина": "Батьківщина", "голос": "Голос", "довіра": "Довіра", "за майбутнє": "За майбутнє", "платформа за життя та мир": "ПЗЖМ", "відновлення україни": "Відновлення", "опозиційна платформа - за життя": "ОПЗЖ" }
deputies_cache = None
prime_minister_cache = None

def get_faction_abbreviation(full_faction_name: str):
    if not isinstance(full_faction_name, str): return "Не вказано"
    for key, value in FACTION_MAP.items():
        if key in full_faction_name.lower(): return value
    return full_faction_name.replace("фракції політичної партії", "").strip()

def cache_all_deputies():
    global deputies_cache
    if deputies_cache is not None: return deputies_cache
    print("    [i] Завантажую та кешую дані депутатів з XML API...")
    deputies_cache = {}
    try:
        response = requests.get(API_DEPUTIES_URL_XML, timeout=30); response.raise_for_status()
        soup = BeautifulSoup(response.content, "xml")
        for mp in soup.find_all('mp'):
            full_name = f"{mp.surname.text} {mp.firstname.text} {mp.patronymic.text}".strip()
            if not full_name: continue
            faction, committee = "Позафракційний", ""
            for post in mp.find_all('post_fr'):
                if post.find('is_fr') and post.find('is_fr').text == '1': faction = post.find('association_name').text
                if post.find('type') and post.find('type').text == '2': committee = post.find('association_name').text
            deputies_cache[full_name.lower()] = {"full_name": full_name, "faction": get_faction_abbreviation(faction), "committee": committee}
    except Exception as e: print(f"    [!!!] Помилка кешування: {e}")
    print(f"    > Закешовано {len(deputies_cache)} депутатів.")
    return deputies_cache

def get_current_prime_minister():
    global prime_minister_cache
    if prime_minister_cache is not None: return prime_minister_cache
    print("    [i] Завантажую дані про Прем'єр-міністра...")
    try:
        response = requests.get(KABMIN_URL, headers=HEADERS, timeout=15); response.raise_for_status()
        soup = BeautifulSoup(response.text, 'lxml')
        pm_card = soup.find('div', class_='name', string=re.compile("Прем'єр-міністр"))
        if pm_card:
            pm_full_name = pm_card.find_next_sibling('div', class_='h3').text.strip()
            prime_minister_cache = pm_full_name
            return pm_full_name
    except Exception: pass
    prime_minister_cache = ""
    return ""

def normalize_committee_name(full_name: str):
    if not isinstance(full_name, str): return ""
    keyword = "з питань"; start_index = full_name.find(keyword)
    if start_index != -1: return full_name[start_index + len(keyword):].lower().strip()
    return full_name.lower().strip()

def main():
    print("--- Запуск фінального виправлення даних ініціаторів (v16) ---")
    cache_all_deputies()
    prime_minister = get_current_prime_minister()
    db_files = [f for f in os.listdir('.') if f.endswith('_database.json')]
    print(f"Знайдено {len(db_files)} баз даних для перевірки.")

    for db_file in db_files:
        print(f"\n--- Обробка: {db_file} ---")
        database, needs_saving = [], False
        try:
            with open(db_file, 'r', encoding='utf-8') as f: database = json.load(f)
        except Exception as e: print(f"    [!] Помилка читання: {e}"); continue
        
        for bill_data in database:
            initiator_faction = bill_data.get("initiator_faction")
            is_problematic = not initiator_faction or initiator_faction in ["N/A", "Позафракційний", "Помилка парсингу"]
            if not is_problematic: continue

            print(f"  > Перевіряю ЗП #{bill_data.get('number')}, ініціатор: {bill_data.get('initiator')}")
            raw_name = bill_data.get('initiator', '').lower()
            
            is_president = "президент" in raw_name or "зеленський" in raw_name
            is_pm = prime_minister and prime_minister.lower() in raw_name

            if is_president:
                bill_data['initiator'] = "Президент України Володимир Зеленський"
                bill_data['initiator_faction'] = "N/A"; bill_data['is_initiator_in_main_committee'] = False
                needs_saving = True
                print("      * Оновлено: ініціатор - Президент.")
            elif is_pm:
                bill_data['initiator'] = f"Прем'єр-міністр України {bill_data.get('initiator')}"
                bill_data['initiator_faction'] = "N/A"; bill_data['is_initiator_in_main_committee'] = False
                needs_saving = True
                print(f"      * Оновлено: ініціатор - Прем'єр-міністр.")
            else:
                search_name = ' '.join(raw_name.replace(' та ін.', '').split()[:3]).lower()
                deputy_data = deputies_cache.get(search_name)
                if deputy_data:
                    bill_data['initiator_faction'] = deputy_data['faction']
                    normalized_main = normalize_committee_name(bill_data.get('main_committee', ''))
                    normalized_deputy = normalize_committee_name(deputy_data.get('committee', ''))
                    bill_data['is_initiator_in_main_committee'] = normalized_main in normalized_deputy
                    needs_saving = True
                    print(f"      * Успішно оновлено дані депутата ({deputy_data['faction']}, членство: {bill_data['is_initiator_in_main_committee']}).")
        
        if needs_saving:
            print(f"    > Зберігаю виправлення в {db_file}...")
            with open(db_file, 'w', encoding='utf-8') as f: json.dump(database, f, ensure_ascii=False, indent=4)
        else:
            print("    > В цій базі не було записів, що потребують виправлення.")
            
    print("\n--- Виправлення завершено! ---")

if __name__ == "__main__":
    main()
