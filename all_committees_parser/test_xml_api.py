import requests
from bs4 import BeautifulSoup
from pprint import pprint

# --- КОНФІГУРАЦІЯ ---
API_URL_XML = "https://data.rada.gov.ua/ogd/mps/skl9/mps-data.xml"
SEARCH_NAME = "Гончаренко Олексій Олексійович"

def main():
    print("--- Тестування XML API з даними депутатів ---")
    
    print(f"[i] Завантажую дані з: {API_URL_XML}...")
    try:
        response = requests.get(API_URL_XML)
        response.raise_for_status()
        # Використовуємо 'xml' парсер від lxml
        soup = BeautifulSoup(response.content, "xml")
        print(f"[+] Успішно завантажено та розпарсено XML.")
    except Exception as e:
        print(f"[!!!] Не вдалося завантажити або розпарсити XML: {e}")
        return

    # --- НОВА, ПРАВИЛЬНА ЛОГІКА ПОШУКУ В XML ---
    found_deputy_xml = None
    all_mps = soup.find_all('mp')
    print(f"[i] Знайдено {len(all_mps)} записів про депутатів.")

    for mp in all_mps:
        # Складаємо повне ім'я з окремих тегів
        surname = mp.surname.text if mp.surname else ''
        firstname = mp.firstname.text if mp.firstname else ''
        patronymic = mp.patronymic.text if mp.patronymic else ''
        full_name = f"{surname} {firstname} {patronymic}".strip()
        
        if full_name == SEARCH_NAME:
            found_deputy_xml = mp
            break
            
    print("\n" + "="*50)
    print(f"РЕЗУЛЬТАТ ПОШУКУ ДЛЯ: '{SEARCH_NAME}'")
    print("="*50)
    
    if found_deputy_xml:
        faction = "Не знайдено"
        committee = "Не знайдено"
        committee_post = "Не знайдено"

        # Шукаємо посади всередині <post_frs>
        for post in found_deputy_xml.find_all('post_fr'):
            is_fr_tag = post.find('is_fr')
            if is_fr_tag and is_fr_tag.text == '1':
                faction_tag = post.find('association_name')
                if faction_tag:
                    faction = faction_tag.text
            
            type_tag = post.find('type')
            if type_tag and type_tag.text == '2':
                committee_tag = post.find('association_name')
                post_name_tag = post.find('post_name')
                if committee_tag:
                    committee = committee_tag.text
                if post_name_tag:
                    committee_post = post_name_tag.text

        extracted_data = {
            "full_name": SEARCH_NAME,
            "faction": faction,
            "committee": committee,
            "committee_post": committee_post
        }
        pprint(extracted_data)
    else:
        print("!!! Депутата не знайдено у списку.")
        
    print("="*50)

if __name__ == "__main__":
    main()

