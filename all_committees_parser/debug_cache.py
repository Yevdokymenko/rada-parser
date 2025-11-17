import requests
from bs4 import BeautifulSoup
import re
from pprint import pprint

# --- КОНФІГУРАЦІЯ ТА ФУНКЦІЇ ДЛЯ ТЕСТУ ---
HEADERS = { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36' }
OLD_DEPUTIES_LIST_URL = 'http://w1.c1.rada.gov.ua/pls/site2/p_deputat_list'
FACTION_MAP = { "слуга народу": "СН", "європейська солідарність": "ЄС", "батьківщина": "Батьківщина", "голос": "Голос", "довіра": "Довіра", "за майбутнє": "За майбутнє", "платформа за життя та мир": "ПЗЖМ", "відновлення україни": "Відновлення", "опозиційна платформа - за життя": "ОПЗЖ" }
deputies_cache = None

def cache_all_deputies():
    global deputies_cache
    if deputies_cache is not None: return deputies_cache
    
    print(f"[i] Роблю запит на: {OLD_DEPUTIES_LIST_URL}...")
    deputies_cache = {}
    try:
        response = requests.get(OLD_DEPUTIES_LIST_URL, headers=HEADERS, timeout=30)
        response.raise_for_status()
        # Зберігаємо отриманий HTML для аналізу
        with open("debug_deputies_page.html", "w", encoding="windows-1251") as f:
            f.write(response.text)
        print("[i] HTML-код сторінки збережено у файл debug_deputies_page.html")

        soup = BeautifulSoup(response.content, 'lxml', from_encoding='windows-1251')
        
        # Спроба №1: Найнадійніший селектор
        deputy_items = soup.select('div.information_block_ins ul.links li')
        
        # Спроба №2: Якщо перший не спрацював, шукаємо всі <li>
        if not deputy_items:
            print("[!] Селектор №1 не спрацював. Пробую знайти всі теги <li>.")
            deputy_items = soup.find_all('li')

        for item in deputy_items:
            link_tag = item.select_one('p.title a') # Шукаємо за структурою, яку ви надали
            if not link_tag:
                link_tag = item.find('a') # Запасний варіант
            if not link_tag: continue

            full_name = ' '.join(link_tag.text.split())
            surname = full_name.split()[0].lower() if full_name else ""
            if not surname: continue

            details_text = item.text.lower()
            faction = "Позафракційний"
            for key, value in FACTION_MAP.items():
                if key in details_text: faction = value; break
            
            committee_match = re.search(r'комітет з питань\s+(.*)', details_text)
            committee = committee_match.group(1).strip() if committee_match else ""

            if surname not in deputies_cache: deputies_cache[surname] = []
            deputies_cache[surname].append({"full_name": full_name, "faction": faction, "committee": committee})

    except Exception as e:
        print(f"[!!!] Критична помилка при кешуванні: {e}")
    
    print(f"> Закешовано {len(deputies_cache)} унікальних прізвищ.")
    return deputies_cache

def main():
    print("--- Діагностика функції кешування ---")
    cache = cache_all_deputies()
    
    test_surnames = ["гончаренко", "потураєв", "гетманцев", "шуляк"]
    
    for surname in test_surnames:
        result = cache.get(surname)
        print("\n" + "="*50)
        print(f"РЕЗУЛЬТАТ ПОШУКУ В КЕШІ ДЛЯ: '{surname.upper()}'")
        print("="*50)
        pprint(result)
        print("="*50)

if __name__ == "__main__":
    main()
