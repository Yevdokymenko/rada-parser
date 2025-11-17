import requests
import json
from pprint import pprint

# --- КОНФІГУРАЦІЯ ---
API_URL = "https://data.rada.gov.ua/ogd/mps/skl9/mps-data.json"
SEARCH_NAME_SURNAME = "Гончаренко"
SEARCH_NAME_FIRSTNAME = "Олексій"

def main():
    print("--- Тестування API з даними депутатів (v3 - фінальна) ---")
    
    print(f"[i] Завантажую дані з: {API_URL}...")
    try:
        response = requests.get(API_URL)
        response.raise_for_status()
        api_data = response.json()
        deputies_list = api_data.get('mps')
        if not deputies_list:
            print("[!!!] Не вдалося знайти список 'mps' всередині JSON.")
            return
        print(f"[+] Успішно знайдено список з {len(deputies_list)} депутатів.")
    except Exception as e:
        print(f"[!!!] Не вдалося завантажити або розпарсити JSON: {e}")
        return

    # --- НОВА, ПРАВИЛЬНА ЛОГІКА ПОШУКУ ---
    found_deputy = None
    for deputy in deputies_list:
        if (deputy.get('surname') == SEARCH_NAME_SURNAME and 
            deputy.get('firstname') == SEARCH_NAME_FIRSTNAME):
            found_deputy = deputy
            break
            
    print("\n" + "="*50)
    print(f"РЕЗУЛЬТАТ ПОШУКУ ДЛЯ: '{SEARCH_NAME_FIRSTNAME} {SEARCH_NAME_SURNAME}'")
    print("="*50)
    
    if found_deputy:
        # --- НОВА, ПРАВИЛЬНА ЛОГІКА ВИТЯГАННЯ ДАНИХ ---
        full_name = f"{found_deputy.get('surname')} {found_deputy.get('firstname')} {found_deputy.get('patronymic')}"
        faction = "Не знайдено"
        committee = "Не знайдено"
        committee_post = "Не знайдено"

        posts = found_deputy.get('post_frs', [])
        for post in posts:
            # Шукаємо фракцію
            if post.get('is_fr') == 1:
                faction = post.get('association_name', 'Не вказано')
            # Шукаємо комітет
            if post.get('is_fr') == 0 and post.get('type') == 2:
                committee = post.get('association_name', 'Не вказано')
                committee_post = post.get('post_name', 'Не вказано')

        extracted_data = {
            "full_name": full_name,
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
