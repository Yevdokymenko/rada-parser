import sqlite3
import logging
import json
import os
from datetime import datetime
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters, CallbackQueryHandler, ConversationHandler

# --- КОНФІГУРАЦІЯ ---
BOT_TOKEN = "8272574521:AAHFMQ5jW6rtiLk2Guek9PBsDjYpjEYF2w8"
DB_NAME = 'bot_database.db'
PARSERS_DB_PATH = '../all_committees_parser/'

# Список комітетів (скорочена назва для ID і повна для відображення)
COMMITTEES = {
    'agrar': 'Аграрний',
    'anticorruption': 'Антикорупційний',
    'budget': 'Бюджетний',
    'humanitarian': 'Гуманітарний',
    'ecological': 'Екологічний',
    'economic_dev': 'Економічного розвитку',
    'energy': 'Енергетики',
    'health': 'Здоров\'я нації',
    'foreign_policy': 'Зовнішньої політики',
    'eu_integration': 'Євроінтеграції',
    'youth_sport': 'Молоді і спорту',
    'national_security': 'Нацбезпеки та оборони',
    'state_building': 'Держ. влади та місц. самоврядування',
    'education': 'Освіти та науки',
    'human_rights': 'Прав людини та реінтеграції',
    'legal_policy': 'Правової політики',
    'law_enforcement': 'Правоохоронний',
    'rules': 'Регламентний',
    'freedom_speech': 'Свободи слова',
    'social_policy': 'Соціальної політики',
    'transport': 'Транспорту',
    'finance': 'Фінансів та податків',
    'digital_transformation': 'Цифрової трансформації'
}

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# Стани для діалогу пошуку
SEARCH_STATE = 1

