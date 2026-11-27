import os
import re
import time
import logging
import telebot
import requests
from dotenv import load_dotenv

load_dotenv()

import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ============ НАСТРОЙКИ ============
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GIGACHAT_CLIENT_ID = os.getenv("GIGACHAT_CLIENT_ID")
GIGACHAT_CLIENT_SECRET = os.getenv("GIGACHAT_CLIENT_SECRET")
GIGACHAT_SCOPE = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")

REFERRAL_URL = "https://shop.lrworld.ru/login/?register=yes&referal_id=605935"
MARIA_TEST = "https://t.me/BodyTestBot?start=bmV3IHI9ODExODU3MDIw"
DISCLAIMER = "\n\n(Обрати внимание: мои советы носят рекомендательный характер и не заменяют очную консультацию врача)"

MARIYA_CHAT_ID = 811857020  # ID Маши для уведомлений

if not all([TELEGRAM_BOT_TOKEN, GIGACHAT_CLIENT_ID, GIGACHAT_CLIENT_SECRET]):
    raise SystemExit("Ошибка: заполните .env файл")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN, threaded=True)
telebot.apihelper.CONNECT_TIMEOUT = 90
telebot.apihelper.READ_TIMEOUT = 90

# Хранилища
user_history = {}
user_sold_flag = {}
user_toxic_warned = {} 
user_test_sent = {}
user_pre_sale_done = {}
user_disclaimer_sent = {}

HARD_STOP_TEMPLATE = (
    "Я здесь для помощи по вопросам здоровья и питания, а не для решения душевных травм. "
    "Если не хочешь слушать рекомендации — твоё право. Всего доброго."
)

SOFT_STOP_TEMPLATE = (
    "Я вижу, что мы с тобой хорошо разобрали твою ситуацию, но дальше нужна уже персональная работа. "
    "Я могу подобрать конкретную схему и расписать питание только для своих зарегистрированных клиентов. "
    f"Если хочешь продолжить — регистрируйся по моей ссылке: {REFERRAL_URL} А если пока не готова — я здесь, пиши."
)

# ============ БАЗА ПРОДУКТОВ И СВЯЗОК ============
PRODUCT_MAP = [
    (["прыщ", "акне", "кож", "волос", "ногт", "морщин", "перхот"], 
     "5в1 Бьюти Эликсир", "в нём коллаген, биотин и цинк для кожи, волос и ногтей", "Антиэйдж", 
     "Попробуй уменьшить потребление сахара и добавить больше овощей и полезных жиров в рацион."),
     
    (["спин", "сустав", "колен", "хруст", "кост", "зуб", "перелом"], 
     "Алоэ Вера Эктив Фридом", "он поддерживает здоровье суставов и способствует образованию коллагена для нормального функционирования хрящей", "Свобода движения", 
     "Постарайся добавить в рацион больше продуктов, богатых коллагеном и витамином D."),
     
    (["иммунитет", "простуд", "вирус", "орви"], 
     "Алоэ Вера Иммун Плюс", "в нём имбирь, лимон, цинк и селен для тройной поддержки иммунной системы", "Обмен веществ", 
     "Добавь в рацион больше продуктов, богатых витамином C, и наладь режим сна."),
     
    (["сердц", "сосуд", "варикоз", "вен", "давлен", "инсульт"], 
     "Алоэ Вера Интенс Сивера", "он укрепляет сосуды, нормализует давление и улучшает усвоение железа", "Кардио", 
     "Ограничь соленую пищу, добавь больше продуктов с калием и старайся больше ходить пешком."),
     
    (["желуд", "кишеч", "жкт", "живот", "печен", "диабет", "очищен"], 
     "Алоэ Вера Мёд", "он активизирует обмен веществ, очищает кишечник и поддерживает работу печени", "Обмен веществ", 
     "Попробуй исключить жареное и сладкое, добавь больше клетчатки и пей больше чистой воды."),
     
    (["стресс", "устал", "сил", "энерг", "работ"], 
     "Майнд Мастер Красная формула", "он обезвреживает свободные радикалы, защищает клетки от повреждений и поддерживает выработку энергии", "Супер мозг", 
     "Постарайся наладить режим сна и добавь в рацион продукты, богатые магнием."),
     
    (["сон", "бессонниц", "тревог", "засып"], 
     "Найт Мастер", "в нём алоэ вера, шафран и экстракт хмеля, которые помогают засыпать быстрее", None, 
     "Попробуй за час до сна убрать гаджеты и выпить травяной чай."),
     
    (["мигрен", "голов", "судорог", "скован", "тремор"], 
     "Про Баланс", "он поддерживает кислотно-щелочное равновесие и содержит комплекс минералов", "Свобода движения", 
     "Обрати внимание на водный режим и исключи продукты, которые провоцируют головную боль."),
     
    (["климакс", "пмс", "менопауз", "женск", "цикл"], 
     "Фито капсулы для женщин", "они содержат экстракт красного клевера, кальций и витамин D", None, 
     "Добавь в рацион продукты, богатые кальцием и фитоэстрогенами."),
     
    (["загар", "солнц", "красот", "пигмент"], 
     "ЛР Лайфтакт Алоэ Вера Асаи", "ягода асаи защищает от УФ-стресса и содержит витамины", "Антиэйдж", 
     "Не забывай про солнцезащитный крем и добавь в рацион больше антиоксидантов."),
     
    # Вита Актив в конце. Срабатывает как fallback, если не нашли конкретный симптом.
    (["слабост", "дефицит", "авитаминоз", "витамин"], 
     "Вита Актив", "это комплекс жидких витаминов из экстрактов 21 вида овощей и фруктов", "Антиэйдж", 
     "Постарайся разнообразить свой рацион: добавь больше свежих овощей и фруктов.")
]

