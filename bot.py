# bot.py
import os
import logging
import sqlite3
from telegram import (
    Update, InlineKeyboardMarkup, InlineKeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters
)

# ------------------------------
# CONFIG (8344757222:AAFrDxqL9HRsSQA5PBeoCQ5nk8pCgYtXKRQ)
# ------------------------------
TOKEN = "8344757222:AAFrDxqL9HRsSQA5PBeoCQ5nk8pCgYtXKRQ"
ADMIN_ID = 7446607162
DB_FILE = os.path.join(os.path.dirname(__file__), "store.db")
IMG_DIR = os.path.join(os.path.dirname(__file__), "images")
CONTACT_PHONE_DISPLAY = "0992342629"          # الشكل للعرض داخل البوت
# لبناء رابط واتساب: DROP LEADING 0 and add country code (مثال: Syria +963)
CONTACT_PHONE_WA = "963" + CONTACT_PHONE_DISPLAY.lstrip("0")  # => "963992342629"

# ------------------------------
# logging
# ------------------------------
logging.basicConfig(format="%(asctime)s | %(levelname)s | %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# ------------------------------
# ensure images folder
# ------------------------------
os.makedirs(IMG_DIR, exist_ok=True)

# ------------------------------
# Admin state
# ------------------------------
ADMIN_STATE = {}  # { user_id: { "step": "photo/name/price/description/category/delete", ... } }

# ------------------------------
# Database helpers
# ------------------------------
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT,
            name TEXT,
            price TEXT,
            description TEXT,
            image_path TEXT
        )
    """)
    conn.commit()
    conn.close()

def insert_product(category, name, price, description, image_path):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        INSERT INTO products (category, name, price, description, image_path)
        VALUES (?, ?, ?, ?, ?)
    """, (category, name, price, description, image_path))
    conn.commit()
    conn.close()

def delete_product_by_id(prod_id):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM products WHERE id=?", (prod_id,))
    conn.commit()
    conn.close()

def fetch_products_by_category(cat):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT id, name, price, description, image_path FROM products WHERE category=? ORDER BY id DESC", (cat,))
    rows = c.fetchall()
    conn.close()
    return rows

def fetch_all_products():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT id, name, price, category FROM products ORDER BY id DESC")
    rows = c.fetchall()
    conn.close()
    return rows

