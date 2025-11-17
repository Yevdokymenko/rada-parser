import os
import json
from datetime import datetime, timezone

# Встановлюємо дату, після якої всі записи будуть видалені
CUTOFF_DATE = datetime(2025, 10, 21, 0, 0, 0, tzinfo=timezone.utc)

def main():
    print(f"--- Видалення всіх записів, доданих після {CUTOFF_DATE.strftime('%Y-%m-%d')} ---")
    db_files = [f for f in os.listdir('.') if f.endswith('_database.json')]
    
    for db_file in db_files:
        try:
            with open(db_file, 'r', encoding='utf-8') as f:
                database = json.load(f)
            
            # Створюємо новий список, залишаючи тільки "старі" записи
            filtered_database = [
                bill for bill in database 
                if datetime.fromisoformat(bill['analysis_date']) < CUTOFF_DATE
            ]
            
            if len(database) != len(filtered_database):
                print(f"  > У файлі {db_file}: видалено {len(database) - len(filtered_database)} нових записів. Зберігаю...")
                with open(db_file, 'w', encoding='utf-8') as f:
                    json.dump(filtered_database, f, ensure_ascii=False, indent=4)
            else:
                print(f"  > У файлі {db_file} не було нових записів для видалення.")
        
        except Exception as e:
            print(f"    [!] Помилка обробки {db_file}: {e}")

if __name__ == "__main__":
    main()
