"""Prueft die Regel aus monitor.py an den letzten 60 Tagen (15-Minuten-Kerzen)."""
import json, time, urllib.parse, urllib.request
import monitor as m


def holen(symbol):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(symbol) + "?interval=15m&range=60d")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    return [{"t": t, "o": o, "h": h, "l": l, "c": c}
            for t, o, h, l, c in zip(res["timestamp"], q["open"], q["high"],
                                     q["low"], q["close"])
            if None not in (o, h, l, c) and t + 900 <= time.time()]


def simuliere(daten):
    """Alle Werte gemeinsam in zeitlicher Reihenfolge, wie im echten Betrieb."""
    ablauf = sorted((k["t"], s, i) for s, ks in daten.items() for i, k in enumerate(ks))
    offen, trades = {}, []
    for _, symbol, i in ablauf:
        kerzen = daten[symbol]
        if symbol in offen:
            aus = m.pruefe_ausstieg(offen[symbol], [kerzen[i]])
            if aus:
                pos = offen.pop(symbol)
                brutto = pos["einsatz"] * (aus[0] / pos["kurs"] - 1)
                trades.append((symbol, brutto, brutto - pos["einsatz"] * m.KOSTEN))
            continue
        signal = m.chart_agent(kerzen[max(0, i - 99):i + 1])
        if signal:
            einsatz = m.risiko_agent(signal, offen)
            if einsatz:
                offen[symbol] = {**signal, "einsatz": einsatz}
    return trades, len(offen)


def bericht(daten, trades, offen):
    netto = [t[2] for t in trades]
    stand = hoch = rueckgang = 0
    for g in netto:
        stand += g
        hoch = max(hoch, stand)
        rueckgang = max(rueckgang, hoch - stand)
    text = ["BACKTEST, letzte 60 Tage, Spielgeld " + str(m.KAPITAL)]
    for s, ks in daten.items():
        eigene = [t[2] for t in trades if t[0] == s]
        text.append(f"{m.WATCHLIST.get(s, s)}: {len(eigene)} Trades, {sum(eigene):+.0f} "
                    f"(Kurs selbst {100 * (ks[-1]['c'] / ks[0]['c'] - 1):+.1f} %)")
    quote = 100 * sum(g > 0 for g in netto) / len(netto) if netto else 0
    halten = m.KAPITAL * sum(ks[-1]["c"] / ks[0]["c"] - 1 for ks in daten.values()) / len(daten)
    text += [f"\nTrades: {len(trades)}, davon im Plus: {quote:.0f} %",
             f"Ergebnis ohne Gebuehren: {sum(t[1] for t in trades):+.0f}",
             f"Ergebnis mit Gebuehren: {sum(netto):+.0f}",
             f"Groesster Rueckgang: {rueckgang:.0f}",
             f"Zum Vergleich nur kaufen und halten: {halten:+.0f}",
             f"Noch offen (nicht mitgezaehlt): {offen}"]
    return "\n".join(text)


if __name__ == "__main__":
    daten = {}
    for symbol in m.WATCHLIST:
        try:
            kerzen = holen(symbol)
            if kerzen:
                daten[symbol] = kerzen
        except Exception as e:
            print("Fehler:", symbol, type(e).__name__)
    if not daten:
        raise SystemExit("Keine Daten abrufbar")
    m.melden(bericht(daten, *simuliere(daten)))
