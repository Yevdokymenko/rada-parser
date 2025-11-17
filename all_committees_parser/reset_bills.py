import json
import os
from datetime import datetime, timezone

# --- НАЛАШТУВАННЯ ---
# Встановлюємо точку відліку: 11:00 за Києвом, 14 листопада 2025
# Київський час = UTC+2 (взимку). Отже, 11:00 KST = 09:00 UTC
CUTOFF_DATETIME_UTC = datetime(2025, 11, 14, 9, 0, 0, tzinfo=timezone.utc)

# Папка, де знаходяться всі бази даних
DATABASE_FOLDER = '.' # Крапка означає поточну папку

print(f"--- Початок відкату баз даних до {CUTOFF_DATETIME_UTC.isoformat()} ---")

# Знаходимо всі файли баз даних у папці
db_files = [f for f in os.listdir(DATABASE_FOLDER) if f.endswith('_database.json')]

if not db_files:
    print("[!!!] Не знайдено жодного файлу *_database.json у поточній папці.")

# Обробляємо кожен файл
for db_file in db_files:
    path = os.path.join(DATABASE_FOLDER, db_file)
    print(f"\n-> Перевірка файлу: {path}")
    
    try:
        with open(path, 'r', encoding='utf-8') as f:
            database = json.load(f)

        initial_count = len(database)
        
        # Фільтруємо базу: залишаємо тільки ті записи, що були зроблені ДО нашої точки відліку
        updated_database = []
        for record in database:
            analysis_date_str = record.get('analysis_date')
            if analysis_date_str:
                try:
                    # Перетворюємо рядок дати з файлу у об'єкт datetime
                    record_date = datetime.fromisoformat(analysis_date_str)
                    # Залишаємо запис, якщо він старіший за нашу точку відліку
                    if record_date < CUTOFF_DATETIME_UTC:
                        updated_database.append(record)
                except (ValueError, TypeError):
                    # Якщо дата в неправильному форматі, залишаємо запис про всяк випадок
                    updated_database.append(record)
            else:
                # Якщо у записі немає дати, залишаємо його
                updated_database.append(record)

        final_count = len(updated_database)
        removed_count = initial_count - final_count

        if removed_count > 0:
            # Перезаписуємо файл, якщо були зміни
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(updated_database, f, ensure_ascii=False, indent=4)
            print(f"   Успішно видалено {removed_count} нових записів, доданих після точки відліку.")
        else:
            print("   Нових записів для видалення не знайдено.")

    except Exception as e:
        print(f"   [!!!] Помилка при обробці файлу: {e}")

print("\n--- Відкат завершено ---")
