# Notizen zur Weiterarbeit

Stand: v0.20 · 07.10.2026. Was sich geändert hat, steht in der Änderungsliste oben in `index.html`.

## Noch auf dem iPhone zu prüfen
- Bildschirm bleibt an, solange der Zettel offen ist (Wake Lock; als Home-Bildschirm-App erst ab iOS 18.4 zu erwarten).
- Zoom-Sperre (Zwei-Finger und Doppeltipp).
- Diktieren über die Tastatur: schreibt iOS Zahlen als Ziffern oder Wörter, kommen „und“/Kommas wie erwartet?
- Teilen-Menü beim „Zettel teilen“.
- Dunkelmodus auf dem Gerät.
- Falls „+ Laden“ oder der gelernte Weg nicht speichern: Firebase-Regeln für `haushalte/<uid>/einstellungen/laeden`, `…/standardname` und `…/wege` prüfen.

## Startablauf und Verbindung (seit v0.19/v0.20)
- Das Schloss ist im HTML ausgeblendet. `start()` zeigt bei gesetztem Merker (`einkauf.angemeldet`) und vorhandener Kopie (`einkauf.spiegel`) sofort die App, sonst das Schloss. Das Schloss kommt erst, wenn `onAuthStateChanged` keinen Nutzer meldet.
- `appZeigen()` tut nichts, wenn die App schon sichtbar ist (sonst springt der Reiter zurück).
- `schreibsperre()` sperrt auch, solange `BASIS` leer ist (SDK geladen, Anmeldung noch nicht bestätigt). Sonst würde an die Wurzel der Datenbank geschrieben.
- `F.set/update/remove` sind über `mitgezaehlt()` gezählt. Der Streifen „Keine Verbindung“ erscheint nur, wenn keine Verbindung besteht und Schreibvorgänge offen sind (`wartehinweisPruefen()`). Beim Start gibt es keinen Hinweis, nur den orangen Punkt.
- Vom Nutzer auf dem iPhone bestätigt.
- Möglicher Feinschliff: In der ersten Sekunde nach dem Start (bis Firebase geladen und angemeldet ist) bekommt eine Aktion „Ohne Verbindung nicht änderbar.“ Man könnte solche Aktionen stattdessen zurückhalten und danach ausführen.

## Offene Ideen (noch nicht umgesetzt)
- Vorlagen („Grillabend“, „Frühstück“) mit einem Tipp auf den Zettel.
- Knopf „Alle fälligen notieren“.
- Neues vom anderen Haushaltsmitglied markieren.
- Preise und ungefähre Summe.
- „War aus“: Artikel bleibt ohne Kauf auf dem Zettel, mit Vermerk.
- Datensicherung als Datei (Export/Import).
- Verworfen nach Abwägung: Wischen zum Abhaken, Long Press zum Abhaken.
  Falls versehentliches Abhaken doch vorkommt: nur das Kästchen links hakt ab.

## Daten in Firebase (unter `haushalte/<uid>/`)
- `artikel/<id>`: Änderungen am Grundstock und eigene Artikel (`n, g, e, m, kaeufe, zuletzt, letzte, aus …`).
- `zettel/<id>`: `menge, einheit, ab, abT, notiz, t`.
- `einstellungen/gruppen`: Gruppenfolge des ersten Ladens; `standardname`: dessen Name.
- `einstellungen/laeden/<id>`: weitere Läden `{n, gruppen}`.
- `einstellungen/wege/<laden|standard>`: letzte 12 Einkäufe als Gruppenfolge (Abhak-Reihenfolge).
- Welcher Laden aktiv ist, merkt sich jedes Gerät (`localStorage: einkauf.laden`).

## Idee: Preisvergleich über Prospektangebote (Stand Dezember 2026, noch nicht umgesetzt)
Ein Knopf auf dem Zettel, etwa „Wo ist es günstig?“, zeigt, wo der Einkauf diese oder nächste Woche am günstigsten ist.
Quelle sind nur die Webseiten und Prospekte der Märkte selbst, keine Vergleichsportale.
Nur übliche Prospektangebote zählen, App-Coupons und Kundenkarten (Lidl Plus, Kaufland Card, Payback …) nicht.

- **Technik:** Der Browser darf fremde Seiten nicht auslesen (CORS). Deshalb braucht es einen Helfer außerhalb der App:
  bevorzugt einen geplanten Ablauf in GitHub Actions (kostenlos, z. B. Sa/So), sonst Firebase Cloud Functions (Blaze-Tarif).
  Er legt die Angebote in Firebase ab, die App liest sie nur.
