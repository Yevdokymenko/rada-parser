import requests
from bs4 import BeautifulSoup
import os, re
from pprint import pprint

# --- ТІЛЬКИ НЕОБХІДНІ КОНФІГИ ---
HEADERS = { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36' }
FACTION_MAP = { "слуга народу": "СН", "європейська солідарність": "ЄС", "батьківщина": "Батьківщина", "голос": "Голос", "довіра": "Довіра", "за майбутнє": "За майбутнє", "платформа за життя та мир": "ПЗЖМ", "відновлення україни": "Відновлення", "опозиційна платформа - за життя": "ОПЗЖ" }
deputies_cache = None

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
                dt_text = dt.text.lower(); dd_text = dd.text.lower()
                if 'фракція' in dt_text:
                    for key, value in FACTION_MAP.items():
                        if key in dd_text: faction = value; break
                if 'посада' in dt_text and 'комітет' in dd_text:
                    committee_match = re.search(r'комітет.+з питань\s+(.*)', dd_text)
                    if committee_match: committee = committee_match.group(1).strip()
            
            if surname not in deputies_cache: deputies_cache[surname] = []
            deputies_cache[surname].append({"full_name": full_name, "faction": faction, "committee": committee})
    except Exception as e:
        print(f"    [!!!] Критична помилка при кешуванні з файлу: {e}")
    
    print(f"    > Закешовано {len(deputies_cache)} унікальних прізвищ.")
    return deputies_cache

def main():
    print("--- Простий тест функції кешування ---")
    
    cache = cache_all_deputies_from_file()
    
    search_surname = "підласа"
    
    print(f"\nШукаю в кеші прізвище: '{search_surname}'")
    
    result = cache.get(search_surname)
    
    print("\n" + "="*50)
    print("РЕЗУЛЬТАТ ПОШУКУ В КЕШІ")
    print("="*50)
    pprint(result)
    print("="*50)

if __name__ == "__main__":
    main()
