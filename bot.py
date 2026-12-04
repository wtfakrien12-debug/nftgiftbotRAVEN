import os
import re
import time
import telebot
from telebot import types

BOT_TOKEN = "9081506933:AAGuhvjFRzOWgtXQt6OcbvHtzk4PX2is72Y"

# Имя файла со списком разрешённых Telegram ID (по одному ID на строку)
ALLOWED_USERS_FILE = "users.txt"
DENIED_MESSAGE_TEXT = "НННННННННННННН"

# =====================================================================
# НАСТРОЙКА ТЕКСТОВ (МЕНЯЙТЕ ПОД СЕБЯ)
# Доступные переменные:
#   {gift_link} — название подарка со скрытой ссылкой (напр. PlushPepe #123)
#   {gift_url}  — точная ссылка, которую ввёл пользователь
#   {amount}    — введённое число
#   {user}      — юзернейм без @
# Для премиум-эмодзи используйте: <tg-emoji emoji-id="ID_ЭМОДЗИ">⭐</tg-emoji>
# =====================================================================

FIRST_MESSAGE_TEXT = (
    "<b>Пользователь предлагает вам </b>"
    "<b>{amount} <tg-emoji emoji-id='5317007343072870734'>⭐</tg-emoji> за подарок {gift_link}.</b>\n\n"
    "Предложение действует <b>6ч 00м</b>.\n\n"
)

DECLINE_MESSAGE_TEXT = "Предложение на <b>{amount}</b> ⭐ было отклонено"

ACCEPT_MESSAGE_TEXT = (
    "<tg-emoji emoji-id='6032644646587338669'>🎁</tg-emoji><b>Подарок: {gift_link} был успешно продан!</b>\n\n"
    "<i>Для завершения передайте его по кнопке ниже.</i> \n\n"
    "<tg-emoji emoji-id='5447644880824181073'>⭐</tg-emoji><b>ВАЖНО:</b> если вас просят передать подарок на личный профиль <b>- не передавайте.</b>"
)

ACCEPT_BUTTON_TEXT = "Передать NFT"

# Настройка нижней кнопки и текста всплывающего окна с кнопкой "ОК"
# ВАЖНО: Всплывающее окно Telegram не поддерживает HTML-теги и вмещает до 200 символов
POPUP_BUTTON_TEXT = "Подробнее"
POPUP_WINDOW_TEXT = (
    "1. Нажмите на кнопку: Передать NFT\n"
    "2. Выберите подарок для продажи\n"
    "3. Подтвердите передачу подарка\n\n"
    "Готово! Подарок успешно продан!"
)

# =====================================================================

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")


def is_user_allowed(user_id: int) -> bool:
    """Проверяет, есть ли ID пользователя в файле users.txt."""
    if not os.path.exists(ALLOWED_USERS_FILE):
        with open(ALLOWED_USERS_FILE, "w", encoding="utf-8") as f:
            pass
        return False

    with open(ALLOWED_USERS_FILE, "r", encoding="utf-8") as f:
        allowed_ids = {line.strip() for line in f if line.strip().isdigit()}

    return str(user_id) in allowed_ids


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


@bot.message_handler(func=lambda message: True)
def handle_private_messages(message: types.Message):
    """Если кто-то напишет боту в личные сообщения без доступа — отвечает отказом."""
    if not is_user_allowed(message.from_user.id):
        bot.reply_to(message, DENIED_MESSAGE_TEXT)