- **Märkte:** einmal einrichten, also Postleitzahl eingeben und Filialen über die Filialsuche der Ketten ankreuzen.
  Danach wird nur noch für diese Filialen gesucht. Postleitzahl und Filialen stehen nicht im Repository (GitHub-Secret `MAERKTE`).
  Infrage kommen: Kaufland, Globus, Lidl, Aldi Nord, Netto, REWE, eventuell Edeka, Action und weitere.
- **Angebotsliste und Prospekt:** Einzelangebote stehen meist gut lesbar in der Angebotsliste.
  Sortimentsrabatte („−20 % auf alle Bio-Frischeprodukte“, „−25 % auf Marke X“) stehen oft nur im Blätterprospekt/PDF, teils nur als Bild.
  Dafür liest ein Sprachmodell mit Bildverständnis die Seiten und macht daraus Regeln
  `{Kette, Prozent, Bedingung (Bio/Marke/Warengruppe), Zeitraum}`. Dafür ist ein API-Schlüssel nötig.
- **Vorlieben pro Artikel:** Eine sortierte Liste bevorzugter Produkte (z. B. 1. Frischmilch 1,5 % Marke A, 2. Marke B, 3. egal welche Marke),
  feste Merkmale (frisch statt H, Bio, Fettgehalt), Ausschlüsse („diese Marke nie“). Gilt für den Haushalt und liegt in Firebase beim Artikel.
  Nach mehrfach bestätigten Treffern kann die App vorschlagen: „Als Vorliebe merken?“
- **Barcode scannen:** Foto oder Live-Scan; Safari auf dem iPhone hat keinen eingebauten BarcodeDetector, also braucht es eine Bibliothek, z. B. ZXing.
  Produktdaten kommen aus Open Food Facts (frei, CORS erlaubt): Name, Marke, Menge, Bio-Siegel. Ein Scan legt die Vorliebe eindeutig fest.
  Funktioniert ohne Server, wäre also als erste Stufe möglich. Prospekte nennen kaum Barcodes, deshalb läuft der Abgleich weiter über Marke, Name und Menge.
- **Preise lernen über den Kassenbon:** nicht jeden Preis einzeln eintippen, sondern nach dem Einkauf ein Foto vom Bon.
  Ein Sprachmodell ordnet die Bonzeilen den Artikeln vom Zettel zu. So kennt die App die üblichen Preise je Markt
  und kann Ersparnisse bei Angeboten und Sortimentsrabatten ausrechnen. Ein vergessener Bon ist kein Problem.
- **Grenzen:** Normale Preise veröffentlichen Edeka, Netto und Penny kaum online. Jede Kette braucht ein eigenes Leseprogramm,
  das bricht, wenn sich die Seite ändert. Ketten mit aktiver Sperre gegen automatische Abrufe (teils REWE) eher weglassen.
- **Ausbaustufen:** 1. Märkte wählen und Prospektangebote abrufen · 2. Vorlieben per Barcode-Scan oder von Hand ·
  3. Preise aus dem Kassenbon · 4. Sortimentsrabatte erkennen und verrechnen.

### Machbarkeitstest (17.12.2026, aus der Cloud-Umgebung, einfacher Abruf ohne Browser)
- **Aldi Nord:** gut lesbar. `aldi-nord.de/angebote.html` liefert die Angebote direkt im HTML: Name, Preis, Packung, Grundpreis, oft Rabatt in % und Normalpreis/UVP.
  Getrennt nach „Aktuelle Woche“/„Nächste Woche“, ca. 300 Preise. Preise bundesweit, keine Filialwahl nötig.
- **Lidl:** `lidl.de/c/online-prospekte/s10005610` listet die Aktionsprospekte mit Zeitraum (diese, nächste, übernächste Woche).
  Die Prospekte selbst lädt der Betrachter von `lidl.leaflets.schwarz` / `endpoints.leaflets.schwarz` (Schwarz-Gruppe, also Lidls eigener Dienst). Inhalt noch nicht geprüft.
- **Globus:** Prospekt pro Markt und Kalenderwoche: `globus.de/<ort>/sonderprospekte.php?l=<JJJJWW>`,
  Bilder unter `ofbt.globus.de/faltblatt_online/<JJJJWW>/<kürzel>/`. Der Code der Seite führt pro Prospektartikel EAN, Preis und Gültigkeit,
  also mit Barcode-Scan abgleichbar. Die Daten kommen über `xhr.globus.de` (nicht freigegeben, noch nicht geprüft).
