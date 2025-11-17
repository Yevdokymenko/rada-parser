import requests
from bs4 import BeautifulSoup
import os
import json
import time
import re

# --- КОНФІГУРАЦІЯ ТА ДОПОМІЖНІ ФУНКЦІЇ ---
HEADERS = { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36' }
BASE_URL_PEOPLE = 'https://people.rada.gov.ua'
KABMIN_URL = 'https://www.kmu.gov.ua/uryad-ta-organi-vladi/team'
FACTION_MAP = { "СЛУГА НАРОДУ": "СН", "ЄВРОПЕЙСЬКА СОЛІДАРНІСТЬ": "ЄС", "Батьківщина": "Батьківщина", "ГОЛОС": "Голос", "ДОВІРА": "Довіра", "За майбутнє": "За майбутнє", "Платформа за життя та мир": "ПЗЖМ", "Відновлення України": "Відновлення", "ОПОЗИЦІЙНА ПЛАТФОРМА - ЗА ЖИТТЯ": "ОПЗЖ", "Позафракційні": "Позафракційний" }
prime_minister_cache = None
committee_members_cache = {}
committee_head_cache = {}

SN_DEPUTIES_SURNAMES = {
    "аліксійчук", "ананченко", "арахамія", "арсенюк", "бабак", "бабій", "бакумов", 
    "бардіна", "безгін", "беленюк", "березін", "боблях", "богданець", "богуцька", 
    "божик", "божков", "бондар", "бондаренко", "борзова", "бородін", "брагар", 
    "бужанський", "булах", "бунін", "вагнєр", "василевська-смаглюк", "василів", 
    "васильєв", "васюк", "ватрас", "веніславський", "вінтоняк", "вірастюк", 
    "войцехівський", "володіна", "воронов", "гайду", "галайчук", "галушко", 
    "гевко", "герасименко", "герман", "герус", "гетманцев", "горбенко", "горенюк", 
    "горобець", "гривко", "гринчук", "гришина", "грищенко", "грищук", "гузенко", 
    "гурін", "дануца", "демченко", "дирдін", "діденко", "дмитрієва", "драбовський", 
    "дубнов", "дунда", "жмеренецький", "жупанин", "заблоцький", "забуранна", 
    "завітневич", "загоруйко", "задорожний", "задорожній", "заремський", 
    "заславський", "захарченко", "здебський", "зуб", "зуєв", "іванов", 
    "іонушас", "кабанов", "калаур", "кальченко", "камельчук", "каптєлов", 
    "касай", "качура", "кириченко", "кисилевський", "кицак", "кінзбурська", 
    "кісєль", "клочко", "коваль", "ковальов", "ковальчук", "козак", "козир", 
    "колебошин", "колєв", "колісник", "колюх", "копанчук", "копиленко", 
    "копитін", "короленко-усова", "корявченков", "кострійчук", "костюх", 
    "кравчук", "красов", "крейденко", "криворучкіна", "кривошеєв", "крячко", 
    "кузбит", "кузнєцов", "кузьміних", "культенко", "кунаєв", "куницький", 
    "лаба", "леонов", "лис", "литвиненко", "літвінов", "лічман", "локтіонова", 
    "любота", "ляшенко", "мазурашу", "мандзій", "маріковський", "марусяк", 
    "марченко", "марчук", "маслов", "матусевич", "медяник", "мезенцева-федоренко", 
    "мельник", "мельнік", "мережко", "мисягін", "михайлюк", "мовчан", "мокан", 
    "мотовиловець", "мошенець", "мулик", "мурдій", "нагаєвський", "нагорняк", 
    "нальотов", "наталуха", "негулевський", "неклюдов", "нестеренко", "нікітіна", 
    "новіков", "овчинникова", "одарченко", "остапенко", "павліш", "павловський", 
    "павлюк", "пасічний", "пашковський", "перебийніс", "петруняк", "пивоваров", 
    "підласа", "подгорна", "потураєв", "припутень", "прощук", "пуртова", 
    "пушкаренко", "радіна", "радуцький", "рєпіна", "рубльов", "руденко", 
    "савченко", "саладуха", "саламаха", "салійчук", "санченко", "северин", 
    "семінський", "скрипка", "сова", "соломчук", "стернійчук", "стефанчук", 
    "стріхарський", "струневич", "сушко", "тарарін", "тарасенко", "тарасов", 
    "тимофійчук", "тістик", "ткаченко", "третьякова", "устенко", "федієнко", 
    "фріс", "фролов", "халімон", "хоменко", "циба", "чернєв", "чернявський", 
    "чорний", "чорноморов", "швачко", "шинкаренко", "шипайло", "шол", "шпак", 
    "штепа", "шуляк", "юнаков", "юраш", "якименко", "яковлєва", "янченко", "яременко", "ясько"
}
deputies_cache = None
prime_minister_cache = None

def cache_all_deputies_by_alphabet():
    """Створює кеш депутатів, перебираючи сторінки алфавіту на people.rada.gov.ua."""
    global deputies_cache
    if deputies_cache is not None: return deputies_cache
    
    print("    [i] Вперше завантажую та кешую повний список депутатів (по літерах)...")
    deputies_cache = {}
    alphabet = "АБВГДЕЄЖЗИІКЛМНОПРСТУФХЦЧШЩЮЯ"
    base_url = "https://people.rada.gov.ua/body/mps/list/skl9/alpha/"

    for letter in alphabet:
        try:
            response = requests.get(base_url + letter, headers=HEADERS, timeout=15)
            if response.status_code != 200: continue
            
            soup = BeautifulSoup(response.text, 'lxml')
            for card in soup.find_all("li", class_="mp-card"):
                name_tag = card.select_one("h3.bold a")
                if not name_tag: continue

                full_name = ' '.join(name_tag.text.split())
                surname = full_name.split()[0].lower()
                profile_url = name_tag.get('href')
                
                faction_span = card.find("span", attrs={"data-fr": True})
                faction_id = faction_span['data-fr'] if faction_span else '0'
                faction_map_by_id = {'1': 'СН', '4': 'ЄС', '3': 'Батьківщина', '5': 'Голос', '8': 'За майбутнє', '7': 'Довіра', '9': 'ПЗЖМ', '10': 'Відновлення'}
                faction = faction_map_by_id.get(faction_id, "Позафракційний")

                if surname not in deputies_cache:
                    deputies_cache[surname] = {"full_name": full_name, "url": profile_url, "faction": faction}
        except Exception as e:
            print(f"    [!] Помилка при завантаженні депутатів на літеру '{letter}': {e}")
    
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
            pm_surname = pm_full_name.split()[-1]
            prime_minister_cache = (pm_surname, pm_full_name)
            return prime_minister_cache
    except Exception: pass
    prime_minister_cache = ("", "")
    return ("", "")

def normalize_committee_name(full_name: str):
    if not isinstance(full_name, str): return ""
    keyword = "з питань"; start_index = full_name.find(keyword)
    if start_index != -1: return full_name[start_index + len(keyword):].lower().strip()
    return full_name.lower().strip()

def parse_deputy_committee(deputy_url: str):
    try:
        if not deputy_url.startswith('http'):
            if deputy_url.startswith('/body'): deputy_url = BASE_URL_PEOPLE + deputy_url
        response = requests.get(deputy_url, headers=HEADERS, timeout=10); response.raise_for_status()
        soup = BeautifulSoup(response.text, 'lxml')
        committee_div = soup.find('div', class_='post', string=lambda t: t and 'Комітет:' in t)
        if committee_div:
            committee_link = committee_div.find('a')
            if committee_link: return committee_link.text.strip()
    except Exception: pass
    return "Не вказано"

def main():
    print("--- Запуск фінального виправлення даних ініціаторів (v12) ---")
    
    db_files = [f for f in os.listdir('.') if f.endswith('_database.json')]
    prime_minister_surname, prime_minister_full_name = get_current_prime_minister()
    cache_all_deputies_by_alphabet()

    for db_file in db_files:
        print(f"\n--- Перевірка бази: {db_file} ---")
        database = []; needs_saving = False
        try:
            with open(db_file, 'r', encoding='utf-8') as f: database = json.load(f)
        except Exception as e: print(f"    [!] Не вдалося прочитати {db_file}: {e}"); continue
        
        for bill_data in database:
            raw_name = bill_data.get('initiator', '').lower()
            initiator_surname = raw_name.split()[0]
            
            is_president = "президент" in raw_name or "зеленський" in raw_name
            is_pm = prime_minister_surname and prime_minister_surname.lower() in raw_name

            if is_president:
                if bill_data.get('initiator_faction') != "N/A":
                    print(f"  > Виправляю ЗП #{bill_data.get('number')}: ініціатор - Президент")
                    bill_data['initiator'] = "Президент України Володимир Зеленський"
                    bill_data['initiator_faction'] = "N/A"; bill_data['is_initiator_in_main_committee'] = False
                    needs_saving = True
                continue
            
            if is_pm:
                if bill_data.get('initiator_faction') != "N/A":
                    print(f"  > Виправляю ЗП #{bill_data.get('number')}: ініціатор - Прем'єр-міністр")
                    bill_data['initiator'] = f"Прем'єр-міністр України {prime_minister_full_name}"
                    bill_data['initiator_faction'] = "N/A"; bill_data['is_initiator_in_main_committee'] = False
                    needs_saving = True
                continue

            deputy_data = deputies_cache.get(initiator_surname)
            if deputy_data:
                if bill_data.get('initiator_faction') != deputy_data['faction']:
                    print(f"  > Виправляю ЗП #{bill_data.get('number')}, ініціатор: {deputy_data['full_name']}")
                    bill_data['initiator_faction'] = deputy_data['faction']
                    committee_from_profile = parse_deputy_committee(deputy_data['url'])
                    normalized_main = normalize_committee_name(bill_data.get('main_committee', ''))
                    normalized_deputy = normalize_committee_name(committee_from_profile)
                    bill_data['is_initiator_in_main_committee'] = normalized_main in normalized_deputy
                    needs_saving = True
                    time.sleep(0.5)

        if needs_saving:
            print(f"    > Зберігаємо оновлену базу {db_file}...")
            with open(db_file, 'w', encoding='utf-8') as f: json.dump(database, f, ensure_ascii=False, indent=4)
        else:
            print("    > В цій базі не було записів, що потребують виправлення.")
            
    print("\n--- Фінальне виправлення завершено! ---")

if __name__ == "__main__":
    main()