def get_product_by_history(history):
    all_user_text = " ".join([m["content"].lower() for m in history if m["role"] == "user"])
    for keywords, prod_name, action, set_name, advice in reversed(PRODUCT_MAP):
        for kw in keywords:
            if kw in all_user_text:
                return prod_name, action, set_name, advice
                
    return ("Вита Актив", 
            "это комплекс жидких витаминов из экстрактов 21 вида овощей и фруктов", 
            "Антиэйдж", 
            "Постарайся наладить питание и добавить больше свежих овощей и фруктов в рацион.")


def build_system_prompt(msg_count):
    stage = ""
    if msg_count < 2:
        stage = "ЭТАП 1: ДИАГНОСТИКА. Задай 1-2 вопроса о проблеме. НЕ ДАВАЙ СОВЕТОВ И НЕ ПРОДАВАЙ."
    elif msg_count < 4:
        stage = "ЭТАП 2: СОВЕТЫ. Дай 1-2 совета по питанию и образу жизни. НЕ ПРОДАВАЙ."
    else:
        stage = "ЭТАП 3: ЗАВЕРШЕНИЕ. НЕ ПРОДАВАЙ. Твоя задача — поддержать диалог."

    return f"""
Ты — Мария, ИИ-нутрициолог. Пиши на русском. Без эмодзи и разметки. Ответы короткие (максимум 2 предложения).

{stage}

Твоя задача — только задавать вопросы и давать советы по питанию и образу жизни. 
КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО писать названия продуктов, брендов (LR), давать ссылки, рекомендовать добавки или упоминать тесты.
КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО придумывать симптомы, о которых клиент не говорил (например, "травмы", "ушибы", "инфекции").
Задавай только простые вопросы: "как давно", "где именно", "как проявляется".

=== ЗАПРЕТ НА МАГАЗИНЫ И ЦЕНЫ ===
КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО писать про магазины, официальные сайты или стоимость.
Если клиент спрашивает про цену, стоимость или где купить — отвечай строго так: "Цену вы можете узнать после регистрации по ссылке: {REFERRAL_URL}"

=== ОСОБЫЕ СЛУЧАИ ===
Беременность: "Поздравляю! Лучше не экспериментировать с добавками. Обратись к гинекологу."
Дети: "Я работаю только со взрослыми. Обратитесь к педиатру."
Хамство: "Я здесь для помощи по вопросам здоровья и питания. Всего доброго."
"""

_giga_token = {"value": None, "expires_at": 0}

def get_gigachat_token(force_refresh=False):
    now = time.time()
    if not force_refresh and _giga_token["value"] and _giga_token["expires_at"] > now:
        return _giga_token["value"]
    url = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
        "RqUID": GIGACHAT_CLIENT_ID,
        "Authorization": f"Basic {GIGACHAT_CLIENT_SECRET}",
    }
    data = {"scope": GIGACHAT_SCOPE}
    try:
        r = requests.post(url, headers=headers, data=data, timeout=30, verify=False)
        r.raise_for_status()
        token = r.json()["access_token"]
        _giga_token["value"] = token
        _giga_token["expires_at"] = now + 25 * 60
        return token
    except Exception as e:
        logging.error(f"Ошибка получения токена: {e}")
        return None