- **Action:** `action.com/de-de/wochenangebote/` lesbar, Zeitraum (z. B. 16.12.–22.12.), 232 Artikel, davon 52 „Essen & Trinken“. Preise vermutlich per Skript nachgeladen.
- **Kaufland:** gesperrt (Cloudflare, „Zugriff blockiert“).
- **REWE:** gesperrt (Bot-Schutz mit Challenge).
- **Netto:** Startseite geht, Filialsuche gesperrt (Akamai „Access Denied“).
- **Edeka:** Startseite geht, Marktsuche und Angebote gesperrt (403).
- Sperren werden nicht umgangen. Aus GitHub Actions (ebenfalls Rechenzentrum) ist dasselbe Verhalten zu erwarten.
  Ein echter Browser (Playwright) im Ablauf käme evtl. weiter, ist aber genau das Umgehen eines Bot-Schutzes, also nicht vorgesehen.
- Freigegebene Hosts in der Cloud-Umgebung „Standard“: die Seiten oben sowie `ofbt.globus.de`, `endpoints.leaflets.schwarz`, `imgproxy.leaflets.schwarz`.

### Machbarkeitstest, Teil 2 (17.12.2026): Prospekte und weitere Märkte
- **Globus: am besten.** `https://www.globus.de/faltblatt_online/<JJJJWW>/<kürzel>/pageitems.json`
  (oder `aktuelle_woche`) liefert das ganze Prospekt strukturiert. Je Artikel: `title, subtitle` (Sorten, Grundpreis), `menge`, `price`,
  `dsp` („statt 3,99 € nur“), `begin/end`, `article_id`; `mgprice` = Preis nur mit Kundenkarte, also ignorieren.
  Die nächste Woche (KW 52) ist schon am Donnerstag abrufbar. Seiten haben Namen (z. B. „Käsetheke“, „Frische“). Kein Sprachmodell nötig.
- **Lidl:** `https://endpoints.leaflets.schwarz/v4/flyer?flyer_identifier=<slug>&region_id=0`. Den Slug liefert die Prospektliste auf lidl.de,
  z. B. `aktionsprospekt-14-12-2026-19-12-2026-9921bf`. Das JSON enthält Seiten mit Bild (`zoom`, 2400 px), `altText` und `keyWords`,
  dazu `products` nur für Onlineshop-Artikel (Getränke, Non-Food) mit Preis. Lebensmittel stehen nur im Seitenbild.
  Test: Gemini (`gemini-3.5-flash`) hat Seite 3 gelesen, alle 12 Angebote korrekt (Preis, Normalpreis/UVP, %, Menge, Grundpreis),
  Lidl-Plus-Preise richtig als App-Preis erkannt. Ca. 4 400 Tokens pro Seite. Mit `altText` lassen sich die Lebensmittelseiten vorher auswählen.
- **Kaufland:** `www.kaufland.de` ist gesperrt, aber `filiale.kaufland.de` geht.
  - `/.klstorefinder.json`: alle ca. 790 Filialen mit Koordinaten und Nummer (`DE####`).
  - `/prospekte.html`: Prospekt-Links `leaflets.kaufland.com/de-DE/<id>/ar/<region>`, z. B. `DE_de_KDZ1_3000_D51-P`.
    Diese IDs funktionieren an derselben Schnittstelle wie bei Lidl (`endpoints.leaflets.schwarz/v4/flyer?flyer_identifier=…&region_id=3000`):
    132 Seiten, `products` nur mit Titel (ohne Preis). Preise also wie bei Lidl über die Seitenbilder.
  - Prospekt der Filiale: `/.klstorebygeo.storeName=DE####.json` liefert `friendlyUrl`; `/service/filiale/<friendlyUrl>.html` enthält
    `leaflets.kaufland.com/de-DE/DE_de_KDZ1_<nr>_D<KW>-P/ar/<nr>` (Filialfassung, mit regionalen Seiten).
    `/.kloffers.storeName=DE####.json` liefert nur Artikelnummern und Zeitraum.
  - Kartenpreise heißen „XTRA“ / „Kaufland Card“ und stehen oft neben dem normalen Knüller-Preis.
- **Penny:** `www.penny.de/angebote` liefert ca. 270 Preise direkt im HTML. Regionale Unterschiede/Filialwahl noch nicht geprüft.
- **Norma:** Startseite der Angebote zeigt nur wenige Artikel. Unterseiten und ob es Norma in der Nähe gibt, noch nicht geprüft.
- **dm:** Seite lädt alles per Skript, im HTML keine Daten. Macht ohnehin kaum Wochenprospekt. Eher zurückstellen.
- **Rossmann:** gesperrt (Browser-Prüfung „Client Challenge“).
- **Ergebnis:** Nutzbar sind Globus, Aldi Nord und Penny direkt; Lidl und Kaufland über Seitenbilder und ein Sprachmodell; Action.
  Nicht nutzbar sind REWE, Netto, Edeka und Rossmann.

