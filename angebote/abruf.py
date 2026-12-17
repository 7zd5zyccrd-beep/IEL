#!/usr/bin/env python3
"""Holt die Prospektangebote der eingestellten Märkte und schreibt angebote.json.

Nur die Webseiten der Märkte selbst, keine Vergleichsportale. Preise, die nur mit
App, Kundenkarte oder Bonusprogramm gelten, werden nicht übernommen.
Läuft ohne Zusatzpakete:  python3 angebote/abruf.py [ausgabe.json]

Welche Märkte: Umgebungsvariable MAERKTE (JSON, auf GitHub als Secret, damit keine Orte
im Repository stehen) oder die nicht eingecheckte Datei angebote/maerkte.json.
Aufbau siehe angebote/maerkte.beispiel.json.
Kaufland und Lidl: Lebensmittel stehen nur im Bild der Prospektseite. Die Seiten liest ein
Sprachmodell (Gemini, Schlüssel in GEMINI_API_KEY). Gelesene Prospekte werden in
<ausgabeordner>/gelesen/ zwischengespeichert und nicht erneut bezahlt.
"""
import base64
import concurrent.futures
import hashlib
import os
import datetime as dt
import gzip
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HIER = Path(__file__).resolve().parent
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")


def holen(url, roh=False):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept-Language": "de-DE,de;q=0.9", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=60) as r:
        daten = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            daten = gzip.decompress(daten)
    time.sleep(0.5)  # freundlich bleiben
    return daten if roh else daten.decode("utf-8", "replace")


def preis(text):
    """'2,49 €' / '1.99 €' / '1.99' -> 2.49; sonst None"""
    if not text:
        return None
    m = re.search(r"(\d+)[.,](\d{2})", html.unescape(str(text)))
    return float(m.group(1) + "." + m.group(2)) if m else None


def sauber(text):
    return re.sub(r"\s+", " ", html.unescape(str(text or ""))).strip()


# ---------------------------------------------------------------- Globus
def globus(markt):
    """Prospekt je Markt als pageitems.json: diese Woche und – sobald online – die nächste."""
    heute = dt.date.today()
    wochen = []
    for tage in (0, 7):
        j, w, _ = (heute + dt.timedelta(days=tage)).isocalendar()
        wochen.append(f"{j}{w:02d}")
    angebote, gesehen = [], set()
    for woche in wochen:
        url = f"https://www.globus.de/faltblatt_online/{woche}/{markt['markt']}/pageitems.json"
        try:
            daten = json.loads(holen(url))
        except Exception:
            continue  # nächste Woche noch nicht online
        for seite in daten.get("pages", []):
            for a in seite.get("articles") or []:
                p = preis(a.get("price"))          # normaler Prospektpreis
                if p is None:                       # nur Kartenpreis (mgprice) -> weglassen
                    continue
                titel = sauber(a.get("title"))
                schluessel = (a.get("article_id"), a.get("begin"), titel)
                if not titel or schluessel in gesehen:
                    continue
                gesehen.add(schluessel)
                zusatz = " · ".join(x for x in (sauber(a.get("menge")), sauber(a.get("subtitle"))) if x)
                angebote.append({"t": titel, "z": zusatz, "p": p,
                                 "s": preis(a.get("dsp")), "von": a.get("begin"), "bis": a.get("end")})
    return angebote


# ---------------------------------------------------------------- Aldi Nord
def aldi_nord(markt):
    """Angebotsseite (diese Woche) und Vorschau (nächste Woche); Daten stecken in __NEXT_DATA__."""
    produkte = {}

    def durch(o):
        if isinstance(o, dict):
            if "objectID" in o and "promotionPrices" in o:
                produkte.setdefault(o["objectID"], {}).update(o)
            for v in o.values():
                durch(v)
        elif isinstance(o, list):
            for v in o:
                durch(v)
        elif isinstance(o, str) and o[:1] in "{[" and len(o) > 50:
            try:
                durch(json.loads(o))
            except ValueError:
                pass

    for url in ("https://www.aldi-nord.de/angebote.html", "https://www.aldi-nord.de/angebote-vorschau.html"):
        seite = holen(url)
        m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', seite, re.S)
        if m:
            durch(json.loads(m.group(1)))
    angebote, gesehen = [], set()
    for p in produkte.values():
        titel = sauber(" ".join(x for x in (p.get("brandName"), p.get("name")) if x))
        zusatz = " · ".join(x for x in (sauber(p.get("salesUnit")), sauber(p.get("shortDescription"))) if x)
        for a in p.get("promotionPrices") or []:
            if a.get("priceValue") is None:
                continue
            schluessel = (p["objectID"], a.get("validFromLocalDate"))
            if schluessel in gesehen:
                continue
            gesehen.add(schluessel)
            statt = (a.get("strikePrice") or {}).get("strikePriceValue")
            angebote.append({"t": titel, "z": zusatz, "p": float(a["priceValue"]),
                             "s": float(statt) if statt else None,
                             "von": a.get("validFromLocalDate"), "bis": a.get("validUntilLocalDate")})
    return angebote