# ------------------------------
# /start
# ------------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # this handler expects a normal message (not a callback), so update.message exists
    keyboard = [
        [InlineKeyboardButton("🛍 المتجر", callback_data="open_store")],
        [InlineKeyboardButton("⚙️ لوحة الإدارة", callback_data="admin_panel")],
        # زر تواصل يفتح نافذة صغيرة داخل البوت لعرض طرق التواصل (أفضل من tel: which caused BadRequest)
        [InlineKeyboardButton("📞 تواصل معنا", callback_data="contact_us")]
    ]
    text = "مرحباً في *Shadow Boutique* 👑\nاختر ما تريد:"
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# ------------------------------
# Admin panel
# ------------------------------
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    uid = query.from_user.id
    if uid != ADMIN_ID:
        await query.answer("❌ غير مسموح!")
        return
    keyboard = [
        [InlineKeyboardButton("➕ إضافة منتج", callback_data="admin_add")],
        [InlineKeyboardButton("🗑 حذف منتج", callback_data="admin_delete")],
        [InlineKeyboardButton("📦 عرض المنتجات", callback_data="admin_list")]
    ]
    await query.edit_message_text("⚙️ *لوحة الإدارة*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# ------------------------------
# Contact menu (shows phone + WhatsApp link)
# ------------------------------
async def contact_us(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    # build wa.me url
    wa_url = f"https://wa.me/{CONTACT_PHONE_WA}"
    keyboard = [
        [InlineKeyboardButton(f"📱 نسخ الرقم: {CONTACT_PHONE_DISPLAY}", callback_data="copy_phone")],
        [InlineKeyboardButton("💬 افتح WhatsApp", url=wa_url)]
    ]
    # edit message to show contact options (or answer callback)
    await query.edit_message_text(f"تواصل معنا: *{CONTACT_PHONE_DISPLAY}*\nاضغط لفتح WhatsApp أو انسخ الرقم.", parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

# when user presses copy_phone, we answer callback with the number (Telegram client will show it)
async def contact_copy_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer(text=f"رقمنا: {CONTACT_PHONE_DISPLAY}", show_alert=True)

# ------------------------------
# Admin add flow: start
# ------------------------------
async def admin_add(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    uid = query.from_user.id
    if uid != ADMIN_ID:
        await query.answer("❌ غير مسموح!")
        return
    ADMIN_STATE[uid] = {"step": "photo"}
    await query.edit_message_text("📸 أرسل صورة المنتج (أعلى جودة ممكنة):")

# ------------------------------
# Handle photo upload (save locally)
# ------------------------------
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.message.from_user.id
    # only accept if admin in correct step
    if uid not in ADMIN_STATE or ADMIN_STATE[uid].get("step") != "photo":
        return
    photo = update.message.photo[-1]  # highest res
    file = await photo.get_file()
    # make filename unique
    filename = f"{uid}_{photo.file_id}.jpg"
    path = os.path.join(IMG_DIR, filename)
    await file.download_to_drive(path)
    # store path in admin state
    ADMIN_STATE[uid]["image_path"] = path
    ADMIN_STATE[uid]["step"] = "name"
    await update.message.reply_text("📝 الآن أرسل اسم المنتج:")

# ------------------------------
# Handle admin text steps (name, price, description, delete)
# ------------------------------
async def handle_admin_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    uid = update.message.from_user.id
    if uid not in ADMIN_STATE:
        return

    step = ADMIN_STATE[uid].get("step")
    text = update.message.text.strip()

    if step == "name":
        ADMIN_STATE[uid]["name"] = text
        ADMIN_STATE[uid]["step"] = "price"
        await update.message.reply_text("💰 أرسل سعر المنتج (مثال: 70$ أو 7000 SYP):")
        return

    if step == "price":
        ADMIN_STATE[uid]["price"] = text
        ADMIN_STATE[uid]["step"] = "description"
        await update.message.reply_text("📄 أرسل وصف المنتج:")
        return

    if step == "description":
        ADMIN_STATE[uid]["description"] = text
        ADMIN_STATE[uid]["step"] = "category"
        keyboard = [
            [InlineKeyboardButton("👕 رجالي", callback_data="cat_men_add")],
            [InlineKeyboardButton("👚 نسائي", callback_data="cat_women_add")],
            [InlineKeyboardButton("🧥 شتوي", callback_data="cat_winter_add")],
            [InlineKeyboardButton("👟 أحذية", callback_data="cat_shoes_add")]
        ]
        await update.message.reply_text("📂 اختر القسم:", reply_markup=InlineKeyboardMarkup(keyboard))
        return

    if step == "delete":
        if not text.isdigit():
            await update.message.reply_text("❌ ID غير صالح. أرسل رقم المنتج فقط.")
            return
        delete_product_by_id(int(text))
        ADMIN_STATE.pop(uid, None)
        await update.message.reply_text("🗑 تم حذف المنتج بنجاح!")
        return

# ------------------------------
# Admin set category (finalize and save product)
# ------------------------------
async def admin_set_category(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    uid = query.from_user.id
    if uid not in ADMIN_STATE:
        await query.answer("حالة مفقودة. أعد العملية من جديد.")
        return
    data = ADMIN_STATE.pop(uid)
    category = query.data.replace("cat_", "").replace("_add", "")
    # required fields check
    name = data.get("name")
    price = data.get("price")
    description = data.get("description")
    image_path = data.get("image_path")
    if not all([name, price, description, image_path]):
        await query.edit_message_text("❌ بعض البيانات ناقصة. يرجى إعادة إضافة المنتج من البداية.")
        return
    # insert into DB
    insert_product(category, name, price, description, image_path)
    await query.edit_message_text("✅ تم إضافة المنتج بنجاح!")

# ------------------------------
# Admin view products
# ------------------------------
async def admin_list_products(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    uid = query.from_user.id
    if uid != ADMIN_ID:
        await query.answer("❌ غير مسموح!")
        return
    rows = fetch_all_products()
    if not rows:
        await query.edit_message_text("📭 لا يوجد منتجات حالياً.")
        return
    text = "📦 *قائمة المنتجات:* \n\n"
    for r in rows:
        text += f"🆔 {r[0]} — {r[1]} — {r[2]} — ({r[3]})\n"
    await query.edit_message_text(text, parse_mode="Markdown")

# ------------------------------
# Open store (user)
# ------------------------------
async def open_store(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    keyboard = [
        [InlineKeyboardButton("👕 رجالي", callback_data="show_cat_men")],
        [InlineKeyboardButton("👚 نسائي", callback_data="show_cat_women")],
        [InlineKeyboardButton("🧥 شتوي", callback_data="show_cat_winter")],
        [InlineKeyboardButton("👟 أحذية", callback_data="show_cat_shoes")]
    ]
    await query.edit_message_text("🛍 *أقسام المتجر*\nاختر القسم:", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# ------------------------------
# Show category to users
# ------------------------------
async def show_category(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    cat = query.data.replace("show_cat_", "")
    rows = fetch_products_by_category(cat)
    if not rows:
        await query.edit_message_text("📭 لا يوجد منتجات ضمن هذا القسم.")
        return
    # send each product as photo + caption (if image exists)
    for row in rows:
        prod_id, name, price, desc, image_path = row
        caption = f"🆔 {prod_id}\n*{name}*\n💰 {price}\n📄 {desc}"
        if image_path and os.path.exists(image_path):
            await query.message.reply_photo(photo=open(image_path, "rb"), caption=caption, parse_mode="Markdown")
        else:
            await query.message.reply_text(caption, parse_mode="Markdown")
    await query.answer()

# ------------------------------
# Dispatcher router for callback data
# ------------------------------
async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data

    # contact menu
    if data == "contact_us":
        await contact_us(update, context); return
    if data == "copy_phone":
        await contact_copy_phone(update, context); return

    # admin panel
    if data == "admin_panel":
        await admin_panel(update, context); return
    if data == "admin_add":
        await admin_add(update, context); return
    if data == "admin_delete":
        await admin_delete_product(update, context); return
    if data == "admin_list":
        await admin_list_products(update, context); return

    # admin add category finalize
    if data.startswith("cat_") and data.endswith("_add"):
        await admin_set_category(update, context); return

    # open store / show categories
    if data == "open_store":
        await open_store(update, context); return
    if data.startswith("show_cat_"):
        await show_category(update, context); return

    # fallback
    await query.answer()

# ------------------------------
# Admin delete product start
# ------------------------------
async def admin_delete_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    uid = query.from_user.id
    if uid != ADMIN_ID:
        await query.answer("❌ غير مسموح!")
        return
    ADMIN_STATE[uid] = {"step": "delete"}
    await query.edit_message_text("🗑 أرسل ID المنتج الذي تريد حذفه:")

# ------------------------------
# Main
# ------------------------------
def main():
    init_db()
    app = Application.builder().token(TOKEN).build()

    # commands
    app.add_handler(CommandHandler("start", start))

    # callback router (single handler for all callback_data)
    app.add_handler(CallbackQueryHandler(callback_router))

    # photo handler (admin uploads)
    app.add_handler(MessageHandler(filters.PHOTO & ~filters.COMMAND, handle_photo))

    # text handler (admin steps)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_admin_text))

    print("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
