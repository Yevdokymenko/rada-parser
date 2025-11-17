import sqlite3
import logging
import json
import os
import requests
from datetime import datetime, timedelta, timezone # <--- ОНОВІТЬ ЦЕЙ РЯДОК
import time # <--- ДОДАЙТЕ ЦЕЙ РЯДОК

# --- КОНФІГУРАЦІЯ ---
BASE_PATH = '/home/signaladmin/rada_parser' # <--- ДОДАЙТЕ ЦЕЙ РЯДОК
BOT_DB_NAME = 'bot_database.db'
PARSERS_DB_PATH = '../all_committees_parser/'
LAST_RUN_FILE = 'last_run.txt' # Файл для зберігання часу останнього запуску
BOT_TOKEN = "8272574521:AAHFMQ5jW6rtiLk2Guek9PBsDjYpjEYF2w8" # Токен центрального бота

# Створюємо "зворотний" словник для пошуку ID комітету за повною назвою
COMMITTEES_FULL_NAMES = {
    'Комітет Верховної Ради України з питань аграрної та земельної політики': 'agrar',
    'Комітет Верховної Ради України з питань антикорупційної політики': 'anticorruption',
    'Комітет Верховної Ради України з питань бюджету': 'budget',
    'Комітет Верховної Ради України з питань гуманітарної та інформаційної політики': 'humanitarian',
    'Комітет Верховної Ради України з питань екологічної політики та природокористування': 'ecological',
    'Комітет Верховної Ради України з питань економічного розвитку': 'economic_dev',
    'Комітет Верховної Ради України з питань енергетики та житлово-комунальних послуг': 'energy',
    'Комітет Верховної Ради України з питань здоров\'я нації, медичної допомоги та медичного страхування': 'health',
    'Комітет Верховної Ради України з питань зовнішньої політики та міжпарламентського співробітництва': 'foreign_policy',
    'Комітет Верховної Ради України з питань інтеграції України до Європейського Союзу': 'eu_integration',
    'Комітет Верховної Ради України з питань молоді і спорту': 'youth_sport',
    'Комітет Верховної Ради України з питань національної безпеки, оборони та розвідки': 'national_security',
    'Комітет Верховної Ради України з питань організації державної влади, місцевого самоврядування, регіонального розвитку та містобудування': 'state_building',
    'Комітет Верховної Ради України з питань освіти, науки та інновацій': 'education',
    'Комітет Верховної Ради України з питань прав людини, деокупації та реінтеграції тимчасово окупованих територій України, національних меншин і міжнаціональних відносин': 'human_rights',
    'Комітет Верховної Ради України з питань правової політики': 'legal_policy',
    'Комітет Верховної Ради України з питань правоохоронної діяльності': 'law_enforcement',
    'Комітет Верховної Ради України з питань Регламенту, депутатської етики та організації роботи Верховної Ради України': 'rules',
    'Комітет Верховної Ради України з питань свободи слова': 'freedom_speech',
    'Комітет Верховної Ради України з питань соціальної політики та захисту прав ветеранів': 'social_policy',
    'Комітет Верховної Ради України з питань транспорту та інфраструктури': 'transport',
    'Комітет Верховної Ради України з питань фінансів, податкової та митної політики': 'finance',
    'Комітет Верховної Ради України з питань цифрової трансформації': 'digital_transformation'
}

# Налаштовуємо логування у файл в тій же папці
log_file_path = os.path.join(BASE_PATH, 'central_bot/notifier.log')
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file_path),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def get_last_run_time():
    if not os.path.exists(LAST_RUN_FILE):
        logger.warning(f"Файл {LAST_RUN_FILE} не знайдено. Встановлюю точку відліку на поточний час.")
        start_time = datetime.now(timezone.utc)
        set_last_run_time(start_time)
        return start_time
    try:
        with open(LAST_RUN_FILE, 'r') as f:
            return datetime.fromisoformat(f.read().strip())
    except (ValueError, IOError) as e:
        logger.error(f"Помилка читання {LAST_RUN_FILE}: {e}. Встановлюю точку відліку на поточний час.")
        return datetime.now(timezone.utc)

def set_last_run_time(run_time):
    try:
        with open(LAST_RUN_FILE, 'w') as f:
            f.write(run_time.isoformat())
        logger.info(f"Час останнього запуску успішно оновлено на {run_time.isoformat()}")
    except IOError as e:
        logger.critical(f"!!! КРИТИЧНА ПОМИЛКА: Не вдалося записати новий час у {LAST_RUN_FILE}: {e} !!!")