# ---------------------------------------------------------------- Penny
def penny(markt):
    """Übersicht der Wochenangebote. App-Preise ('Nur mit App') fallen weg.
    Die Seite nennt keine Daten, nur Abschnitte; 'Diese Woche' = Mo–Sa der laufenden Woche."""
    seite = holen("https://www.penny.de/angebote")
    heute = dt.date.today()
    montag = heute - dt.timedelta(days=heute.weekday())
    angebote, gesehen = [], set()
    for kachel in re.finditer(r'class="offer-tile__link" href="([^"]+)">\s*<span class="l-visually-hidden">(.*?)</span>',
                              seite, re.S):
        zeilen = [sauber(z) for z in kachel.group(2).split("\n") if sauber(z)]
        if len(zeilen) < 3 or any("Nur mit App" in z for z in zeilen) or zeilen[1].lower() != "angebotspreis":
            continue
        p = preis(zeilen[2])
        if p is None or kachel.group(1) in gesehen:
            continue
        gesehen.add(kachel.group(1))
        # Abschnittsüberschrift vor der Kachel: "ab Donnerstag" o. ä. verschiebt den Beginn
        davor = seite[max(0, kachel.start() - 20000):kachel.start()]
        marken = re.findall(r'category-bar__badge badge[^>]*>([^<]*)<', davor)
        beginn = montag
        if marken:
            w = marken[-1].lower()
            for tag, n in (("do", 3), ("fr", 4), ("sa", 5), ("mi", 2), ("di", 1)):
                if re.match(rf"(ab )?{tag}", w):
                    beginn = montag + dt.timedelta(days=n)
        angebote.append({"t": zeilen[0].rstrip(","), "z": "", "p": p, "s": None,
                         "von": beginn.isoformat(), "bis": (montag + dt.timedelta(days=5)).isoformat()})
    return angebote


# ---------------------------------------------------------------- Prospektbilder (Kaufland, Lidl)
LESEN = """Du liest eine Seite aus einem deutschen Supermarkt-Prospekt. Gib ausschließlich JSON zurück:
{"angebote":[{"marke":"","produkt":"","menge":"","grundpreis":"","preis":0.0,"normalpreis":null,"nur_mit_app":false,"von":null,"bis":null}]}
Regeln:
- preis ist der Preis, den JEDER ohne App, Kundenkarte oder Bonusprogramm zahlt.
- Preise mit "XTRA", "Kaufland Card", "Lidl Plus", "mit App", "App-Preis", "Coupon" o. ä. sind KEINE normalen Preise.
  Steht beim Artikel zusätzlich ein normaler Preis, nimm nur diesen (nur_mit_app=false) und lass den App-/Kartenpreis weg.
  Gibt es nur einen App-/Kartenpreis, setze nur_mit_app=true.
- normalpreis = durchgestrichener Preis / UVP / "statt", falls angegeben, sonst null.
- von/bis als JJJJ-MM-TT, wenn auf der Seite ein Zeitraum steht (Jahr: %(jahr)s), sonst null.
- Jeden Artikel nur einmal. Nichts erfinden; Unleserliches weglassen. Seiten ohne Angebote: {"angebote":[]}"""

