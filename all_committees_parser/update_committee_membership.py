import requests
from bs4 import BeautifulSoup
import os
import json
import time

# --- КОНФІГУРАЦІЯ ТА ДОПОМІЖНІ ФУНКЦІЇ ---
HEADERS = { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36' }
FACTION_MAP = { "СЛУГА НАРОДУ": "СН", "ЄВРОПЕЙСЬКА СОЛІДАРНІСТЬ": "ЄС", "Батьківщина": "Батьківщина", "ГОЛОС": "Голос", "ДОВІРА": "Довіра", "За майбутнє": "За майбутнє", "Платформа за життя та мир": "ПЗЖМ", "Відновлення України": "Відновлення", "ОПОЗИЦІЙНА ПЛАТФОРМА - ЗА ЖИТТЯ": "ОПЗЖ", "Позафракційні": "Позафракційний" }

def normalize_committee_name(full_name: str):
    """Виділяє ключову частину назви комітету для надійного порівняння."""
    if not isinstance(full_name, str): return ""
    keyword = "з питань"
    start_index = full_name.find(keyword)
    if start_index != -1:
        return full_name[start_index + len(keyword):].lower().strip()
    return full_name.lower().strip()

def get_faction_abbreviation(full_faction_name: str):
    if not isinstance(full_faction_name, str): return "Не вказано"
    for key, value in FACTION_MAP.items():
        if key.lower() in full_faction_name.lower(): return value
    return full_faction_name.replace("Член депутатської фракції політичної партії", "").strip()

def parse_deputy_page(deputy_url: str):
    """Парсить сторінку депутата, повертає комітети та фракцію."""
    try:
        if not deputy_url.startswith('http'):
            deputy_url = 'https://itd.rada.gov.ua' + deputy_url
        response = requests.get(deputy_url, headers=HEADERS, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'lxml')
        faction_span = soup.find('span', string=lambda t: 'ФРАКЦІЯ:' in t if t else False)
        full_faction = faction_span.text.replace('ФРАКЦІЯ:', '').strip() if faction_span else 'Позафракційні'
        faction = get_faction_abbreviation(full_faction)
        committees_p = soup.select_one('div.des_inform p')
        committees = committees_p.text.strip() if committees_p else 'Не вказано'
        return {"faction": faction, "committees": committees}
    except requests.exceptions.RequestException as e:
        print(f"    [!] Мережева помилка при парсингу {deputy_url}: {e}")
        return None
    except Exception:
        return {"faction": "Помилка парсингу", "committees": "Помилка парсингу"}

def get_initiator_url_from_bill_page(bill_url: str):
    """Заходить на сторінку законопроєкту і повертає URL першого ініціатора."""
    try:
        response = requests.get(bill_url, headers=HEADERS, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'lxml')
        initiators_div = soup.find('div', string=lambda t: "Ініціатор(и) законопроекту:" in t if t else False)
        if initiators_div:
            first_link = initiators_div.find_next_sibling('div').find('a')
            if first_link and first_link.has_attr('href'):
                return first_link['href']
        return None
    except Exception:
        return None

# --- ГОЛОВНА ЛОГІКА ОНОВЛЕННЯ ---
def main():
    print("--- Запуск скрипта оновлення даних про членство в комітетах ---")
    
    db_files = [f for f in os.listdir('.') if f.endswith('_database.json')]
    if not db_files:
        print("Не знайдено файлів баз даних для оновлення.")
        return

    print(f"Знайдено {len(db_files)} баз даних для обробки.")

    for db_file in db_files:
        print(f"\n--- Обробка бази: {db_file} ---")
        
        try:
            with open(db_file, 'r', encoding='utf-8') as f:
                database = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            print(f"    [!] Не вдалося прочитати {db_file}. Пропускаємо.")
            continue

        updated_count = 0
        for bill_data in database:
            bill_number = bill_data.get("number", "N/A")
            print(f"  > Перевірка ЗП {bill_number}...")

            initiator_url = get_initiator_url_from_bill_page(bill_data['url'])
            main_committee_name = bill_data.get('main_committee')

            if not initiator_url or not main_committee_name or main_committee_name == "Не вказано":
                print("      - Немає даних про ініціатора або комітет. Пропускаємо.")
                continue
            
            deputy_info = parse_deputy_page(initiator_url)
            if not deputy_info:
                print("      - Не вдалося отримати дані зі сторінки депутата. Пропускаємо.")
                continue
            
            normalized_main_committee = normalize_committee_name(main_committee_name)
            normalized_deputy_committee = normalize_committee_name(deputy_info['committees'])
            new_is_member = normalized_main_committee in normalized_deputy_committee
            
            if bill_data.get('is_initiator_in_main_committee') != new_is_member:
                print(f"      * ОНОВЛЕНО: {bill_number}. Стало: {new_is_member} (Було: {bill_data.get('is_initiator_in_main_committee')})")
                bill_data['is_initiator_in_main_committee'] = new_is_member
                updated_count += 1
            
            time.sleep(0.5)

        if updated_count > 0:
            print(f"    > Успішно оновлено {updated_count} записів. Зберігаємо файл {db_file}...")
            with open(db_file, 'w', encoding='utf-8') as f:
                json.dump(database, f, ensure_ascii=False, indent=4)
        else:
            print("    > Оновлень не було.")

    print("\n--- Оновлення всіх баз даних завершено! ---")

if __name__ == "__main__":
    main()
