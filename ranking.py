"""5 staerkste und 5 schwaechste Werte (6 Monate), auf Wunsch mit Rueckblick-Test."""
import datetime as dt, json, os, urllib.parse, urllib.request
from melder import senden

ETF_WELT = "EUNL.DE"
LISTE = ("EUNL.DE SXR8.DE SXRV.DE EXS1.DE EXSA.DE IS3N.DE 4GLD.DE EXV1.DE EXV3.DE EXV4.DE "
         "SAP.DE SIE.DE ALV.DE DTE.DE MBG.DE BMW.DE BAS.DE MUV2.DE RHM.DE ASML.AS "
         "MC.PA AAPL MSFT NVDA AMZN GOOGL META TSLA JPM KO").split()
KOSTEN = 0.002


def holen(symbol):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(symbol) + "?interval=1d&range=10y")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.load(r)["chart"]["result"][0]
    ind = res["indicators"]
    kurse = ind.get("adjclose", [{}])[0].get("adjclose") or ind["quote"][0]["close"]
    heute = dt.datetime.now(dt.timezone.utc).date()
    reihe = {}
    for t, c in zip(res["timestamp"], kurse):
        tag = dt.datetime.fromtimestamp(t + res["meta"].get("gmtoffset", 0), dt.timezone.utc).date()
        if c and tag < heute:
            reihe[tag] = c
    return res["meta"].get("shortName") or symbol, reihe


def rangliste(daten):
    werte = []
    for symbol, (name, reihe) in daten.items():
        letzter = max(reihe)
        alt = [t for t in reihe if t <= letzter - dt.timedelta(days=182)]
        if alt:
            werte.append((100 * (reihe[letzter] / reihe[max(alt)] - 1), name, symbol))
    werte.sort(reverse=True)
    zeile = lambda w: f"{w[0]:+.0f} %  {w[1]} ({w[2]})"
    return "\n".join([f"STÄRKE-RANGLISTE, 6 Monate ({len(werte)} Werte)", "", "Stärkste:"]
                     + [zeile(w) for w in werte[:5]] + ["", "Schwächste:"]
                     + [zeile(w) for w in werte[-5:]])


def kennzahlen(renditen):
    stand = hoch = 1.0
    rueckgang = 0.0
    for r in renditen:
        stand *= 1 + r
        hoch = max(hoch, stand)
        rueckgang = max(rueckgang, 1 - stand / hoch)
    return f"{100 * (stand - 1):+.0f} % (größter Rückgang {100 * rueckgang:.0f} %)"


def rueckblick(daten):
    """Jeden Monat die 5 staerksten der letzten 6 Monate halten."""
    monate = {s: {(t.year, t.month): r[t] for t in sorted(r)} for s, (_, r) in daten.items()}
    heute = dt.date.today()
    achse = sorted({m for r in monate.values() for m in r if m < (heute.year, heute.month)})
    regel, alle, etf, vorher = [], [], [], set()
    for i in range(6, len(achse) - 1):
        start, jetzt, danach = achse[i - 6], achse[i], achse[i + 1]
        moeglich = [s for s, r in monate.items() if start in r and jetzt in r and danach in r]
        if len(moeglich) < 10 or ETF_WELT not in moeglich:
            continue
        top = sorted(moeglich, key=lambda s: monate[s][jetzt] / monate[s][start], reverse=True)[:5]
        folge = {s: monate[s][danach] / monate[s][jetzt] - 1 for s in moeglich}
        neu = len(set(top) - vorher) / 5
        vorher = set(top)
        regel.append(sum(folge[s] for s in top) / 5 - neu * KOSTEN)
        alle.append(sum(folge.values()) / len(folge))
        etf.append(folge[ETF_WELT])
    if not regel:
        return "Rückblick: zu wenig Daten"
    k = int(0.7 * len(regel))
    text = [f"RÜCKBLICK, {len(regel)} Monate, ohne Steuern"]
    for titel, a, b in (("Frühere 70 %", 0, k), ("Letzte 30 %", k, len(regel))):
        text += ["", titel, "Top-5-Regel: " + kennzahlen(regel[a:b]),
                 "Alle gleich: " + kennzahlen(alle[a:b]),
                 "Welt-ETF halten: " + kennzahlen(etf[a:b])]
    return "\n".join(text)


if __name__ == "__main__":
    daten, fehler = {}, []
    for symbol in LISTE:
        try:
            name, reihe = holen(symbol)
            if reihe:
                daten[symbol] = (name, reihe)
        except Exception as e:
            fehler.append(symbol)
            print("Fehler:", symbol, type(e).__name__)
    if not daten:
        raise SystemExit("Keine Daten abrufbar")
    senden(rangliste(daten) + ("\n\nNicht abrufbar: " + ", ".join(fehler) if fehler else ""))
    if os.getenv("RUECKBLICK") == "true":
        senden(rueckblick(daten))
