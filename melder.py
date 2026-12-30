"""Taeglicher Info-Melder: Kurse, Trend, starke Bewegungen. Keine Kaufempfehlungen."""
import datetime as dt, json, os, urllib.parse, urllib.request

WERTE = {
    "VWCE.DE": "ETF FTSE All-World",
    "SAP.DE": "SAP",
    "AAPL": "Apple",
    "BTC-EUR": "Bitcoin",
    "ETH-EUR": "Ethereum",
    "EURUSD=X": "Euro/Dollar",
    "GC=F": "Gold",
}


def holen(symbol):
    """Abgeschlossene Tageskurse als Liste (Datum, Schlusskurs)."""
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(symbol) + "?interval=1d&range=2y")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)["chart"]["result"][0]
    versatz = res["meta"].get("gmtoffset", 0)
    heute = dt.datetime.now(dt.timezone.utc).date()
    reihe = []
    for t, c in zip(res["timestamp"], res["indicators"]["quote"][0]["close"]):
        tag = dt.datetime.fromtimestamp(t + versatz, dt.timezone.utc).date()
        if c is not None and tag < heute:
            reihe.append((tag, c))
    return reihe


def seit(reihe, tage):
    ziel = reihe[-1][0] - dt.timedelta(days=tage)
    alt = [c for tag, c in reihe if tag <= ziel]
    return 100 * (reihe[-1][1] / alt[-1] - 1)


def bewerten(name, reihe):
    c = [x[1] for x in reihe]
    kurs, s50, s200 = c[-1], sum(c[-50:]) / 50, sum(c[-200:]) / 200
    if kurs > s200 and s50 > s200:
        trend = "📈 aufwärts"
    elif kurs < s200 and s50 < s200:
        trend = "📉 abwärts"
    else:
        trend = "➡️ gemischt"
    bewegungen = [abs(b / a - 1) for a, b in zip(c[-62:-2], c[-61:-1])]
    tag = c[-1] / c[-2] - 1
    stark = abs(tag) > 2 * sum(bewegungen) / len(bewegungen)
    zahl = f"{kurs:.4f}" if kurs < 10 else f"{kurs:.2f}"
    text = (f"{name}: {zahl} (Stand {reihe[-1][0]:%d.%m.})\n"
            f"Tag {100 * tag:+.1f} % | Woche {seit(reihe, 7):+.1f} % | Monat {seit(reihe, 30):+.1f} %\n"
            f"Trend: {trend}")
    if stark:
        text += "\n⚠️ Ungewöhnlich starke Bewegung"
    return text


def senden(text):
    print(text)
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if token and chat:
        daten = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
        urllib.request.urlopen(
            f"https://api.telegram.org/bot{token}/sendMessage", daten, timeout=20)


if __name__ == "__main__":
    teile, fehler = ["TAGESÜBERBLICK"], []
    for symbol, name in WERTE.items():
        try:
            teile.append(bewerten(name, holen(symbol)))
        except Exception as e:
            fehler.append(name)
            print("Fehler:", symbol, type(e).__name__)
    if fehler:
        teile.append("Nicht abrufbar: " + ", ".join(fehler))
    senden("\n\n".join(teile))
    if len(fehler) == len(WERTE):
        raise SystemExit("Keine Daten abrufbar")