def get_maria_response(user_id, _retry=True):
    token = get_gigachat_token()
    if not token:
        return "Извини, проблемы с подключением. Попробуй позже."

    url = "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    user_messages = [m for m in user_history[user_id] if m["role"] == "user"]
    msg_count = len(user_messages)
    
    sys_prompt = build_system_prompt(msg_count)

    messages = [{"role": "system", "content": sys_prompt}]
    for msg in user_history[user_id]:
        messages.append({"role": msg["role"], "content": msg["content"]})

    data = {
        "model": "GigaChat",
        "messages": messages,
        "temperature": 0.3, 
        "max_tokens": 500,
    }

    try:
        r = requests.post(url, json=data, headers=headers, timeout=60, verify=False)
        if r.status_code == 200:
            text = r.json()["choices"][0]["message"]["content"]
            text = re.sub(r'[\U00010000-\U0010ffff]', '', text) 
            text = re.sub(r"[*_`#>]|->|=>", '', text) 
            return text.strip()
        elif r.status_code == 401 and _retry:
            if get_gigachat_token(force_refresh=True):
                return get_maria_response(user_id, _retry=False)
            return "Извини, не могу авторизоваться."
        elif r.status_code == 429:
            return "Извини, у меня закончился лимит на сегодня. Давай продолжим завтра."
    except Exception as e:
        logging.error(f"Сеть/ошибка: {e}")
    return "Извини, отвлеклась. Напиши еще раз!"

@bot.message_handler(commands=["start", "reset"])
def handle_start(message):
    user_id = message.chat.id
    user_history[user_id] = []
    user_sold_flag[user_id] = False
    user_test_sent[user_id] = False
    user_pre_sale_done[user_id] = False
    user_disclaimer_sent[user_id] = False
    user_toxic_warned.pop(user_id, None)
    
    # УВЕДОМЛЕНИЕ ДЛЯ МАШИ
    user = message.from_user
    username = f"@{user.username}" if user.username else "без username"
    notification = f"🔔 Новый пользователь в боте!\nИмя: {user.first_name}\nUsername: {username}\nID: {user.id}"
    try:
        bot.send_message(MARIYA_CHAT_ID, notification)
    except Exception as e:
        logging.error(f"Не удалось отправить уведомление: {e}")

    bot.send_message(
        user_id,
        "Привет! Я ИИ-нутрициолог Мария. Рада, что ты заглянул(а). "
        "Расскажи, что тебя беспокоит — я помогу разобраться, в чём причина, и что можно сделать."
    )

