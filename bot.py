import os
import re
import time
import html
import uuid
import telebot
from telebot import types
from telebot.apihelper import ApiTelegramException

BOT_TOKEN = os.getenv("BOT_TOKEN", "9297912955:AAGfh3yLbJFSoLhl2vFz11C2_2oGbvo4GHw")

# Имя файла со списком разрешённых Telegram ID (по одному ID на строку)
ALLOWED_USERS_FILE = "users.txt"
DENIED_MESSAGE_TEXT = "Оффер не будет рабоать без подписки!"

# =====================================================================
# НАСТРОЙКА ТЕКСТОВ (МЕНЯЙТЕ ПОД СЕБЯ)
# Доступные переменные:
#   {gift_link} — название подарка со скрытой ссылкой (напр. PlushPepe #123)
#   {gift_url}  — точная ссылка, которую ввёл пользователь
#   {amount}    — введённое число
#   {user}      — юзернейм без @
# Для премиум-эмодзи используйте: <tg-emoji emoji-id="ID_ЭМОДЗИ">⭐</tg-emoji>
# =====================================================================

START_MESSAGE_TEXT = "1"

FIRST_MESSAGE_TEXT = (
    "<b>Пользователь предлогает обмен {gift_link} за {amount} <tg-emoji emoji-id='5317007343072870734'>⭐</tg-emoji></b>\n\n"
    "<b>Вы получите: {amount} <tg-emoji emoji-id='5317007343072870734'>⭐</tg-emoji></b>\n"
    "<b>Вы отдадите: {gift_link}</b>\n\n"
    "Предложение действует <b>6ч 00м</b>.\n\n"
)

DECLINE_MESSAGE_TEXT = "Предложение на <b>{amount}</b> ⭐ было отклонено"

ACCEPT_MESSAGE_TEXT = (
    "<tg-emoji emoji-id='6032644646587338669'>🎁</tg-emoji><b> Вы успешно приняли обмен на {gift_link}</b>\n\n"
    "<i>Для завершения передайте его по кнопке ниже.</i> \n\n"
    "ВАЖНО:</b> если вас просят передать на личный профиль <b>- не передавайте.</b>"
)

ACCEPT_BUTTON_TEXT = "Передать"

# Настройка нижней кнопки и текста всплывающего окна с кнопкой "ОК"
# ВАЖНО: Всплывающее окно Telegram не поддерживает HTML-теги и вмещает до 200 символов
POPUP_BUTTON_TEXT = "Подробнее"
POPUP_WINDOW_TEXT = (
    "1. Нажмите на кнопку: Передать\n"
    "2. Выберите подарок для продажи\n"
    "3. Подтвердите передачу\n\n"
    "Готово! Сделка успешно прошла!"
)

# =====================================================================

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# Временное хранилище предложений в памяти: offer_id -> dict
OFFERS_STORE: dict[str, dict] = {}
MAX_OFFERS_IN_MEMORY = 5000


def save_offer(gift_url: str, amount: str, target_user: str) -> str:
    """Сохраняет параметры предложения и возвращает короткий ID для callback_data."""
    if len(OFFERS_STORE) >= MAX_OFFERS_IN_MEMORY:
        oldest_key = next(iter(OFFERS_STORE))
        OFFERS_STORE.pop(oldest_key, None)

    offer_id = uuid.uuid4().hex[:12]
    OFFERS_STORE[offer_id] = {
        "gift_url": gift_url,
        "amount": amount,
        "target_user": target_user,
        "created_at": time.time(),
    }
    return offer_id


def is_user_allowed(user_id: int | None) -> bool:
    """Проверяет, есть ли ID пользователя в файле users.txt."""
    if user_id is None:
        return False

    try:
        if not os.path.exists(ALLOWED_USERS_FILE):
            with open(ALLOWED_USERS_FILE, "w", encoding="utf-8"):
                pass
            return False

        with open(ALLOWED_USERS_FILE, "r", encoding="utf-8") as f:
            allowed_ids = {line.strip() for line in f if line.strip().isdigit()}

        return str(user_id) in allowed_ids
    except OSError as e:
        print(f"Ошибка чтения {ALLOWED_USERS_FILE}: {e}")
        return False


def is_valid_url(url: str) -> bool:
    """Проверяет, что ссылка начинается с http:// или https://."""
    return bool(re.match(r"^https?://[^\s<>\"']+$", url, re.IGNORECASE))


