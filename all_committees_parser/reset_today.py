import os
import json
from datetime import datetime, timezone, timedelta

# Встановлюємо точку відліку на початок сьогоднішнього дня (за UTC)
CUTOFF_DATE = (datetime.now(timezone.utc) - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

def main():
    print(f"--- Видалення всіх записів, доданих після {CUTOFF_DATE.strftime('%Y-%m-%d %H:%M:%S %Z')} ---")
    db_files = [f for f in os.listdir('.') if f.endswith('_database.json')]
    
    for db_file in db_files:
        try:
            with open(db_file, 'r', encoding='utf-8') as f:
                database = json.load(f)
            
            filtered_database = [
                bill for bill in database 
                if datetime.fromisoformat(bill['analysis_date']) < CUTOFF_DATE
            ]
            
            if len(database) != len(filtered_database):
                print(f"  > У файлі {db_file}: видалено {len(database) - len(filtered_database)} сьогоднішніх записів. Зберігаю...")
                with open(db_file, 'w', encoding='utf-8') as f:
                    json.dump(filtered_database, f, ensure_ascii=False, indent=4)
            else:
                print(f"  > У файлі {db_file} не було сьогоднішніх записів.")
        
        except Exception as e:
            print(f"    [!] Помилка обробки {db_file}: {e}")

if __name__ == "__main__":
    main()
