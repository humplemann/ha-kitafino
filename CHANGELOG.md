# Changelog

## 0.2.0 – 2026-12-24

- Neu: **Überweisungs-QR-Code** (GiroCode) je Kind als Bild-Entität. Empfänger,
  IBAN und Verwendungszweck kommen von kitafino, der Betrag ist einstellbar
- Neu: Ereignis-Entität **Neue Buchung** für Aufladungen, Abbuchungen und
  Gutschriften – etwa für eine Meldung, sobald die Überweisung angekommen ist
- Neu: Attribut `transactions` an „Letzte Buchung“ mit den letzten zehn Buchungen
- Neu: Taste **Jetzt aktualisieren**
- Neu: Montag bis Freitag zur Mittagszeit kürzeres Abfrageintervall
  (Standard 10 min zwischen 11:30 und 14:00 Uhr, abschaltbar)
- Neu: Reparatur-Hinweis, wenn kitafino das Portal ändert und die Integration
  die Daten nicht mehr lesen kann
- Doku: Hinweis, dass die Integration mit KI-Unterstützung entwickelt wurde
- Neue Abhängigkeit: `segno` (zeichnet den QR-Code, reines Python)

## 0.1.1 – 2026-12-23

- Icon: kitafino-Bildmarke statt eigener Zeichnung

## 0.1.0 – 2026-12-23

Erste Version.

- Guthaben, „Guthaben niedrig“, letzte Aufladung und letzte Buchung je Kind
- Einrichtung über die Oberfläche, erneute Anmeldung bei geändertem Passwort
- Schwelle und Abfrageintervall einstellbar
- Findet geänderte Abrufadressen nach einem kitafino-Update selbst wieder