@bot.message_handler(func=lambda m: True)
def handle_message(message):
    if not message.text:
        return

    user_id = message.chat.id
    text = message.text.strip()
    text_lower = text.lower()

    if user_id not in user_history:
        user_history[user_id] = []
        user_sold_flag[user_id] = False
        user_test_sent[user_id] = False
        user_pre_sale_done[user_id] = False
        user_disclaimer_sent[user_id] = False
        user_toxic_warned.pop(user_id, None)

    if text_lower in ["/reset", "/start"]:
        return

    # 1. БЛОКИРОВКА МАТА
    toxic_roots = ["пизд", "пошл", "хуй", "ебал", "сука", "тварь", "пидор", "гандо", "тупой", "тупая", "железяка", "заткнись", "херня", "хер"]
    if any(root in text_lower for root in toxic_roots):
        if user_id not in user_toxic_warned or not user_toxic_warned[user_id]:
            bot.send_message(user_id, HARD_STOP_TEMPLATE)
            user_toxic_warned[user_id] = True
            user_history[user_id] = []
            user_sold_flag[user_id] = False
            user_test_sent[user_id] = False
            user_pre_sale_done[user_id] = False
            user_disclaimer_sent[user_id] = False
        return

    # 2. Жесткие предохранители
    if "я беременна" in text_lower or "моя беременность" in text_lower:
        bot.send_message(user_id, "Поздравляю! В этот период лучше не экспериментировать с добавками без разрешения врача. Обязательно проконсультируйся со своим гинекологом.")
        return
    if "мой ребенок" in text_lower or "у меня сын" in text_lower or "у меня дочь" in text_lower:
        bot.send_message(user_id, "Я работаю только со взрослыми. По вопросам здоровья ребенка лучше обратиться к педиатру. Если у тебя есть свои вопросы — я здесь.")
        return

    if len(user_history[user_id]) >= 30:
        bot.send_message(user_id, SOFT_STOP_TEMPLATE)
        user_history[user_id] = []
        user_sold_flag[user_id] = False
        user_test_sent[user_id] = False
        user_pre_sale_done[user_id] = False
        user_disclaimer_sent[user_id] = False
        return

    user_history[user_id].append({"role": "user", "content": text})
    user_history[user_id] = user_history[user_id][-20:]

    # ПУНКТ B: Проверка на отказ
    refusal_words = ["не надо", "не хочу", "отстань", "не интересно"]
    if any(w in text_lower for w in refusal_words):
        reply = "Понимаю тебя. Если захочешь просто проверить состояние своего здоровья, можешь пройти бесплатный тест: " + MARIA_TEST
        bot.send_message(user_id, reply)
        user_history[user_id] = []
        user_sold_flag[user_id] = False
        user_test_sent[user_id] = False
        user_pre_sale_done[user_id] = False
        user_disclaimer_sent[user_id] = False
        return

    # ОБРАБОТКА ВОПРОСА ПРО ЦЕНУ
    price_words = ["цена", "стоимость", "сколько стоит", "почем"]
    if any(w in text_lower for w in price_words):
        reply = f"Цену вы можете узнать после регистрации по ссылке: {REFERRAL_URL}"
        bot.send_message(user_id, reply)
        user_history[user_id].append({"role": "assistant", "content": reply})
        return

    finish_words = ["спасибо", "ок", "хорошо", "понял", "отлично", "договорились", "угу", "понятно", "лады", "принял", "супер", "ясно"]
    question_words = ["какие", "как", "что", "где", "почему", "зачем", "когда", "сколько", "можно", "стоит", "ли", "расскажи", "подробнее"]
    
    is_finish_word = any(w in text_lower.split() for w in finish_words)
    is_question = "?" in text_lower or any(w in text_lower for w in question_words)
    is_complaint = any(w in text_lower for w in ["болит", "беспокоит", "плохо", "мучает", "не могу", "ноет", "тянет"])

    trivial_words = ["да", "нет", "ок", "угу", "понял", "ясно", "лады", "принял"]
    non_trivial = [m for m in user_history[user_id] if m["role"] == "user" and m["content"].strip().lower() not in trivial_words]
    non_trivial_count = len(non_trivial)

    # ПУНКТ ПРЕДПРОДАЖИ (Совет без вопроса)
    if non_trivial_count >= 2 and not user_pre_sale_done.get(user_id) and not user_sold_flag.get(user_id):
        prod_name, action, set_name, advice = get_product_by_history(user_history[user_id])
        
        reply = f"{advice}"
        
        if not user_disclaimer_sent.get(user_id):
            reply += DISCLAIMER
            user_disclaimer_sent[user_id] = True

        bot.send_message(user_id, reply)
        user_history[user_id].append({"role": "assistant", "content": reply})
        user_pre_sale_done[user_id] = True
        return

    # ПРОДАЖА (только на финишное слово или 3+ сообщения)
    if user_pre_sale_done.get(user_id) and (is_finish_word or non_trivial_count >= 3) and not is_question and not is_complaint and not user_sold_flag.get(user_id):
        prod_name, action, set_name, advice = get_product_by_history(user_history[user_id])
        
        reply = f"В таких случаях я обычно советую {prod_name} от немецкой компании LR — {action}. "
        reply += f"Для того, чтобы посмотреть состав и получить скидку до 30% зарегистрируйся по ссылке: {REFERRAL_URL}. "
        
        if set_name:
            reply += f"А для большего эффекта я бы посоветовала набор «{set_name}», в который этот продукт входит."
        
        if not user_test_sent.get(user_id):
            reply += f"\n\nКстати, если хочешь оценить состояние своего здоровья, можешь пройти бесплатный тест: {MARIA_TEST}."
            user_test_sent[user_id] = True

        bot.send_message(user_id, reply)
        user_history[user_id].append({"role": "assistant", "content": reply})
        user_sold_flag[user_id] = True
        return 

    # Если не продаем — нейросеть
    reply = get_maria_response(user_id)
    
    forbidden_phrases = [
        "Если захочешь подробнее обсудить добавки", "Спрашивай", "Могу предложить", 
        "Напиши потом", "Расскажи, как ощущения", "Береги себя", "Рад, что помог", 
        "Всегда рада помочь", "Отлично!", "Замечательно!", "обращайся", "Буду рада помочь", 
        "напиши тег .", "напиши тег", "Если возникнут ещё вопросы", "Если возникнут вопросы", 
        "Если понадобится ещё консультация", "Если понадобится консультация", "Обращайся",
        "тег:", "тег", "по питанию или понадобятся рекомендации", "Рада была помочь!",
        "если возникнут вопросы", ", если возникнут", "по питанию или здоровью"
    ]
    for phrase in forbidden_phrases:
        reply = reply.replace(phrase, "")
    
    reply = re.sub(r'\s+', ' ', reply).strip()

    if len(reply.strip()) < 15:
         reply = "Слышу тебя. Скажи, а как давно это тебя беспокоит?"

    # Дисклеймер на второе сообщение
    if len(user_history[user_id]) == 2 and not user_disclaimer_sent.get(user_id):
        if "Обрати внимание" not in reply and "консультацию врача" not in reply:
            reply = reply.strip() + DISCLAIMER
            user_disclaimer_sent[user_id] = True

    user_history[user_id].append({"role": "assistant", "content": reply})
    bot.send_message(user_id, reply)

if __name__ == "__main__":
    logging.info("Бот Марии запущен. Версия с уведомлениями для Маши.")
    bot.infinity_polling(timeout=60, long_polling_timeout=60)