# Seiten, die sicher keine Lebensmittel-/Drogerie-Angebote ohne App enthalten (nach der Seitenbeschreibung)
NICHT_LESEN = re.compile(
    r"feuerwerk|spielzeug|lego|plüsch|puppe|bekleidung|mode\b|familienmode|textil|elektronik|gaming|kamera|"
    r"haushaltsgeräte|küchengeräte|küchenkleingeräte|küchenmaschine|werkzeug|parkside|silvercrest|adventskalender|"
    r"fanartikel|gesellschaftsspiel|puzzle|geschenkidee|kaufland card|kaufland-app|lidl plus|app-vorteil|"
    r"coupon|gewinnspiel|kostüm|rennbahn|disney|harry potter|barbie|minecraft|partyspiel|party-gadget|"
    r"rückseite|reise|möbel|garten|baumarkt|pflanzen und blumen|tarif", re.I)


def gemini(bild, jahr):
    schluessel = os.environ.get("GEMINI_API_KEY")
    if not schluessel:
        raise RuntimeError("GEMINI_API_KEY fehlt")
    modell = os.environ.get("GEMINI_MODELL", "gemini-flash-latest")
    body = {"contents": [{"parts": [{"text": LESEN % {"jahr": jahr}},
                                    {"inline_data": {"mime_type": "image/jpeg",
                                                     "data": base64.b64encode(bild).decode()}}]}],
            "generationConfig": {"response_mime_type": "application/json", "temperature": 0}}
    for versuch in range(4):
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{modell}:generateContent",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": schluessel})
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                antwort = json.load(r)
            text = antwort["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text).get("angebote", [])
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, KeyError, ValueError) as f:
            if versuch == 3:
                raise RuntimeError(f"Sprachmodell: {f}") from f
            time.sleep(10 * (versuch + 1))
    return []


def prospekt_lesen(kennung, region, cache):
    """Ein Prospekt der Schwarz-Gruppe (Lidl/Kaufland): Seitenbilder lesen lassen, Ergebnis zwischenspeichern."""
    datei = cache / (hashlib.sha1(f"{kennung}|{region}".encode()).hexdigest()[:16] + ".json")
    if datei.exists():
        return json.loads(datei.read_text("utf-8"))["angebote"]
    daten = json.loads(holen(f"https://endpoints.leaflets.schwarz/v4/flyer?flyer_identifier={kennung}&region_id={region}"))
    f = daten.get("flyer") or {}
    if not f.get("pages"):
        return None
    von, bis = f.get("offerStartDate"), f.get("offerEndDate")
    jahr = (von or dt.date.today().isoformat())[:4]
    seiten = [s for s in f["pages"] if not NICHT_LESEN.search(s.get("altText") or "")]

    def eine(seite):
        bild = holen(seite.get("zoom") or seite["image"], roh=True)
        return gemini(bild, jahr)

    angebote, gesehen = [], set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for liste in pool.map(eine, seiten):
            for a in liste:
                if a.get("nur_mit_app") or a.get("preis") in (None, 0):
                    continue
                marke, produkt = sauber(a.get("marke")), sauber(a.get("produkt"))
                titel = produkt if marke.lower() in produkt.lower() else sauber(f"{marke} {produkt}")
                schluessel = (titel.lower(), sauber(a.get("menge")).lower())
                if not titel or schluessel in gesehen:
                    continue
                gesehen.add(schluessel)
                zusatz = " · ".join(x for x in (sauber(a.get("menge")), sauber(a.get("grundpreis"))) if x)
                angebote.append({"t": titel, "z": zusatz, "p": float(a["preis"]),
                                 "s": float(a["normalpreis"]) if a.get("normalpreis") else None,
                                 "von": a.get("von") or von, "bis": a.get("bis") or bis})
    cache.mkdir(parents=True, exist_ok=True)
    datei.write_text(json.dumps({"bis": bis, "angebote": angebote}, ensure_ascii=False), "utf-8")
    return angebote


def kaufland(markt, cache):
    """Filiale (z. B. DE1234) -> Filialseite -> Prospekt-Kennungen (KDZ = Hauptprospekt), aktuelle und kommende."""
    info = json.loads(holen(f"https://filiale.kaufland.de/.klstorebygeo.storeName={markt['markt']}.json"))
    seite = holen(f"https://filiale.kaufland.de/service/filiale/{info['friendlyUrl']}.html")
    kennungen = sorted(set(re.findall(r"leaflets\.kaufland\.com/de-DE/(DE_de_KDZ\d*_\d+_D\d+-P)/ar/(\d+)", seite)))
    if not kennungen:
        raise RuntimeError("kein Prospekt auf der Filialseite")
    angebote = []
    for kennung, region in kennungen:
        angebote += prospekt_lesen(kennung, region, cache) or []
    return angebote


