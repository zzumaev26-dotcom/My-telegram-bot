
import os
import time
import threading
import requests
import pandas as pd
import yfinance as yf
from flask import Flask

app = Flask(__name__)

# SOZLAMALAR
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

SYMBOL = "GC=F"
TIMEFRAME = "1h"
CHECK_INTERVAL = 60
HISTORY_PERIOD = "30d"

last_processed = None
monitor_thread = None
thread_lock = threading.Lock()


# TELEGRAM XABAR YUBORISH
def send_telegram(message):
    if not BOT_TOKEN or not CHAT_ID:
        raise RuntimeError("BOT_TOKEN yoki CHAT_ID mavjud emas")

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    response = requests.post(
        url,
        json={
            "chat_id": CHAT_ID,
            "text": message
        },
        timeout=20
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(f"Telegram xatosi: {result}")


# OLTIN SHAMLARINI OLISH
def get_candles():
    df = yf.download(
        SYMBOL,
        period=HISTORY_PERIOD,
        interval=TIMEFRAME,
        progress=False,
        auto_adjust=False,
        threads=False
    )

    if df.empty:
        raise RuntimeError("Oltin ma'lumotlari kelmadi")

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df.index = pd.to_datetime(df.index, utc=True)
    df = df.sort_index()
    df = df[~df.index.duplicated(keep="last")]

    # Faqat to'liq yopilgan shamlarni olish
    now = pd.Timestamp.now(tz="UTC")
    df = df[
        df.index + pd.Timedelta(hours=1) <= now
    ]

    df = df.dropna(subset=["High", "Low"])

    if len(df) < 3:
        raise RuntimeError("Shamlar yetarli emas")

    return df


# OUTSIDE BAR SHARTI
def is_outside_bar(old_candle, new_candle):

    old_high = float(old_candle["High"])
    old_low = float(old_candle["Low"])

    new_high = float(new_candle["High"])
    new_low = float(new_candle["Low"])

    return (
        new_high > old_high
        and new_low < old_low
    )


# OXIRGI SIGNALNI TOPISH
def find_last_signal(df):

    last_signal_index = None

    for i in range(1, len(df)):
        old_candle = df.iloc[i - 1]
        new_candle = df.iloc[i]

        if is_outside_bar(old_candle, new_candle):
            last_signal_index = i

    return last_signal_index


# BOT ISHGA TUSHGANDA HISOBOT
def send_startup_report(df):

    signal_index = find_last_signal(df)

    if signal_index is None:

        message = (
            "OLTIN - 1 SOATLIK HISOBOT\n\n"
            "TradeMind Gold ishga tushdi.\n\n"
            "Oxirgi 30 kunlik tarixda "
            "Outside Bar topilmadi.\n\n"
            "Kuzatuv boshlandi."
        )

    else:

        candles_ago = len(df) - 1 - signal_index

        message = (
            "OLTIN - 1 SOATLIK HISOBOT\n\n"
            "TradeMind Gold ishga tushdi.\n\n"
            f"Oxirgi Outside Bar: {candles_ago} ta sham oldin.\n\n"
            "Kuzatuv boshlandi."
        )

    send_telegram(message)


# YANGI SHAMLARNI TEKSHIRISH
def monitor():

    global last_processed

    # Birinchi ma'lumot va Telegram hisobotini kutish
    while True:
        try:
            df = get_candles()

            send_startup_report(df)

            last_processed = df.index[-1]

            print("Boshlang'ich hisobot yuborildi")
            break

        except Exception as error:
            print("Boshlang'ich xato:", error)
            time.sleep(60)

    # Doimiy kuzatuv
    while True:

        try:
            time.sleep(CHECK_INTERVAL)

            df = get_candles()

            new_rows = df[df.index > last_processed]

            for candle_time, new_candle in new_rows.iterrows():

                previous_rows = df[df.index < candle_time]

                if previous_rows.empty:
                    continue

                old_candle = previous_rows.iloc[-1]

                if is_outside_bar(old_candle, new_candle):

                    message = (
                        "OLTIN - YANGI SIGNAL!\n\n"
                        "Vaqt oralig'i: 1 SOAT\n"
                        "Bozor: GC=F\n\n"
                        "Yangi sham yopildi.\n"
                        "Eski shamning tepa chegarasi "
                        "ham, pastki chegarasi ham olindi.\n\n"
                        "OUTSIDE BAR HOSIL BO'LDI!"
                    )

                    send_telegram(message)

                    print("Yangi signal yuborildi")

                last_processed = candle_time

        except Exception as error:

            print("Kuzatuv xatosi:", error)
            time.sleep(30)


# SERVER
@app.route("/")
def home():
    return "TradeMind Gold is running!"


@app.route("/health")
def health():
    return {
        "status": "running",
        "symbol": SYMBOL,
        "timeframe": TIMEFRAME
    }


# MONITORING THREAD
def start_monitor():

    global monitor_thread

    with thread_lock:

        if monitor_thread is None or not monitor_thread.is_alive():

            monitor_thread = threading.Thread(
                target=monitor,
                daemon=True
            )

            monitor_thread.start()


start_monitor()
                