# --- БЛОК РОБОТИ З БАЗАМИ ДАНИХ (Бот + Парсери) ---
def db_setup():
    conn = sqlite3.connect(DB_NAME); cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, last_name TEXT, date_joined TEXT)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS subscriptions (subscription_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, committee_id TEXT, FOREIGN KEY (user_id) REFERENCES users (user_id))''')
    conn.commit(); conn.close()

def format_bill_message(bill_data: dict) -> str:
    """Форматує дані законопроєкту в HTML-повідомлення для Telegram (фінальна версія)."""
    
    # Визначаємо тип документа
    doc_type = "Новий проєкт постанови" if "постанови" in bill_data.get('title', '').lower() else "Новий законопроєкт"
    # Очищуємо назву комітету від дублювання
    committee_name = bill_data.get('main_committee', '').replace("Комітет Верховної Ради України ", "")

    is_member_text = "є членом" if bill_data.get('is_initiator_in_main_committee') else "не є членом"
    initiator_faction_text = bill_data.get('initiator_faction', 'N/A')
    
    # Не показуємо деталі для не-депутатів або якщо даних немає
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

    # Формуємо фінальний текст
    message_text = (
        f"📄 <b>{doc_type} на розгляді Комітету ВРУ {committee_name}</b>\n\n"
        f'<a href="{bill_data.get("url", "")}"><b>{bill_data.get("title", "")} ({bill_data.get("number", "")} від {bill_data.get("registration_date", "")})</b></a>\n\n'
        f"{initiator_line}\n\n"
        f"{summary_block}\n\n"
        f"<i>ℹ️ Сформовано ШІ без перевірки людиною.</i>"
    )
    return message_text

async def send_latest_bills(user_id: int, committee_ids: list, context: ContextTypes.DEFAULT_TYPE):
    all_bills = []
    for cid in committee_ids:
        db_path = os.path.join(PARSERS_DB_PATH, f"{cid}_database.json")
        try:
            with open(db_path, 'r', encoding='utf-8') as f:
                all_bills.extend(json.load(f))
        except (FileNotFoundError, json.JSONDecodeError):
            continue
    
    if not all_bills:
        await context.bot.send_message(chat_id=user_id, text="На жаль, у базі поки що немає оброблених законопроєктів за вашими підписками.")
        return

    sorted_bills = sorted(all_bills, key=lambda x: datetime.strptime(x.get('registration_date', '01.01.1970'), "%d.%m.%Y"), reverse=True)
    
    for bill in sorted_bills[:3]:
        message_text = format_bill_message(bill)
        await context.bot.send_message(chat_id=user_id, text=message_text, parse_mode='HTML', disable_web_page_preview=True)

# --- НОВА ФУНКЦІЯ ПОШУКУ ---
async def search_bill_by_number(number: str, chat_id: int, context: ContextTypes.DEFAULT_TYPE):
    """Шукає законопроєкт за номером по всіх базах даних."""
    logger.info(f"Пошук законопроєкту №{number} для користувача {chat_id}")
    search_number = f"№{number.strip()}"
    
    db_files = [f for f in os.listdir(PARSERS_DB_PATH) if f.endswith('_database.json')]
    
    for db_file in db_files:
        try:
            with open(os.path.join(PARSERS_DB_PATH, db_file), 'r', encoding='utf-8') as f:
                bills = json.load(f)
            
            for bill in bills:
                # Шукаємо точний збіг по номеру
                if bill.get('number') == search_number:
                    message_text = format_bill_message(bill)
                    await context.bot.send_message(chat_id=chat_id, text=message_text, parse_mode='HTML', disable_web_page_preview=True)
                    return True # Пошук успішний
        except Exception:
            continue # Просто переходимо до наступного файлу
    
    return False # Пошук неуспішний

        
# --- ОБРОБНИКИ КОМАНД ТА КНОПОК ---
def create_subscriptions_keyboard(user_id: int):
    conn = sqlite3.connect(DB_NAME); cursor = conn.cursor()
    cursor.execute("SELECT committee_id FROM subscriptions WHERE user_id = ?", (user_id,))
    user_subscriptions = {row[0] for row in cursor.fetchall()}; conn.close()
    keyboard = []
    committee_items = list(COMMITTEES.items())
    for i in range(0, len(committee_items), 2):
        row = []
        for committee_id, committee_name in committee_items[i:i+2]:
            text = f"✅ {committee_name}" if committee_id in user_subscriptions else committee_name
            row.append(InlineKeyboardButton(text, callback_data=f'sub_{committee_id}'))
        keyboard.append(row)
    keyboard.append([InlineKeyboardButton("💾 Зберегти підписки", callback_data='save_subscriptions')])
    return InlineKeyboardMarkup(keyboard)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.message.from_user
    conn = sqlite3.connect(DB_NAME); cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id, username, first_name, last_name, date_joined) VALUES (?, ?, ?, ?, ?)",
                   (user.id, user.username, user.first_name, user.last_name, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit(); conn.close()
    keyboard = [["⚙️ Мої підписки", "🔍 Знайти за номером"]]; reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    welcome_text = (f"Вітаю, {user.first_name}!\n\nЯ — бот **Регуляторний Сигнал**.\n\n"
                    "Скористайтесь кнопками нижче, щоб налаштувати підписки або знайти законопроєкт.")
    await update.message.reply_text(welcome_text, reply_markup=reply_markup, parse_mode='Markdown')

async def show_subscriptions_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.message.from_user.id
    reply_markup = create_subscriptions_keyboard(user_id)
    await update.message.reply_text('Натисніть на назви комітетів, щоб додати/видалити їх. Коли закінчите, натисніть "Зберегти".', reply_markup=reply_markup)

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    # --- НОВА ЛОГІКА ОБРОБКИ КНОПОК ---
    if query.data == 'save_subscriptions':
        conn = sqlite3.connect(DB_NAME); cursor = conn.cursor()
        cursor.execute("SELECT committee_id FROM subscriptions WHERE user_id = ?", (user_id,))
        user_subscriptions_ids = [row[0] for row in cursor.fetchall()]; conn.close()

        if not user_subscriptions_ids:
            await query.edit_message_text(text="Ви не обрали жодного комітету. Ваші підписки порожні.")
            return

        keyboard = [
            [InlineKeyboardButton("✅ Так, надіслати 3 останні", callback_data='send_latest_3')],
            [InlineKeyboardButton("❌ Ні, просто почати відстеження", callback_data='just_track')]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(
            text="Ваші підписки збережено! Бажаєте отримати 3 найсвіжіші законопроєкти з обраних вами комітетів?",
            reply_markup=reply_markup
        )
        return

    elif query.data == 'send_latest_3':
        await query.edit_message_text(text="Дякую! Готую для вас добірку...")
        conn = sqlite3.connect(DB_NAME); cursor = conn.cursor()
        cursor.execute("SELECT committee_id FROM subscriptions WHERE user_id = ?", (user_id,))
        user_subscriptions_ids = [row[0] for row in cursor.fetchall()]; conn.close()
        await send_latest_bills(user_id, user_subscriptions_ids, context)
        return
        
    elif query.data == 'just_track':
        await query.edit_message_text(
            text="Зрозуміло! Відтепер я ваш персональний помічник і буду повідомляти про нові законопроєкти у відповідних комітетах ВРУ."
        )
        return

    # --- Стара логіка оновлення галочок ---
    action, committee_id = query.data.split('_', 1)
    conn = sqlite3.connect(DB_NAME); cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM subscriptions WHERE user_id = ? AND committee_id = ?", (user_id, committee_id))
        if cursor.fetchone():
            cursor.execute("DELETE FROM subscriptions WHERE user_id = ? AND committee_id = ?", (user_id, committee_id))
        else:
            cursor.execute("INSERT INTO subscriptions (user_id, committee_id) VALUES (?, ?)", (user_id, committee_id))
        conn.commit()
        reply_markup = create_subscriptions_keyboard(user_id)
        await query.edit_message_reply_markup(reply_markup=reply_markup)
    finally:
        conn.close()

# --- НОВІ ОБРОБНИКИ ДЛЯ ДІАЛОГУ ПОШУКУ ---
async def find_bill_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Починає діалог пошуку, запитує номер."""
    await update.message.reply_text("Будь ласка, введіть номер законопроєкту (тільки цифри):")
    return SEARCH_STATE

async def find_bill_receive_number(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отримує номер від користувача і запускає пошук."""
    bill_number = update.message.text
    if not bill_number.isdigit():
        await update.message.reply_text("Це не схоже на номер. Будь ласка, введіть тільки цифри.")
        return SEARCH_STATE

    await update.message.reply_text(f"🔍 Шукаю інформацію по законопроєкту №{bill_number}...")
    
    found = await search_bill_by_number(bill_number, update.message.chat_id, context)
    
    if not found:
        await update.message.reply_text(
            f"На жаль, законопроєкт з номером {bill_number} не знайдено в нашій базі. "
            "Можливо, він ще не оброблений, вже прийнятий, або більше не знаходиться на розгляді в комітетах."
        )
    
    return ConversationHandler.END # Завершуємо діалог

async def cancel_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Дозволяє вийти з режиму пошуку."""
    await update.message.reply_text('Пошук скасовано.')
    return ConversationHandler.END


# --- ГОЛОВНА ФУНКЦІЯ ЗАПУСКУ ---
def main() -> None:
    db_setup()
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Створюємо діалоговий обробник для пошуку
    search_handler = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex('^🔍 Знайти за номером$'), find_bill_start)],
        states={
            SEARCH_STATE: [MessageHandler(filters.TEXT & ~filters.COMMAND, find_bill_receive_number)]
        },
        fallbacks=[CommandHandler('cancel', cancel_search)]
    )
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(MessageHandler(filters.Regex('^⚙️ Мої підписки$'), show_subscriptions_menu))
    application.add_handler(CallbackQueryHandler(button_callback))
    application.add_handler(search_handler) # Додаємо наш новий обробник
    
    logger.info("Запускаємо бота для презентації...")
    application.run_polling()

if __name__ == '__main__':
    main()