def lidl(markt, cache):
    """Aktionsprospekte von lidl.de (diese und kommende Woche); Kennung enthält den Zeitraum."""
    seite = holen("https://www.lidl.de/c/online-prospekte/s10005610")
    heute = dt.date.today()
    angebote = []
    for kennung in sorted(set(re.findall(r"/l/prospekte/(aktionsprospekt-(\d\d)-(\d\d)-(\d{4})-(\d\d)-(\d\d)-(\d{4})-[0-9a-f]+)/", seite))):
        k, t1, m1, j1, t2, m2, j2 = kennung
        anfang, ende = dt.date(int(j1), int(m1), int(t1)), dt.date(int(j2), int(m2), int(t2))
        if ende >= heute and anfang <= heute + dt.timedelta(days=13):
            angebote += prospekt_lesen(k, "0", cache) or []
    return angebote


KETTEN = {"globus": globus, "aldi-nord": aldi_nord, "penny": penny, "kaufland": kaufland, "lidl": lidl}
MIT_CACHE = {"kaufland", "lidl"}


def main():
    ziel = Path(sys.argv[1]) if len(sys.argv) > 1 else HIER / "angebote.json"
    cache = ziel.parent / "gelesen"
    roh = os.environ.get("MAERKTE") or (HIER / "maerkte.json").read_text("utf-8")
    einstellung = json.loads(roh)
    alt = {}
    if ziel.exists():  # bei einem Fehler die letzten guten Daten dieses Marktes behalten
        try:
            vorher = json.loads(ziel.read_text("utf-8"))
            for m in vorher.get("maerkte", []):
                alt[m["id"]] = (m, [a for a in vorher.get("angebote", []) if a.get("m") == m["id"]])
        except ValueError:
            pass
    heute = dt.date.today().isoformat()
    maerkte, angebote = [], []
    for m in einstellung["maerkte"]:
        # Kennung ohne Filialnummer oder Ort: die Datei ist öffentlich
        mid = m["kette"] + (f"-{sum(1 for x in maerkte if x['kette'] == m['kette']) + 1}"
                            if sum(1 for x in einstellung["maerkte"] if x["kette"] == m["kette"]) > 1 else "")
        eintrag = {"id": mid, "name": m["name"], "kette": m["kette"]}
        try:
            liste = KETTEN[m["kette"]](m, cache) if m["kette"] in MIT_CACHE else KETTEN[m["kette"]](m)
            if not liste:
                raise RuntimeError("keine Angebote gefunden")
            liste = [dict(a, m=mid) for a in liste if (a.get("bis") or heute) >= heute]
            eintrag.update(stand=dt.datetime.now().isoformat(timespec="minutes"), anzahl=len(liste), fehler=None)
            angebote += liste
        except Exception as f:  # noqa: BLE001 – ein Markt darf die anderen nicht aufhalten
            print(f"{mid}: {f}", file=sys.stderr)
            fruehere, liste = alt.get(mid, ({}, []))
            liste = [a for a in liste if (a.get("bis") or heute) >= heute]
            eintrag.update(stand=fruehere.get("stand"), anzahl=len(liste), fehler=str(f)[:200])
            angebote += liste
        maerkte.append(eintrag)
        print(f"{mid}: {eintrag['anzahl']} Angebote" + (f" (Fehler: {eintrag['fehler']})" if eintrag["fehler"] else ""))
    if cache.exists():  # Zwischenstände abgelaufener Prospekte wegräumen
        for d in cache.glob("*.json"):
            try:
                if (json.loads(d.read_text("utf-8")).get("bis") or "9999") < heute:
                    d.unlink()
            except ValueError:
                d.unlink()
    ausgabe = {"stand": dt.datetime.now().isoformat(timespec="minutes"), "maerkte": maerkte, "angebote": angebote}
    ziel.write_text(json.dumps(ausgabe, ensure_ascii=False, separators=(",", ":")), "utf-8")


if __name__ == "__main__":
    main()
