import asyncio
import smtplib
from email.message import EmailMessage
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, LabeledPrice, PreCheckoutQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

import config
from locales import TEXTS, PHONES
import database as db

bot = Bot(token=config.BOT_TOKEN)
dp = Dispatcher()

def send_email_report(subject: str, body: str):
    try:
        msg = EmailMessage()
        msg.set_content(body)
        msg['Subject'] = subject
        msg['From'] = config.EMAIL_SENDER
        msg['To'] = config.EMAIL_RECEIVER
        with smtplib.SMTP_SSL('://gmail.com', 465) as server:
            server.login(config.EMAIL_SENDER, config.EMAIL_PASSWORD)
            server.send_message(msg)
    except Exception as e:
        print(f"Email xatosi: {e}")

def lang_keyboard():
    kb = InlineKeyboardBuilder()
    kb.button(text="🇺🇿 O'zbekcha", callback_data="lang:uz")
    kb.button(text="🇷🇺 Русский", callback_data="lang:ru")
    kb.button(text="🇬🇧 English", callback_data="lang:en")
    kb.adjust(1)
    return kb.as_markup()

def main_menu(lang: str):
    t = TEXTS[lang]
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t["btn_catalog"])],
            [KeyboardButton(text=t["btn_lang"])]
        ],
        resize_keyboard=True
    )

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "🌐 Tilni tanlang / Выберите язык / Choose language:",
        reply_markup=lang_keyboard()
    )

@dp.callback_query(F.data.startswith("lang:"))
async def set_language(callback: types.CallbackQuery):
    lang = callback.data.split(":")[1]
    db.set_lang(callback.from_user.id, lang)
    t = TEXTS[lang]
    site_kb = InlineKeyboardBuilder()
    site_kb.button(text=t["btn_site"], url=config.SITE_URL)
    await callback.message.delete()
    await callback.message.answer(t["welcome"], parse_mode="HTML", reply_markup=main_menu(lang))
    await callback.message.answer("👇", reply_markup=site_kb.as_markup())
    await callback.answer()

@dp.message(F.text.in_([TEXTS[l]["btn_lang"] for l in TEXTS]))
async def change_lang(message: types.Message):
    await cmd_start(message)

@dp.message(F.text.in_([TEXTS[l]["btn_catalog"] for l in TEXTS]))
async def show_catalog(message: types.Message):
    lang = db.get_lang(message.from_user.id)
    t = TEXTS[lang]
    kb = InlineKeyboardBuilder()
    for phone_id, data in PHONES.items():
        title = f"{data[lang]['name']} - {data['price']:,} {t['currency']}"
        kb.button(text=title, callback_data=f"phone:{phone_id}")
    kb.adjust(1)
    await message.answer(t["choose_phone"], reply_markup=kb.as_markup())

@dp.callback_query(F.data.startswith("phone:"))
async def show_phone(callback: types.CallbackQuery):
    phone_id = callback.data.split(":")[1]
    lang = db.get_lang(callback.from_user.id)
    t = TEXTS[lang]
    phone = PHONES[phone_id]
    text = f"<b>{phone[lang]['name']}</b>\n\n{phone[lang]['desc']}\n\n💰 {phone['price']:,} {t['currency']}"
    kb = InlineKeyboardBuilder()
    kb.button(text=t["pay_payme"], callback_data=f"buy:payme:{phone_id}")
    kb.button(text=t["pay_click"], callback_data=f"buy:click:{phone_id}")
    kb.button(text=t["btn_site"], url=config.SITE_URL)
    kb.adjust(1)
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb.as_markup())
    await callback.answer()

@dp.callback_query(F.data.startswith("buy:"))
async def process_buy(callback: types.CallbackQuery):
    _, provider, phone_id = callback.data.split(":")
    lang = db.get_lang(callback.from_user.id)
    phone = PHONES[phone_id]
    provider_token = config.PAYME_TOKEN if provider == "payme" else config.CLICK_TOKEN
    await bot.send_invoice(
        chat_id=callback.from_user.id,
        title=phone[lang]["name"],
        description=phone[lang]["desc"],
        payload=f"{phone_id}:{provider}",
        provider_token=provider_token,
        currency="UZS",
        prices=[LabeledPrice(label=phone[lang]["name"], amount=phone["price"] * 100)],
        need_name=True,
        need_phone_number=True
    )
    await callback.answer()

@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(query.id, ok=True)

@dp.message(F.successful_payment)
async def successful_payment(message: types.Message):
    lang = db.get_lang(message.from_user.id)
    t = TEXTS[lang]
    payment = message.successful_payment
    parts = payment.invoice_payload.split(":")
    phone_id = parts[0]
    provider = parts[1]
    phone_name = PHONES[phone_id]["ru"]["name"]
    total_uzs = payment.total_amount // 100
    await message.answer(t["order_success"])
    report = (
        f"НОВЫЙ ЗАКАЗ В Telefon Store!\n"
        f"Телефон: {phone_name}\n"
        f"Сумма: {total_uzs:,} сум\n"
        f"Оплата: {provider.upper()}\n"
        f"Покупатель: {payment.order_info.name}\n"
        f"Телефон клиента: {payment.order_info.phone_number}\n"
        f"Telegram ID: {message.from_user.id}"
    )
    await bot.send_message(config.ADMIN_CHAT_ID, report)
    send_email_report(subject=f"Telefon Store - Новый заказ: {phone_name}", body=report)

async def main():
    print("Telefon Store запущен!")
    await dp.start_polling(bot)

asyncio.run(main())