"""Vergleicht Varianten der Regel: Stunden-/Tageskerzen, mit/ohne Trendfilter."""
import json, time, urllib.parse, urllib.request
import monitor as m

ZEITRAEUME = [("Stunden, 2 Jahre", "1h", "730d", 3600),
              ("Tage, 10 Jahre", "1d", "10y", 86400)]


def holen(symbol, intervall, spanne, sekunden):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(symbol) + f"?interval={intervall}&range={spanne}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.load(r)["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    return [{"t": t, "o": o, "h": h, "l": l, "c": c}
            for t, o, h, l, c in zip(res["timestamp"], q["open"], q["high"],
                                     q["low"], q["close"])
            if None not in (o, h, l, c) and t + sekunden <= time.time()]


def simuliere(daten, trendfilter):
    ablauf = sorted((k["t"], s, i) for s, ks in daten.items() for i, k in enumerate(ks))
    offen, trades = {}, []
    for _, symbol, i in ablauf:
        kerzen = daten[symbol]
        if symbol in offen:
            aus = m.pruefe_ausstieg(offen[symbol], [kerzen[i]])
            if aus:
                pos = offen.pop(symbol)
                gv = pos["einsatz"] * (aus[0] / pos["kurs"] - 1 - m.KOSTEN)
                trades.append((pos["t"], gv))
            continue
        if i < 199:
            continue                      # gleicher Start fuer alle Varianten
        signal = m.chart_agent(kerzen[i - 99:i + 1])
        if not signal:
            continue
        if trendfilter and signal["kurs"] <= m.sma([k["c"] for k in kerzen[i - 199:i + 1]], 200):
            continue
        einsatz = m.risiko_agent(signal, offen)
        if einsatz:
            offen[symbol] = {**signal, "einsatz": einsatz}
    return trades


def kennzahlen(trades):
    if not trades:
        return "keine Trades"
    g = [x[1] for x in trades]
    stand = hoch = rueckgang = 0
    for x in g:
        stand += x
        hoch = max(hoch, stand)
        rueckgang = max(rueckgang, hoch - stand)
    return (f"{sum(g):+.0f} | {len(g)} Trades | {100 * sum(x > 0 for x in g) / len(g):.0f} % im Plus"
            f" | Rueckgang {rueckgang:.0f}")


if __name__ == "__main__":
    text = ["VARIANTEN-TEST, nach Gebuehren, Spielgeld " + str(m.KAPITAL)]
    for titel, intervall, spanne, sekunden in ZEITRAEUME:
        daten = {}
        for symbol in m.WATCHLIST:
            try:
                kerzen = holen(symbol, intervall, spanne, sekunden)
                if len(kerzen) > 200:
                    daten[symbol] = kerzen
            except Exception as e:
                print("Fehler:", symbol, type(e).__name__)
        if not daten:
            text.append(f"\n{titel}: keine Daten")
            continue
        start = min(k[0]["t"] for k in daten.values())
        ende = max(k[-1]["t"] for k in daten.values())
        grenze = start + 0.7 * (ende - start)
        for name, filt in (("ohne Trendfilter", False), ("mit Trendfilter", True)):
            trades = simuliere(daten, filt)
            text += [f"\n{titel}, {name} ({len(daten)} Werte)",
                     "Entwicklung: " + kennzahlen([t for t in trades if t[0] < grenze]),
                     "Kontrolle:   " + kennzahlen([t for t in trades if t[0] >= grenze])]
    if len(text) == 1 or all("keine Daten" in z for z in text[1:]):
        raise SystemExit("Keine Daten abrufbar")
    m.melden("\n".join(text))