### Festlegung: nur echte Prospektpreise (17.12.2026)
Preise, die nur mit App, Kundenkarte oder Bonusprogramm gelten (Lidl Plus, Kaufland Card, Mein Globus/Payback, Penny App …),
fließen nie in den Vergleich ein. Zählt nur, was jeder ohne App/Karte an der Kasse zahlt.
- **Globus:** `price` ist der normale Prospektpreis, `mgprice` der Kartenpreis. Nur `price` verwenden (KW 51: 172 von 2 412 Einträgen mit Kartenpreis).
- **Penny:** Preise sind beschriftet: „Angebotspreis“ zählt, „App-preis (Nur mit App)“ fällt weg (KW 51: 238 zu 34).
  Für App-Artikel steht dort kein Preis ohne App, also den Artikel ganz weglassen.
- **Lidl/Kaufland (Seitenbilder):** Das Sprachmodell markiert `nur_mit_app` („Mit Lidl Plus“, „mit Kaufland Card“). Solche Angebote fallen weg.
  Der dort angegebene „Normalpreis“ ist kein Angebot, darf aber als bekannter Normalpreis für die Ersparnis-Rechnung gemerkt werden.
- **Aldi Nord:** keine App-Preise auf der Angebotsseite gefunden.
- Sortimentsrabatte nur, wenn sie ohne App/Karte gelten.

## Preisvergleich, Stufe 1 umgesetzt (v0.21, 17.12.2026)
- `angebote/abruf.py` (nur Standardbibliothek) holt Globus (`pageitems.json`, Markt aus `angebote/maerkte.json`), Aldi Nord
  (`__NEXT_DATA__` von `angebote.html` und `angebote-vorschau.html`) und Penny (Übersicht, „Nur mit App“ fällt weg).
  Schreibt `angebote.json`: `{stand, maerkte:[{id,name,kette,stand,anzahl,fehler}], angebote:[{m,t,z,p,s,von,bis}]}`.
  Schlägt ein Markt fehl, bleiben seine letzten Daten stehen (mit `fehler`).
- `.github/workflows/angebote.yml`: täglich 04:17 UTC und von Hand. Legt die Datei in den Branch `angebote-daten`.
  Läuft erst, wenn der Ablauf im Standard-Branch `main` liegt.
- App liest `https://raw.githubusercontent.com/7zd5zyccrd-beep/IEL/angebote-daten/angebote.json` (Kopie im Gerät, höchstens 3 h alt).
- Abgleich `passt()`: 3 = Begriff ist Hauptwort des Titels, 2 = gleiches Wort, 1 = Wortende („ähnlich“). Pro Markt der beste Treffer, bei Gleichstand der billigste.
  Schwächen: „Schokolade“ trifft auch „Mini-Eis … Schokolade Vanille“, und Penny hat keine Packungsgrößen. Hier helfen später die Vorlieben.
- Penny: nur „Diese Woche“; die nächste Woche steht nicht im HTML.

### REWE, Netto, Edeka, Rossmann (17.12.2026)
- Alle vier sperren automatische Abrufe aktiv (REWE: Bot-Challenge, Rossmann: „Client Challenge“, Netto/Edeka: Akamai,
  Edeka lässt nur wenige Abrufe durch und sperrt dann sogar die Skripte). Bewusst nicht umgangen, auch nicht mit einem echten Browser im Ablauf.
- **Entscheidung:** Diese Ketten fallen weg. Prospekte von Hand holen und einlesen ist nicht gewünscht.

## Preisvergleich, Stufe 2: Kaufland und Lidl (17.12.2026)
- Beide über die Prospekt-Schnittstelle der Schwarz-Gruppe (`endpoints.leaflets.schwarz/v4/flyer`) und die Seitenbilder (`imgproxy.leaflets.schwarz`).
  Seiten ohne Lebensmittel (Spielzeug, Feuerwerk, Mode, Elektronik, Card-/App-Seiten …) werden anhand von `altText` übersprungen (`NICHT_LESEN`).
- Gemini liest jede Seite (`GEMINI_API_KEY`, Modell `GEMINI_MODELL`, Standard `gemini-flash-latest`). Die Anweisung schließt XTRA/Card/Plus/App-Preise
  ausdrücklich aus und nimmt den normalen Preis, wenn beide dastehen (Test: Kaufland-Seite „Miree 0,99 / XTRA 0,88“).
- Gelesene Prospekte liegen in `gelesen/<hash>.json` im Branch `angebote-daten`. Der Dateiname ist ein Hash, damit keine Filialnummer sichtbar ist.
  Gelöscht wird nach Ablauf (`bis`).
- Märkte stehen im Secret `MAERKTE` (Vorlage `angebote/maerkte.beispiel.json`); Namen in `angebote.json` ohne Ort, Kennung = Kette.
