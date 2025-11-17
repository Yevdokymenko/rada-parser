import requests
from bs4 import BeautifulSoup
import os, re
from pprint import pprint

# --- КОНФІГУРАЦІЯ ТА ГЛОБАЛЬНІ ЗМІННІ ---
TEST_BILL_URL = 'https://itd.rada.gov.ua/billinfo/Bills/Card/43973'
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
    """Читає локальний файл і парсить його. Це найнадійніший спосіб."""
    global deputies_cache
    if deputies_cache is not None: return deputies_cache
    
    print("    [i] Читаю локальний файл deputies.html...")
    deputies_cache = {}
    try:
        with open('deputies.html', 'r', encoding='windows-1251') as f:
            soup = BeautifulSoup(f, 'lxml')
        
        deputy_items = soup.find_all('li')
        for item in deputy_items:
            link_tag = item.select_one('p.title > a')
            if not link_tag: continue
            
            full_name = ' '.join(link_tag.text.split())
            surname = full_name.split()[0].lower() if full_name else ""
            if not surname: continue

            faction = "Позафракційний"
            committee = ""
            
            dts = item.find_all('dt')
            for dt in dts:
                dd = dt.find_next_sibling('dd')
                if not dd: continue
                
                dt_text = dt.text.lower()
                dd_text = dd.text.lower()

                if 'фракція' in dt_text:
                    for key, value in FACTION_MAP.items():
                        if key in dd_text:
                            faction = value; break
                
                if 'посада' in dt_text and 'комітет' in dd_text:
                    committee_match = re.search(r'комітет.+з питань\s+(.*)', dd_text)
                    if committee_match:
                        committee = committee_match.group(1).strip()
            
            # Додаємо запис у кеш. Ключ - прізвище.
            if surname not in deputies_cache: deputies_cache[surname] = []
            deputies_cache[surname].append({"full_name": full_name, "faction": faction, "committee": committee})

    except Exception as e:
        print(f"    [!!!] Критична помилка при кешуванні з файлу: {e}")
    
    print(f"    > Закешовано {len(deputies_cache)} унікальних прізвищ.")
    return deputies_cache

def main():
    print(f"--- Тестування логіки для ЗП: {TEST_BILL_URL} ---")
    
    # 1. Створюємо кеш з локального файлу
    cache_all_deputies_from_file()
    
    # 2. Отримуємо сторінку законопроєкту
    response = requests.get(TEST_BILL_URL, headers=HEADERS)
    soup = BeautifulSoup(response.text, 'lxml')
    
    bill_data = {}

    # 3. Імітуємо логіку з process_single_bill
    main_committee_div = soup.find('div', string=lambda t: t and "Головний комітет:" in t)
    if main_committee_div:
         bill_data['main_committee'] = main_committee_div.find_next_sibling('div').text.strip().split(' ', 2)[-1]
    
    initiators_div = soup.find('div', string=lambda t: t and "Ініціатор(и) законопроекту:" in t)
    if initiators_div:
        container = initiators_div.find_next_sibling('div')
        raw_name = ' '.join(container.text.split())
        bill_data['initiator'] = raw_name
        
        initiator_surname = raw_name.split()[0].lower()
        deputy_matches = deputies_cache.get(initiator_surname)
        
        if deputy_matches:
            # Беремо перший збіг (для простоти тесту)
            deputy_data = deputy_matches[0]
            bill_data['initiator_faction'] = deputy_data['faction']
            normalized_main = normalize_committee_name(bill_data.get('main_committee', ''))
            bill_data['is_initiator_in_main_committee'] = normalized_main in deputy_data['committee']
        else:
            bill_data['initiator_faction'] = "N/A"
            bill_data['is_initiator_in_main_committee'] = False
    
    # 4. Виводимо результат
    print("\n" + "="*50)
    print("РЕЗУЛЬТАТ АНАЛІЗУ ІНІЦІАТОРА")
    print("="*50)
    pprint({
        "initiator": bill_data.get('initiator'),
        "initiator_faction": bill_data.get('initiator_faction'),
        "is_initiator_in_main_committee": bill_data.get('is_initiator_in_main_committee')
    })
    print("="*50)

if __name__ == "__main__":
    main()
