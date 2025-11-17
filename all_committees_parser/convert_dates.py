import os
import json
from datetime import datetime, timezone

# Шлях до папки з базами даних (поточна папка)
PARSERS_DB_PATH = '.'

def main():
    print("--- Запуск скрипта конвертації дат в базах даних ---")
    
    db_files = [f for f in os.listdir(PARSERS_DB_PATH) if f.endswith('_database.json')]
    
    if not db_files:
        print("Не знайдено файлів баз даних для конвертації.")
        return

    print(f"Знайдено {len(db_files)} баз даних для обробки.")

    total_converted = 0
    for db_file in db_files:
        db_path = os.path.join(PARSERS_DB_PATH, db_file)
        converted_in_file = 0
        
        try:
            with open(db_path, 'r', encoding='utf-8') as f:
                database = json.load(f)
            
            # Проходимо по кожному запису і конвертуємо дату
            for bill_data in database:
                analysis_date_str = bill_data.get("analysis_date")
                if not analysis_date_str or '+' in analysis_date_str: # Якщо дата вже "обізнана", пропускаємо
                    continue

                try:
                    # Читаємо "наївну" дату
                    naive_date = datetime.strptime(analysis_date_str, "%Y-%m-%d %H:%M:%S")
                    # Робимо її "обізнаною" в UTC
                    aware_date = naive_date.replace(tzinfo=timezone.utc)
                    # Конвертуємо в стандартний ISO формат
                    bill_data["analysis_date"] = aware_date.isoformat()
                    converted_in_file += 1
                except ValueError:
                    # Якщо формат дати якийсь інший, пропускаємо цей запис
                    continue

            # Якщо в файлі були зроблені зміни, зберігаємо його
            if converted_in_file > 0:
                print(f"  > Конвертовано {converted_in_file} дат у файлі {db_file}. Зберігаю...")
                with open(db_path, 'w', encoding='utf-8') as f:
                    json.dump(database, f, ensure_ascii=False, indent=4)
                total_converted += converted_in_file
            else:
                print(f"  > У файлі {db_file} всі дати вже в правильному форматі.")

        except Exception as e:
            print(f"    [!!!] Помилка при обробці файлу {db_file}: {e}")

    print(f"\n--- Конвертацію завершено. Всього оновлено {total_converted} записів. ---")

if __name__ == "__main__":
    main()