def format_bill_message(bill_data: dict) -> str:
    doc_type = "Новий проєкт постанови" if "постанови" in bill_data.get('title', '').lower() else "Новий законопроєкт"
    committee_name = bill_data.get('main_committee', '').replace("Комітет Верховної Ради України ", "")
    
    is_member_text = "є членом" if bill_data.get('is_initiator_in_main_committee') else "не є членом"
    initiator_faction_text = bill_data.get('initiator_faction', 'N/A')
    
    if initiator_faction_text == 'N/A':
        initiator_line = f"<b>Ініціатор:</b> {bill_data.get('initiator', 'Не вказано')}"
    else:
        initiator_name = bill_data.get('initiator', 'Не вказано').replace(" та ін.", "").strip()
        initiator_details = f"<i>({initiator_faction_text}, {is_member_text} профільного комітету)</i>"
        initiator_line = f"<b>Ініціатор:</b> {initiator_name} {initiator_details}"
        if " та ін." in bill_data.get('initiator', ''):
            initiator_line += " та ін."
    
    summary = bill_data.get('summary', 'Саммарі відсутнє.')
    summary_block = "" if "не знайдено" in summary.lower() or "не вдалося" in summary.lower() or len(summary) < 20 else f"<blockquote expandable>{summary}</blockquote>"

    return (
        f"📄 <b>{doc_type}! (Персональне сповіщення)</b>\n\n"
        f"<b>Комітет ВРУ:</b> {committee_name}\n\n" # <--- ЗМІНЕНО ТУТ
        f'<a href="{bill_data.get("url", "")}"><b>{bill_data.get("title", "")} ({bill_data.get("number", "")} від {bill_data.get("registration_date", "")})</b></a>\n\n'
        f"{initiator_line}\n\n{summary_block}\n\n<i>ℹ️ Сформовано ШІ без перевірки людиною.</i>"
    )

def get_subscribers_for_committee(committee_id: str):
    try:
        conn = sqlite3.connect(BOT_DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM subscriptions WHERE committee_id = ?", (committee_id,))
        user_ids = [row[0] for row in cursor.fetchall()]
        conn.close()
        return user_ids
    except Exception as e:
        logger.error(f"Помилка отримання підписників для {committee_id}: {e}")
        return []

def send_message_to_user(user_id: int, message: str):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {'chat_id': user_id, 'text': message, 'parse_mode': 'HTML', 'disable_web_page_preview': True}
    try:
        response = requests.post(url, json=payload, timeout=10)
        if not response.json().get("ok"):
            logger.warning(f"Не вдалося надіслати повідомлення користувачу {user_id}: {response.text}")
    except Exception as e:
        logger.error(f"Критична помилка при відправці користувачу {user_id}: {e}")

def main():
    logger.info("--- Запуск Сповіщувача (Notifier) ---")
    start_time = get_last_run_time()
    current_time = datetime.now(timezone.utc)
    
    if start_time > current_time:
        logger.warning(f"Час у last_run.txt ({start_time}) з майбутнього. Скидаю на поточний час.")
        start_time = current_time

    logger.info(f"Перевіряю нові законопроєкти, додані між {start_time.isoformat()} та {current_time.isoformat()}")
    
    new_bills = []
    db_files = [f for f in os.listdir(PARSERS_DB_PATH) if f.endswith('_database.json')]

    for db_file in db_files:
        db_path = os.path.join(PARSERS_DB_PATH, db_file)
        try:
            with open(db_path, 'r', encoding='utf-8') as f: bills = json.load(f)
            for bill in bills:
                analysis_date_str = bill.get("analysis_date")
                if not analysis_date_str: continue
                analysis_date = datetime.fromisoformat(analysis_date_str)
                if start_time < analysis_date <= current_time:
                    new_bills.append(bill)
        except Exception as e:
            logger.error(f"Не вдалося обробити файл {db_file}: {e}")

    if not new_bills:
        logger.info("Нових законопроєктів для розсилки не знайдено.")
        set_last_run_time(current_time)
        logger.info("--- Роботу Сповіщувача завершено ---")
        return

    logger.info(f"Знайдено {len(new_bills)} нових законопроєктів для розсилки.")
    
    notifications_to_send = {}
    for bill in new_bills:
        full_committee_name = bill.get("main_committee")
        committee_id = COMMITTEES_FULL_NAMES.get(full_committee_name)
        if not committee_id:
            logger.warning(f"Не вдалося знайти ID для комітету: '{full_committee_name}'")
            continue
        subscribers = get_subscribers_for_committee(committee_id)
        if not subscribers: continue
        message = format_bill_message(bill)
        for user_id in subscribers:
            if user_id not in notifications_to_send: notifications_to_send[user_id] = []
            notifications_to_send[user_id].append(message)

    logger.info(f"Підготовлено розсилку для {len(notifications_to_send)} користувачів.")
    
    for user_id, messages in notifications_to_send.items():
        logger.info(f"Надсилаю {len(messages)} повідомлень користувачу {user_id}...")
        for msg in messages:
            send_message_to_user(user_id, msg)
            time.sleep(1)

    set_last_run_time(current_time)
    logger.info("--- Роботу Сповіщувача завершено ---")

if __name__ == "__main__":
    main()
