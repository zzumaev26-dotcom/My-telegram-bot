
import os
import time
import requests
import yfinance as yf
import pandas as pd
from flask import Flask
import threading

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

SYMBOL = "GC=F"
CHECK_INTERVAL = 60

last_signal = None

def send_message(message):
    if not BOT_TOKEN or not CHAT_ID:
        print("BOT_TOKEN yoki CHAT_ID sozlanmagan")
        return

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    try:
        response = requests.post(
            url,
            data={"chat_id": CHAT_ID, "text": message},
            timeout=15
        )
        response.raise_for_status()
    except Exception as e:
        print("Telegram xatosi:", e)


def get_candles():
    df = yf.download(
        SYMBOL,
        period="30d",
        interval="1h",
        progress=False,
        auto_adjust=False
    )

    if df.empty:
        raise ValueError("Narx ma'lumoti yo'q")

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df = df[["Open", "High", "Low", "Close"]].dropna()

    # Faqat yopilgan shamlarni olish
    now = pd.Timestamp.now(tz="UTC")

    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    else:
        df.index = df.index.tz_convert("UTC")

    df = df[df.index + pd.Timedelta(hours=1) <= now]

    return df


def detect_engulfing(df):
    if len(df) < 2:
        return None

    old = df.iloc[-2]
    new = df.iloc[-1]

    # BUY: yangi yashil sham eski qizil
    # sham tanasini to'liq qoplaydi
    bullish = (
        old["Close"] < old["Open"]
        and new["Close"] > new["Open"]
        and new["Open"] <= old["Close"]
        and new["Close"] >= old["Open"]
    )

    # SELL: yangi qizil sham eski yashil
    # sham tanasini to'liq qoplaydi
    bearish = (
        old["Close"] > old["Open"]
        and new["Close"] < new["Open"]
        and new["Open"] >= old["Close"]
        and new["Close"] <= old["Open"]
    )

    if bullish:
        return "BUY"

    if bearish:
        return "SELL"

    return None


def analyze():
    global last_signal

    df = get_candles()
    signal = detect_engulfing(df)

    if signal is None:
        return

    candle_time = str(df.index[-1])

    if last_signal == candle_time:
        return

    last_signal = candle_time

    price = float(df.iloc[-1]["Close"])

    message = (
        "🤖 TRADEMIND AI\n\n"
        "🟡 GOLD FUTURES (GC=F)\n"
        "⏰ Timeframe: H1\n"
        f"📊 Signal: {signal}\n"
        f"💰 Price: {price:.2f}\n"
        f"🕯 Pattern: {'Bullish' if signal == 'BUY' else 'Bearish'} Engulfing\n"
        f"🕒 Candle: {candle_time}\n\n"
        "⚠️ Signal tasdiqlashni talab qiladi."
    )

    send_message(message)
    print(message)


def main():
    print("TradeMind AI started")

    while True:
        try:
            analyze()
        except Exception as e:
            print("Error:", e)

        time.sleep(CHECK_INTERVAL)


app = Flask(__name__)

@app.route("/")
def home():
    return "TradeMind AI is running!"


if __name__ == "__main__":
    threading.Thread(target=main, daemon=True).start()

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
