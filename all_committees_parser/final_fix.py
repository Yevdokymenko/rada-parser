import requests
from bs4 import BeautifulSoup
import os, json, re
from pprint import pprint

# --- КОНФІГУРАЦІЯ І ФУНКЦІЇ ---
HEADERS = { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36' }
FACTION_MAP = { "слуга народу": "СН", "європейська солідарність": "ЄС", "батьківщина": "Батьківщина", "голос": "Голос", "довіра": "Довіра", "за майбутнє": "За майбутнє", "платформа за життя та мир": "ПЗЖМ", "відновлення україни": "Відновлення", "опозиційна платформа - за життя": "ОПЗЖ" }
deputies_cache = None

def normalize_committee_name(full_name: str):
    if not isinstance(full_name, str): return ""
    keyword = "з питань"
    start_index = full_name.find(keyword)
    if start_index != -1: return full_name[start_index + len(keyword):].lower().strip()
    return full_name.lower().strip()

def cache_all_deputies_from_file():
    global deputies_cache
    if deputies_cache is not None: return deputies_cache
    print("    [i] Читаю локальний файл deputies.html...")
    deputies_cache = {}
    try:
        with open('deputies.html', 'r', encoding='windows-1251') as f:
            soup = BeautifulSoup(f, 'lxml')
        deputy_items = soup.find_all('li')
        for item in deputy_items:
            link_tag = item.select_one('p.title > a');
            if not link_tag: continue
            full_name = ' '.join(link_tag.text.split()); surname = full_name.split()[0].lower() if full_name else ""
            if not surname: continue
            faction = "Позафракційний"; committee = ""
            dts = item.find_all('dt')
            for dt in dts:
                dd = dt.find_next_sibling('dd')
                if not dd: continue
                dt_text = dt.text.lower(); dd_text = dd.text.lower()
                if 'фракція' in dt_text:
                    for key, value in FACTION_MAP.items():
                        if key in dd_text: faction = value; break
                if 'посада' in dt_text and 'комітет' in dd_text:
                    committee_match = re.search(r'комітет.+з питань\s+(.*)', dd_text)
                    if committee_match: committee = committee_match.group(1).strip()
            if surname not in deputies_cache: deputies_cache[surname] = []
            deputies_cache[surname].append({"full_name": full_name, "faction": faction, "committee": committee})
    except Exception as e: print(f"    [!!!] Помилка кешування: {e}")
    print(f"    > Закешовано {len(deputies_cache)} прізвищ.")
    return deputies_cache

def main():
    print("--- Запуск фінального виправлення даних ---")
    cache_all_deputies_from_file()
    db_files = [f for f in os.listdir('.') if f.endswith('_database.json')]

    for db_file in db_files:
        print(f"\n--- Обробка: {db_file} ---")
        database = []; needs_saving = False
        try:
            with open(db_file, 'r', encoding='utf-8') as f: database = json.load(f)
        except Exception as e: print(f"    [!] Помилка читання файлу: {e}"); continue
        
        for bill_data in database:
            initiator_surname = bill_data.get('initiator', '').lower().split()[0]
            deputy_matches = deputies_cache.get(initiator_surname)
            if deputy_matches and len(deputy_matches) == 1:
                deputy_data = deputy_matches[0]
                # Перевіряємо, чи потрібно оновлювати
                if bill_data.get('initiator_faction') != deputy_data['faction']:
                    print(f"  > Виправляю ЗП #{bill_data.get('number')}, ініціатор: {deputy_data['full_name']}")
                    bill_data['initiator_faction'] = deputy_data['faction']
                    normalized_main = normalize_committee_name(bill_data.get('main_committee', ''))
                    bill_data['is_initiator_in_main_committee'] = normalized_main in deputy_data['committee']
                    needs_saving = True
        
        if needs_saving:
            print(f"    > Зберігаю виправлення в {db_file}...")
            with open(db_file, 'w', encoding='utf-8') as f: json.dump(database, f, ensure_ascii=False, indent=4)
        else:
            print("    > Виправлень не потребує.")

    print("\n--- Виправлення завершено! ---")

if __name__ == "__main__":
    main()