def sanitize_username(raw_user: str) -> str:
    """Оставляет только допустимые символы юзернейма Telegram."""
    cleaned = raw_user.strip().lstrip("@")
    return re.sub(r"[^A-Za-z0-9_]", "", cleaned)


def get_gift_title(url: str) -> str:
    """
    Берёт последнюю часть ссылки после '/' и превращает 'PlushPepe-123' в 'PlushPepe #123'.
    Саму ссылку никак не меняет.
    """
    last_part = url.rstrip("/").split("/")[-1]
    if "-" in last_part:
        name, num = last_part.rsplit("-", 1)
        return f"{name} #{num}"
    return last_part or "Подарок"


def build_gift_link_html(gift_url: str) -> str:
    """Формирует безопасную HTML-ссылку на подарок."""
    title = html.escape(get_gift_title(gift_url))
    safe_url = html.escape(gift_url, quote=True)
    if is_valid_url(gift_url):
        return f'<a href="{safe_url}">{title}</a>'
    return title


@bot.message_handler(commands=["start"])
def handle_start(message: types.Message):
    """Отвечает '1' на команду /start для разрешённых пользователей."""
    user_id = message.from_user.id if message.from_user else None
    if not is_user_allowed(user_id):
        bot.reply_to(message, DENIED_MESSAGE_TEXT)
        return

    bot.send_message(message.chat.id, START_MESSAGE_TEXT)


@bot.message_handler(func=lambda message: True)
def handle_private_messages(message: types.Message):
    """Если кто-то напишет боту в личные сообщения без доступа — отвечает отказом."""
    user_id = message.from_user.id if message.from_user else None
    if not is_user_allowed(user_id):
        bot.reply_to(message, DENIED_MESSAGE_TEXT)


@bot.inline_handler(func=lambda query: True)
def inline_gift_handler(inline_query: types.InlineQuery):
    user_id = inline_query.from_user.id if inline_query.from_user else None

    if not is_user_allowed(user_id):
        denied_result = types.InlineQueryResultArticle(
            id=f"denied_{uuid.uuid4().hex[:8]}",
            title=DENIED_MESSAGE_TEXT,
            input_message_content=types.InputTextMessageContent(
                message_text=DENIED_MESSAGE_TEXT
            ),
        )
        try:
            bot.answer_inline_query(inline_query.id, [denied_result], cache_time=5, is_personal=True)
        except ApiTelegramException as e:
            print(f"Ошибка inline (отказ): {e}")
        return

    parts = inline_query.query.strip().split()
    unique_id = f"gift_{uuid.uuid4().hex[:10]}"

    if len(parts) < 3:
        hint_result = types.InlineQueryResultArticle(
            id=unique_id,
            title="Введите: ссылка число @юзернейм",
            description="Пример: https://t.me/nft/PlushPepe-1 1000 @username",
            input_message_content=types.InputTextMessageContent(
                message_text="Укажите ссылку на подарок, сумму и юзернейм получателя."
            ),
        )
        try:
            bot.answer_inline_query(inline_query.id, [hint_result], cache_time=5, is_personal=True)
        except ApiTelegramException as e:
            print(f"Ошибка inline (подсказка): {e}")
        return

    gift_url = parts[0].strip()
    amount_raw = parts[1].strip()
    target_user = sanitize_username(parts[2])

    if not target_user:
        error_result = types.InlineQueryResultArticle(
            id=unique_id,
            title="Некорректный юзернейм",
            description="Укажите юзернейм в формате @username",
            input_message_content=types.InputTextMessageContent(
                message_text="Некорректный юзернейм получателя."
            ),
        )
        try:
            bot.answer_inline_query(inline_query.id, [error_result], cache_time=5, is_personal=True)
        except ApiTelegramException as e:
            print(f"Ошибка inline (юзернейм): {e}")
        return

    safe_amount = html.escape(amount_raw)
    gift_link = build_gift_link_html(gift_url)
    title_text = get_gift_title(gift_url)

    text = FIRST_MESSAGE_TEXT.format(
        gift_link=gift_link,
        gift_url=html.escape(gift_url, quote=True),
        amount=safe_amount,
        user=html.escape(target_user),
    )

    offer_id = save_offer(gift_url=gift_url, amount=amount_raw, target_user=target_user)

    keyboard = types.InlineKeyboardMarkup(row_width=2)
    btn_decline = types.InlineKeyboardButton(
        text="Отклонить",
        callback_data=f"no:{offer_id}",
    )
    btn_accept = types.InlineKeyboardButton(
        text="Принять",
        callback_data=f"ok:{offer_id}",
    )
    keyboard.add(btn_decline, btn_accept)

    preview = types.LinkPreviewOptions(show_above_text=True)

    result = types.InlineQueryResultArticle(
        id=unique_id,
        title=f"{title_text} — {amount_raw}",
        description=f"{gift_url} | @{target_user}",
        input_message_content=types.InputTextMessageContent(
            message_text=text,
            parse_mode="HTML",
            link_preview_options=preview,
        ),
        reply_markup=keyboard,
    )

    try:
        bot.answer_inline_query(inline_query.id, [result], cache_time=5, is_personal=True)
    except ApiTelegramException as e:
        print(f"Ошибка inline: {e}")


