"""
Обработчик сообщений от пользователей в личных сообщениях.
Поддерживает: текст, фото, голосовые, документы.
"""

import time
import logging

from aiogram import Router, Bot, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message

from config import GROUP_ID, ANTISPAM_DELAY
from database import (
    save_user,
    get_antispam_time,
    update_antispam_time,
    save_message_map,
)

logger = logging.getLogger(__name__)
router = Router()


def format_user_info(message: Message) -> str:
    """Формирует красивую шапку с информацией о пользователе."""
    user = message.from_user
    username = f"@{user.username}" if user.username else "не указан"
    full_name = user.full_name or "—"

    return (
        f"📨 <b>Yangi xabar</b>\n"
        f"{'─' * 30}\n"
        f"👤 <b>Ism:</b> {full_name}\n"
        f"🔗 <b>Username:</b> {username}\n"
        f"🆔 <b>User ID:</b> <code>{user.id}</code>\n"
        f"{'─' * 30}\n"
    )


async def check_antispam(user_id: int) -> float | None:
    """
    Проверяет антиспам.
    Возвращает оставшееся время ожидания или None если можно отправлять.
    """
    last_time = await get_antispam_time(user_id)
    if last_time is None:
        return None

    elapsed = time.time() - last_time
    if elapsed < ANTISPAM_DELAY:
        return ANTISPAM_DELAY - elapsed
    return None


async def send_to_group_and_map(
    bot: Bot,
    user_id: int,
    sent_message: Message,
) -> None:
    """Сохраняет связку group_message_id → user_id в БД."""
    await save_message_map(sent_message.message_id, user_id)
    logger.info(
        f"Сохранена связка: group_msg={sent_message.message_id} → user={user_id}"
    )


# ─── /start ────────────────────────────────────────────────────────────────
@router.message(CommandStart(), F.chat.type == "private")
async def cmd_start(message: Message) -> None:
    """Приветствие при первом /start."""
    user = message.from_user

    # Сохраняем пользователя в БД
    await save_user(
        user_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
    )

    await message.answer(
        f"👋 Assalom aleykum, <b>{user.first_name}</b>!\n\n"
        "Men sizga jamoamiz bilan bog'lanishga yordam beramiz\n\n"
        "📝 <b>Xabaringizni qoldiring</b>, va biz sizga tez orada javob qaytarishga xarakat qilamiz.\n\n"
        "Formatlar ni qabul qilamiz:\n"
        "• 💬 Textli xabar\n"
        "• 🖼 Rasimlar\n"
        "• 🎤 Ovozli xabarlar\n"
        "• 📄 Documentllar"
    )


# ─── Текстовые сообщения ───────────────────────────────────────────────────
@router.message(F.text, F.chat.type == "private")
async def handle_text(message: Message, bot: Bot) -> None:
    """Пересылает текстовое сообщение в группу."""
    user_id = message.from_user.id

    # Антиспам
    wait_time = await check_antispam(user_id)
    if wait_time:
        await message.answer(
            f"⏳ Iltimos kutib turing <b>{wait_time:.1f} sek.</b> dan keyin jonatiladi."
        )
        return

    await update_antispam_time(user_id, time.time())

    caption = format_user_info(message) + f"💬 <b>Xabar:</b>\n{message.text}"

    try:
        sent = await bot.send_message(chat_id=GROUP_ID, text=caption)
        await send_to_group_and_map(bot, user_id, sent)
        await message.answer("✅ Xabaringiz jo'natildi! Javobini kuting.")
        logger.info(f"Текст от {user_id} переслан в группу (msg_id={sent.message_id})")
    except Exception as e:
        logger.error(f"Ошибка при отправке текста в группу: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib koring.")


# ─── Фото ──────────────────────────────────────────────────────────────────
@router.message(F.photo, F.chat.type == "private")
async def handle_photo(message: Message, bot: Bot) -> None:
    """Пересылает фото в группу."""
    user_id = message.from_user.id

    wait_time = await check_antispam(user_id)
    if wait_time:
        await message.answer(
            f"⏳ Пожалуйста, подождите ещё <b>{wait_time:.1f} сек.</b> перед отправкой."
        )
        return

    await update_antispam_time(user_id, time.time())

    user_caption = message.caption or ""
    header = format_user_info(message) + "🖼 <b>Фотография</b>"
    if user_caption:
        header += f"\n📝 <b>Подпись:</b> {user_caption}"

    try:
        # Берём фото наилучшего качества (последнее в списке)
        photo = message.photo[-1]
        sent = await bot.send_photo(
            chat_id=GROUP_ID,
            photo=photo.file_id,
            caption=header,
        )
        await send_to_group_and_map(bot, user_id, sent)
        await message.answer("✅ Rasimingiz jo'natildi! Javobini kuting.")
        logger.info(f"Фото от {user_id} переслано в группу (msg_id={sent.message_id})")
    except Exception as e:
        logger.error(f"Ошибка при отправке фото в группу: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib koring.")


# ─── Голосовые сообщения ───────────────────────────────────────────────────
@router.message(F.voice, F.chat.type == "private")
async def handle_voice(message: Message, bot: Bot) -> None:
    """Пересылает голосовое сообщение в группу."""
    user_id = message.from_user.id

    wait_time = await check_antispam(user_id)
    if wait_time:
        await message.answer(
            f"⏳ Пожалуйста, подождите ещё <b>{wait_time:.1f} сек.</b> перед отправкой."
        )
        return

    await update_antispam_time(user_id, time.time())

    header = format_user_info(message) + "🎤 <b>Голосовое сообщение</b>"

    try:
        sent = await bot.send_voice(
            chat_id=GROUP_ID,
            voice=message.voice.file_id,
            caption=header,
        )
        await send_to_group_and_map(bot, user_id, sent)
        await message.answer("✅ Ovozli xabaringiz jo'natildi! Javobini kuting.")
        logger.info(
            f"Голосовое от {user_id} переслано в группу (msg_id={sent.message_id})"
        )
    except Exception as e:
        logger.error(f"Ошибка при отправке голосового в группу: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib koring.")


# ─── Документы ─────────────────────────────────────────────────────────────
@router.message(F.document, F.chat.type == "private")
async def handle_document(message: Message, bot: Bot) -> None:
    """Пересылает документ в группу."""
    user_id = message.from_user.id

    wait_time = await check_antispam(user_id)
    if wait_time:
        await message.answer(
            f"⏳ Пожалуйста, подождите ещё <b>{wait_time:.1f} сек.</b> перед отправкой."
        )
        return

    await update_antispam_time(user_id, time.time())

    user_caption = message.caption or ""
    header = (
        format_user_info(message)
        + f"📄 <b>Документ:</b> <code>{message.document.file_name}</code>"
    )
    if user_caption:
        header += f"\n📝 <b>Подпись:</b> {user_caption}"

    try:
        sent = await bot.send_document(
            chat_id=GROUP_ID,
            document=message.document.file_id,
            caption=header,
        )
        await send_to_group_and_map(bot, user_id, sent)
        await message.answer("✅ Dacument jo'natildi! Javobini kuting.")
        logger.info(
            f"Документ от {user_id} переслан в группу (msg_id={sent.message_id})"
        )
    except Exception as e:
        logger.error(f"Ошибка при отправке документа в группу: {e}")
        await message.answer("❌ Xatolik yuz berdi. Qayta urinib koring.")