@bot.inline_handler(func=lambda query: True)
def inline_gift_handler(inline_query: types.InlineQuery):
    # Проверка доступа по ID пользователя в файле users.txt
    if not is_user_allowed(inline_query.from_user.id):
        denied_result = types.InlineQueryResultArticle(
            id=f"denied_{int(time.time() * 1000)}",
            title=DENIED_MESSAGE_TEXT,
            input_message_content=types.InputTextMessageContent(
                message_text=DENIED_MESSAGE_TEXT
            )
        )
        try:
            bot.answer_inline_query(inline_query.id, [denied_result], cache_time=0, is_personal=True)
        except Exception as e:
            print(f"Ошибка inline (отказ): {e}")
        return

    parts = inline_query.query.strip().split()
    if len(parts) < 3:
        return

    # Берём ссылку ровно так, как её ввёл пользователь, без каких-либо изменений
    gift_url = parts[0].strip()
    amount = parts[1].strip()
    target_user = parts[2].strip().lstrip("@")

    title = get_gift_title(gift_url)
    gift_link = f'<a href="{gift_url}">{title}</a>'

    text = FIRST_MESSAGE_TEXT.format(
        gift_link=gift_link,
        gift_url=gift_url,
        amount=amount,
        user=target_user
    )

    # Убираем протокол только внутри callback_data, чтобы уложиться в лимит 64 байта Telegram
    short_url = re.sub(r'^https?://', '', gift_url)
    decline_callback = f"no|{amount}"[:64]
    accept_callback = f"ok|{short_url}|{target_user}"[:64]

    keyboard = types.InlineKeyboardMarkup()
    btn_decline = types.InlineKeyboardButton(text="Отклонить", callback_data=decline_callback)
    btn_accept = types.InlineKeyboardButton(text="Принять", callback_data=accept_callback)
    keyboard.row(btn_decline, btn_accept)

    preview = types.LinkPreviewOptions(show_above_text=True)
    unique_id = f"gift_{int(time.time() * 1000)}"

    result = types.InlineQueryResultArticle(
        id=unique_id,
        title=f"{title} — {amount}",
        description=f"{gift_url} | @{target_user}",
        input_message_content=types.InputTextMessageContent(
            message_text=text,
            parse_mode="HTML",
            link_preview_options=preview
        ),
        reply_markup=keyboard
    )

    try:
        bot.answer_inline_query(inline_query.id, [result], cache_time=0, is_personal=True)
    except Exception as e:
        print(f"Ошибка inline: {e}")


@bot.callback_query_handler(func=lambda call: call.data.startswith("no|"))
def handle_decline(call: types.CallbackQuery):
    _, amount = call.data.split("|", 1)

    text = DECLINE_MESSAGE_TEXT.format(amount=amount)

    bot.edit_message_text(
        inline_message_id=call.inline_message_id,
        text=text,
        parse_mode="HTML",
        reply_markup=None,
        link_preview_options=types.LinkPreviewOptions(is_disabled=True)
    )
    bot.answer_callback_query(call.id, "Отклонено")


@bot.callback_query_handler(func=lambda call: call.data.startswith("ok|"))
def handle_accept(call: types.CallbackQuery):
    _, short_url, target_user = call.data.split("|", 2)

    gift_url = "https://" + short_url
    title = get_gift_title(gift_url)
    gift_link = f'<a href="{gift_url}">{title}</a>'

    new_text = ACCEPT_MESSAGE_TEXT.format(
        gift_link=gift_link,
        user=target_user
    )

    profile_keyboard = types.InlineKeyboardMarkup()

    # Верхняя зелёная кнопка передачи NFT
    btn_profile = types.InlineKeyboardButton(
        text=ACCEPT_BUTTON_TEXT,
        url=f"tg://resolve?domain={target_user}&profile",
        style="success"
    )

    # Нижняя кнопка для вызова окна с кнопкой "ОК"
    btn_popup = types.InlineKeyboardButton(
        text=POPUP_BUTTON_TEXT,
        callback_data="info_popup"
    )

    profile_keyboard.add(btn_profile)
    profile_keyboard.add(btn_popup)

    bot.edit_message_text(
        inline_message_id=call.inline_message_id,
        text=new_text,
        parse_mode="HTML",
        reply_markup=profile_keyboard,
        link_preview_options=types.LinkPreviewOptions(is_disabled=True)
    )
    bot.answer_callback_query(call.id, "Принято!")


@bot.callback_query_handler(func=lambda call: call.data == "info_popup")
def handle_info_popup(call: types.CallbackQuery):
    bot.answer_callback_query(call.id, text=POPUP_WINDOW_TEXT, show_alert=True)


if __name__ == "__main__":
    print("Бот запущен...")
    bot.infinity_polling(timeout=30, long_polling_timeout=30, skip_pending=True)