@bot.callback_query_handler(func=lambda call: bool(call.data and call.data.startswith("no:")))
def handle_decline(call: types.CallbackQuery):
    offer_id = call.data.split(":", 1)[1]
    offer = OFFERS_STORE.get(offer_id)

    if not offer:
        try:
            bot.answer_callback_query(call.id, "Предложение устарело", show_alert=False)
        except ApiTelegramException:
            pass
        return

    text = DECLINE_MESSAGE_TEXT.format(amount=html.escape(offer["amount"]))

    try:
        bot.edit_message_text(
            inline_message_id=call.inline_message_id,
            text=text,
            parse_mode="HTML",
            reply_markup=None,
            link_preview_options=types.LinkPreviewOptions(is_disabled=True),
        )
        bot.answer_callback_query(call.id, "Отклонено")
    except ApiTelegramException as e:
        print(f"Ошибка при отклонении: {e}")
        try:
            bot.answer_callback_query(call.id, "Не удалось обновить сообщение")
        except ApiTelegramException:
            pass


@bot.callback_query_handler(func=lambda call: bool(call.data and call.data.startswith("ok:")))
def handle_accept(call: types.CallbackQuery):
    offer_id = call.data.split(":", 1)[1]
    offer = OFFERS_STORE.get(offer_id)

    if not offer:
        try:
            bot.answer_callback_query(call.id, "Предложение устарело", show_alert=False)
        except ApiTelegramException:
            pass
        return

    gift_url = offer["gift_url"]
    target_user = offer["target_user"]
    gift_link = build_gift_link_html(gift_url)

    new_text = ACCEPT_MESSAGE_TEXT.format(
        gift_link=gift_link,
        user=html.escape(target_user),
    )

    profile_keyboard = types.InlineKeyboardMarkup(row_width=1)

    btn_profile = types.InlineKeyboardButton(
        text=ACCEPT_BUTTON_TEXT,
        url=f"https://t.me/{target_user}",
    )

    btn_popup = types.InlineKeyboardButton(
        text=POPUP_BUTTON_TEXT,
        callback_data="info_popup",
    )

    profile_keyboard.add(btn_profile)
    profile_keyboard.add(btn_popup)

    try:
        bot.edit_message_text(
            inline_message_id=call.inline_message_id,
            text=new_text,
            parse_mode="HTML",
            reply_markup=profile_keyboard,
            link_preview_options=types.LinkPreviewOptions(is_disabled=True),
        )
        bot.answer_callback_query(call.id, "Принято!")
    except ApiTelegramException as e:
        print(f"Ошибка при принятии: {e}")
        try:
            bot.answer_callback_query(call.id, "Не удалось обновить сообщение")
        except ApiTelegramException:
            pass


@bot.callback_query_handler(func=lambda call: call.data == "info_popup")
def handle_info_popup(call: types.CallbackQuery):
    try:
        bot.answer_callback_query(call.id, text=POPUP_WINDOW_TEXT[:200], show_alert=True)
    except ApiTelegramException as e:
        print(f"Ошибка popup: {e}")


if __name__ == "__main__":
    print("Бот запущен...")
    while True:
        try:
            bot.infinity_polling(timeout=30, long_polling_timeout=30, skip_pending=True)
        except Exception as e:
            print(f"Сбой polling: {e}. Перезапуск через 5 секунд...")
            time.sleep(5)
