"""Boersen-Monitor, Version 1 (Testbetrieb, nur Papiergeld, keine Orders)."""
import json, os, time, urllib.parse, urllib.request

# ---------- Einstellungen ----------
WATCHLIST = {
    "VWCE.DE": "ETF FTSE All-World",
    "SAP.DE": "SAP",
    "AAPL": "Apple",
    "BTC-EUR": "Bitcoin",
    "ETH-EUR": "Ethereum",
    "EURUSD=X": "Euro/Dollar",
    "GC=F": "Gold",
}
KAPITAL = 10000          # Spielgeld
RISIKO = 0.01            # max. 1 % Verlust je Idee
MAX_ANTEIL = 0.20        # max. 20 % Kapital je Position
MAX_OFFEN = 4
KOSTEN = 0.002           # 0,2 % Gebuehren/Spread je Kauf+Verkauf
STATE = "state.json"


# ---------- Daten-Agent ----------
def daten_agent(symbol):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(symbol) + "?interval=15m&range=1mo")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        res = json.load(r)["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    jetzt = time.time()
    return [
        {"t": t, "o": o, "h": h, "l": l, "c": c}
        for t, o, h, l, c in zip(res["timestamp"], q["open"], q["high"], q["low"], q["close"])
        if None not in (o, h, l, c) and t + 900 <= jetzt   # nur fertige Kerzen
    ]


# ---------- Chart-Agent ----------
def sma(werte, n):
    return sum(werte[-n:]) / n

def rsi(werte, n=14):
    d = [b - a for a, b in zip(werte[-n - 1:-1], werte[-n:])]
    plus = sum(x for x in d if x > 0)
    minus = -sum(x for x in d if x < 0)
    return 50 if plus + minus == 0 else 100 * plus / (plus + minus)

def chart_agent(kerzen):
    c = [k["c"] for k in kerzen]
    if len(c) < 51:
        return None
    kreuzt_hoch = sma(c[:-1], 20) <= sma(c[:-1], 50) and sma(c, 20) > sma(c, 50)
    r = rsi(c)
    if not (kreuzt_hoch and r < 70):
        return None
    spanne = sum(k["h"] - k["l"] for k in kerzen[-14:]) / 14
    if spanne <= 0:
        return None
    return {"kurs": c[-1], "rsi": r, "stop": c[-1] - 2 * spanne,
            "ziel": c[-1] + 3 * spanne, "t": kerzen[-1]["t"]}


# ---------- Risiko-Agent ----------
def risiko_agent(signal, offen):
    if len(offen) >= MAX_OFFEN:
        return 0
    verlust_je_stueck = signal["kurs"] - signal["stop"] + signal["kurs"] * KOSTEN
    return min(KAPITAL * RISIKO / verlust_je_stueck * signal["kurs"],
               KAPITAL * MAX_ANTEIL)      # Einsatz in Geld


# ---------- Hauptagent ----------
def melden(text):
    print(text)
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if token and chat:
        daten = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
        urllib.request.urlopen(
            f"https://api.telegram.org/bot{token}/sendMessage", daten, timeout=20)

def pruefe_ausstieg(pos, kerzen):
    for k in kerzen:
        if k["t"] <= pos["t"]:
            continue
        if k["l"] <= pos["stop"]:          # im Zweifel zuerst der Stop
            return min(pos["stop"], k["o"]), "Stop"   # Kurssprung beachten
        if k["h"] >= pos["ziel"]:
            return pos["ziel"], "Ziel"
    return None

def lauf(state, holen=daten_agent):
    offen, fehler = state["offen"], []
    for symbol, name in WATCHLIST.items():
        try:
            kerzen = holen(symbol)
            if symbol in offen:
                aus = pruefe_ausstieg(offen[symbol], kerzen)
                if aus:
                    pos = offen.pop(symbol)
                    gv = pos["einsatz"] * (aus[0] / pos["kurs"] - 1 - KOSTEN)
                    state["ergebnis"] += gv
                    state["anzahl"] += 1
                    melden(f"TEST-VERKAUF {name}: {aus[1]} erreicht, {gv:+.2f}. "
                           f"Gesamt: {state['ergebnis']:+.2f} aus {state['anzahl']} Trades")
                continue
            if not kerzen or time.time() - kerzen[-1]["t"] > 3600:
                continue                   # Markt zu oder Daten veraltet
            s = chart_agent(kerzen)
            if not s or state["gesehen"].get(symbol) == s["t"]:
                continue
            einsatz = risiko_agent(s, offen)
            if einsatz:
                state["gesehen"][symbol] = s["t"]
                offen[symbol] = {**s, "einsatz": einsatz}
                melden(f"TEST-KAUF {name} ({symbol})\nKurs {s['kurs']:.4f}\n"
                       f"Stop {s['stop']:.4f}\nZiel {s['ziel']:.4f}\n"
                       f"Einsatz {einsatz:.0f}\nGrund: SMA20 kreuzt SMA50, RSI {s['rsi']:.0f}")
        except Exception as e:
            fehler.append(f"{symbol}: {type(e).__name__}")
    if fehler:
        print("Fehler:", ", ".join(fehler))
        if len(fehler) == len(WATCHLIST):
            raise SystemExit("Keine Daten abrufbar")
    return state

if __name__ == "__main__":
    state = {"offen": {}, "gesehen": {}, "ergebnis": 0.0, "anzahl": 0}
    if os.path.exists(STATE):
        with open(STATE) as f:
            state = json.load(f)
    if os.getenv("TESTNACHRICHT") == "true":
        melden("Test: Dein Boersen-Monitor ist verbunden.")
    lauf(state)
    with open(STATE, "w") as f:
        json.dump(state, f, indent=1)
