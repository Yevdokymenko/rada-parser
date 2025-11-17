import sqlite3
import os
import json
from datetime import datetime, timedelta
import requests

# --- КОНФІГУРАЦІЯ З АБСОЛЮТНИМИ ШЛЯХАМИ ---
BASE_PATH = '/home/signaladmin/rada_parser'
BOT_DB_NAME = os.path.join(BASE_PATH, 'central_bot/bot_database.db')
PARSERS_DB_PATH = os.path.join(BASE_PATH, 'all_committees_parser/')
BOT_TOKEN = "8272574521:AAHFMQ5jW6rtiLk2Guek9PBsDjYpjEYF2w8"
ADMIN_TELEGRAM_ID = 139847532

COMMITTEES = {
    'agrar': 'Аграрний', 'anticorruption': 'Антикорупційний', 'budget': 'Бюджетний',
    'humanitarian': 'Гуманітарний', 'ecological': 'Екологічний', 'economic_dev': 'Економічного розвитку',
    'energy': 'Енергетики', 'health': 'Здоров\'я нації', 'foreign_policy': 'Зовнішньої політики',
    'eu_integration': 'Євроінтеграції', 'youth_sport': 'Молоді і спорту', 'national_security': 'Нацбезпеки та оборони',
    'state_building': 'Держ. влади', 'education': 'Освіти та науки',
    'human_rights': 'Прав людини', 'legal_policy': 'Правової політики', 'law_enforcement': 'Правоохоронний',
    'rules': 'Регламентний', 'freedom_speech': 'Свободи слова', 'social_policy': 'Соціальної політики',
    'transport': 'Транспорту', 'finance': 'Фінансів та податків', 'digital_transformation': 'Цифрової трансформації'
}

def get_subscriber_stats():
    report_lines = ["📊 **Статистика по підписниках**\n"]
    if not os.path.exists(BOT_DB_NAME):
        return "Помилка: Файл бази даних бота не знайдено."
    try:
        conn = sqlite3.connect(BOT_DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(DISTINCT user_id) FROM users")
        total_users = cursor.fetchone()[0]
        report_lines.append(f"👨‍👩‍👧‍👦 Загальна кількість користувачів: **{total_users}**\n")
        committee_stats = {}
        for committee_id, committee_name in COMMITTEES.items():
            cursor.execute("SELECT COUNT(user_id) FROM subscriptions WHERE committee_id = ?", (committee_id,))
            count = cursor.fetchone()[0]
            committee_stats[committee_name] = count
        conn.close()
        sorted_stats = sorted(committee_stats.items(), key=lambda item: item[1], reverse=True)
        report_lines.append("📈 **Підписки по комітетах:**")
        for name, count in sorted_stats:
            if count > 0: report_lines.append(f"  - {name}: {count}")
        return '\n'.join(report_lines)
    except Exception as e:
        return f"Помилка при роботі з базою даних бота: {e}"

def get_new_bills_stats():
    report_lines = ["\n\n📑 **Статистика по законопроєктах (за останні 7 днів)**\n"]
    seven_days_ago = datetime.now() - timedelta(days=7)
    total_new_bills = 0
    per_committee_stats = {name: 0 for name in COMMITTEES.values()}
    db_files = [f for f in os.listdir(PARSERS_DB_PATH) if f.endswith('_database.json')]
    for db_file in db_files:
        db_path = os.path.join(PARSERS_DB_PATH, db_file)
        try:
            with open(db_path, 'r', encoding='utf-8') as f: bills = json.load(f)
            for bill in bills:
                analysis_date_str = bill.get("analysis_date")
                if not analysis_date_str: continue
                analysis_date = datetime.fromisoformat(analysis_date_str.replace('Z', '+00:00'))
                if analysis_date.replace(tzinfo=None) >= seven_days_ago:
                    total_new_bills += 1
                    committee_name_full = bill.get("main_committee", "")
                    for key, value in COMMITTEES.items():
                        if value in committee_name_full:
                             per_committee_stats[value] += 1
                             break
        except Exception as e: print(f"Помилка при обробці файлу {db_file}: {e}")
    report_lines.append(f"✅ Всього нових законопроєктів за тиждень: **{total_new_bills}**\n")
    report_lines.append("📊 **Розподіл по комітетах:**")
    sorted_stats = sorted(per_committee_stats.items(), key=lambda item: item[1], reverse=True)
    for name, count in sorted_stats:
        if count > 0: report_lines.append(f"  - {name}: {count}")
    return '\n'.join(report_lines)

def send_report_to_admin(report_text: str):
    print("Відправка звіту адміністратору...")
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {'chat_id': ADMIN_TELEGRAM_ID, 'text': report_text, 'parse_mode': 'Markdown'}
    try:
        response = requests.post(url, json=payload, timeout=10)
        if response.json().get("ok"): print("Звіт успішно надіслано!")
        else: print(f"Помилка відправки звіту: {response.text}")
    except Exception as e: print(f"Критична помилка під час відправки звіту: {e}")

if __name__ == "__main__":
    print(f"--- Генерація щотижневого звіту станом на {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ---")
    if ADMIN_TELEGRAM_ID == 123456789:
        print("\n!!! ПОМИЛКА: Будь ласка, вкажіть ваш особистий Telegram ID.\n")
    else:
        stats_subscribers = get_subscriber_stats()
        stats_bills = get_new_bills_stats()
        full_report = f"🗓️ **Щотижневий звіт \"Регуляторний Сигнал\"**\n\n{stats_subscribers}{stats_bills}"
        send_report_to_admin(full_report)
        print("\n" + full_report)
    print("\n--- Завершено. ---")
