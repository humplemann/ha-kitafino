<p align="center">
  <img src="custom_components/kitafino/brand/icon@2x.png" width="128" alt="kitafino für Home Assistant">
</p>

# kitafino für Home Assistant

[![Validate](https://github.com/humplemann/ha-kitafino/actions/workflows/validate.yml/badge.svg)](https://github.com/humplemann/ha-kitafino/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/humplemann/ha-kitafino)](https://github.com/humplemann/ha-kitafino/releases)

Behält das Guthaben deiner Kinder bei [kitafino](https://kitafino.app) im Blick –
dem Bestell- und Abrechnungssystem für Schul- und Kita-Verpflegung (Mensa, Kiosk,
NFC-Chip). Home Assistant zeigt den aktuellen Stand und meldet, wenn es Zeit für
die nächste Überweisung ist – samt QR-Code für die Banking-App.

> **Inoffiziell.** Diese Integration hat nichts mit der kitafino GmbH zu tun. Es
> gibt keine öffentliche Schnittstelle; sie liest dieselben Daten, die das
> Elternportal im Browser anzeigt. Sie liest nur – Bestellungen oder Zahlungen
> löst sie nicht aus.

> **Mit KI-Unterstützung entwickelt.** Code, Tests und Dokumentation sind mit
> Hilfe eines KI-Assistenten entstanden. Mehr dazu unter
> [Entwicklung mit KI-Unterstützung](#entwicklung-mit-ki-unterstützung).

*English: unofficial Home Assistant integration for the German school meal
platform kitafino. It shows each child's balance, warns when it runs low,
reports new transactions and provides a bank transfer QR code for topping up.
Developed with AI assistance. See [English summary](#english-summary).*

## Inhalt

- [Was du bekommst](#was-du-bekommst)
- [Voraussetzungen](#voraussetzungen)
- [Installation](#installation)
- [Einrichtung](#einrichtung)
- [Einstellungen](#einstellungen)
- [Beispiele](#beispiele)
- [Fehlersuche](#fehlersuche)
- [Datenschutz und Technik](#datenschutz-und-technik)
- [Entwicklung mit KI-Unterstützung](#entwicklung-mit-ki-unterstützung)

## Was du bekommst

Pro aktivem Kind entsteht ein Gerät mit sieben Entitäten:

| Entität | Typ | Inhalt |
| --- | --- | --- |
| **Guthaben** | Sensor (€) | Aktueller Stand. Mit Langzeitstatistik, also als Verlauf darstellbar |
| **Guthaben niedrig** | Binärsensor (Problem) | An, sobald das Guthaben unter deiner Schwelle liegt (Standard 10 €) |
| **Letzte Aufladung** | Sensor (Zeitpunkt) | Wann der letzte Zahlungseingang gebucht wurde |
| **Letzte Buchung** | Sensor (€) | Betrag der jüngsten Zeile im Kontoauszug, dazu die letzten zehn Buchungen als Liste |
| **Neue Buchung** | Ereignis | Löst bei jeder neuen Zeile im Kontoauszug aus: `top_up` (Aufladung), `debit` (Abbuchung) oder `credit` (Gutschrift) |
| **Überweisungs-QR-Code** | Bild | GiroCode mit Empfänger, IBAN, Betrag und Verwendungszweck – mit der Banking-App scannen |
| **Jetzt aktualisieren** | Taste | Fragt kitafino sofort ab |

Attribute:

| Entität | Attribut | Bedeutung |
| --- | --- | --- |
| Guthaben | `reference_code` | Kind-ID = Verwendungszweck für die Überweisung |
| Guthaben | `facility`, `group` | Einrichtung und Gruppe |
| Guthaben | `chip_present` | Ob ein Chip hinterlegt ist |
| Guthaben niedrig | `threshold`, `balance` | Schwelle und aktueller Stand |
| Letzte Aufladung / Letzte Buchung | `amount`, `kind`, `booking_date`, `receipt_no`, `purpose`, `sender`, `meal_date`, `cancelled` | Details der Buchung |
| Letzte Buchung | `transactions` | Die letzten zehn Buchungen, neueste zuerst; je Zeile `date`, `amount`, `kind`, `text`, `meal_date`, `cancelled`. Wird nicht in der Historie gespeichert |
| Neue Buchung | `event_type`, `amount`, `balance`, `kind`, `booking_date`, `purpose`, `sender`, `meal_date` | Art und Details der neuen Buchung, `balance` ist das Guthaben danach |
| Überweisungs-QR-Code | `recipient`, `iban`, `bic`, `reference`, `amount` | Die Überweisungsdaten als Text, zum Beispiel für Benachrichtigungen |

Die Bankverbindung im QR-Code kommt von kitafino und wird einmal täglich
aufgefrischt; in der Integration ist keine IBAN hinterlegt.

Neue Buchungen erkennt die Integration daran, dass sie beim letzten Abruf noch
nicht im Kontoauszug standen. Was schon beim Einrichten dort steht, löst kein
Ereignis aus. Buchungen, die während eines Neustarts von Home Assistant
eintreffen, werden nachgemeldet.

## Voraussetzungen

- Home Assistant 2025.8 oder neuer
- Ein Elternkonto auf [kitafino.app](https://kitafino.app) mit E-Mail und Passwort

## Installation

### Marketplace / HACS

1. Marketplace (bzw. HACS) öffnen → ⋮ → **Benutzerdefinierte Repositories**
2. `https://github.com/humplemann/ha-kitafino` eintragen, Typ **Integration**
3. „kitafino“ herunterladen und Home Assistant neu starten

### Manuell

Den Ordner `custom_components/kitafino` aus dem
[neuesten Release](https://github.com/humplemann/ha-kitafino/releases) nach
`<config>/custom_components/` kopieren und Home Assistant neu starten.

## Einrichtung

**Einstellungen → Geräte & Dienste → Integration hinzufügen → kitafino**, dann
E-Mail-Adresse und Passwort des Elternkontos eingeben.

[![Integration hinzufügen](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=kitafino)

Alle aktiven Kinder des Kontos werden angelegt. Kommt später ein Kind dazu, die
Integration einmal neu laden.

## Einstellungen

Über **Konfigurieren** am Integrationseintrag:

| Einstellung | Standard | Bedeutung |
| --- | --- | --- |
| Guthaben gilt als niedrig unter | 10 € | Schwelle für „Guthaben niedrig“ |
| Abfrageintervall | 30 min | Wie oft kitafino abgefragt wird (10 min bis 24 h) |
| Betrag im Überweisungs-QR-Code | 20 € | Steht im GiroCode. Bei 0 bleibt der Betrag offen und die Banking-App fragt danach |
| Abfrageintervall zur Mittagszeit | 10 min | Montag bis Freitag wird im Zeitfenster unten häufiger abgefragt (mindestens 5 min). 0 schaltet das ab |
| Mittagszeit von / bis | 11:30 / 14:00 | Zeitfenster für das kürzere Intervall |

kitafino ordnet Zahlungseingänge nur mehrmals täglich zu – eine Überweisung
erscheint also nicht sofort, egal wie oft abgefragt wird. Ferien und Feiertage
kennt die Integration nicht; an schulfreien Werktagen fragt sie mittags
trotzdem häufiger ab.

## Beispiele

Die Entitäts-IDs hängen vom Namen des Kindes ab; ersetze `max_mustermann`
durch deine eigenen.

### Erinnerung ans Aufladen

```yaml
automation:
  - alias: "kitafino: Guthaben niedrig"
    triggers:
      - trigger: state
        entity_id: binary_sensor.max_mustermann_guthaben_niedrig
        from: "off"
        to: "on"
    actions:
      - action: notify.mobile_app_mein_handy
        data:
          title: "Mensa-Guthaben aufladen"
          message: >-
            Noch {{ states('sensor.max_mustermann_guthaben') }} € auf dem Chip.
            Verwendungszweck:
            {{ state_attr('sensor.max_mustermann_guthaben', 'reference_code') }}
          data:
            tag: kitafino-guthaben
            clickAction: https://kitafino.app/eltern/kinder
```

Die Bankverbindung liefert der Überweisungs-QR-Code als Attribute mit, falls du
sie in den Text aufnehmen möchtest:

```yaml
message: >-
  {{ state_attr('image.max_mustermann_uberweisungs_qr_code', 'recipient') }},
  IBAN {{ state_attr('image.max_mustermann_uberweisungs_qr_code', 'iban') }},
  Verwendungszweck
  {{ state_attr('image.max_mustermann_uberweisungs_qr_code', 'reference') }}
```

### Meldung, wenn die Aufladung angekommen ist

```yaml
automation:
  - alias: "kitafino: Aufladung angekommen"
    triggers:
      - trigger: state
        entity_id: event.max_mustermann_neue_buchung
        not_from: unavailable
    conditions:
      - condition: template
        value_template: "{{ trigger.to_state.attributes.event_type == 'top_up' }}"
    actions:
      - action: notify.mobile_app_mein_handy
        data:
          title: "Mensa-Guthaben aufgeladen"
          message: >-
            +{{ trigger.to_state.attributes.amount }} € sind angekommen,
            neuer Stand {{ trigger.to_state.attributes.balance }} €.
```

Mit `event_type == 'debit'` meldet dieselbe Automation stattdessen jede
Abbuchung, etwa das Mittagessen.

### Dashboard

Den QR-Code zeigt zum Beispiel eine Bild-Karte. Vom Bildschirm lässt er sich
mit der Banking-App eines anderen Geräts scannen:

```yaml
type: picture-entity
entity: image.max_mustermann_uberweisungs_qr_code
show_state: false
show_name: false
```

Die letzten Buchungen als Tabelle:

```yaml
type: markdown
content: >-
  | Datum | Betrag | Art |

  | :-- | --: | :-- |

  {% for b in state_attr('sensor.max_mustermann_letzte_buchung',
  'transactions') or [] %}
  | {{ as_datetime(b.date).strftime('%d.%m.') if b.date else '–' }}
  | {{ '%+.2f' | format(b.amount) | replace('.', ',') }} €
  | {{ b.kind | default('', true) | capitalize }} |

  {% endfor %}
```

Guthaben und Verlauf:

```yaml
type: grid
cards:
  - type: heading
    heading: Mensa
    icon: mdi:silverware-fork-knife
  - type: tile
    entity: sensor.max_mustermann_guthaben
    name: Mensa-Guthaben
    color: green
    visibility:
      - condition: state
        entity: binary_sensor.max_mustermann_guthaben_niedrig
        state_not: "on"
  - type: tile
    entity: sensor.max_mustermann_guthaben
    name: Mensa-Guthaben niedrig
    icon: mdi:cash-remove
    color: red
    visibility:
      - condition: state
        entity: binary_sensor.max_mustermann_guthaben_niedrig
        state: "on"
  - type: tile
    entity: sensor.max_mustermann_letzte_aufladung
  - type: statistics-graph
    entities:
      - sensor.max_mustermann_guthaben
    stat_types:
      - state
    period: day
    days_to_show: 30
    chart_type: line
```

## Fehlersuche

| Symptom | Ursache und Abhilfe |
| --- | --- |
| „E-Mail-Adresse oder Passwort sind falsch“ | Zugangsdaten auf kitafino.app prüfen. Die Integration nutzt nur den Login mit E-Mail und Passwort |
| Home Assistant fordert eine erneute Anmeldung | Das Passwort wurde geändert – im Dialog das neue eingeben |
| Guthaben da, aber „Letzte Aufladung“/„Letzte Buchung“ unbekannt | Der Kontoauszug ließ sich nicht lesen oder ist noch leer; das Guthaben bleibt davon unberührt. Details im Protokoll |
| Unter **Einstellungen → System → Reparaturen** steht „kitafino hat sein Elternportal geändert“ | Das Portal wurde so umgebaut, dass die Integration die Daten nicht mehr oder nur noch teilweise lesen kann. Auf ein Update prüfen, sonst bitte ein [Issue](https://github.com/humplemann/ha-kitafino/issues) anlegen. Der Hinweis verschwindet von selbst, sobald der Abruf wieder klappt |
| „Überweisungs-QR-Code“ nicht verfügbar | kitafino hat für dieses Kind keine vollständige Bankverbindung geliefert. Im Portal unter **Aufladen** nachsehen |
| „Neue Buchung“ steht auf „Unbekannt“ | Normal, solange seit der Einrichtung keine neue Buchung dazugekommen ist |

Für ein Issue hilft die Diagnose-Datei (**Geräte & Dienste → kitafino → ⋮ →
Diagnose herunterladen**). Namen, Zugangsdaten und Zahlungsdetails sind darin
nicht enthalten.

Ausführliches Protokoll:

```yaml
logger:
  logs:
    custom_components.kitafino: debug
```

## Datenschutz und Technik

- Zugangsdaten liegen nur in deinem Home Assistant und gehen ausschließlich an
  kitafino.
- Es wird nur gelesen: Kinderliste mit Guthaben, der Kontoauszug je Kind und
  die Bankverbindung fürs Aufladen (einmal täglich).
- Der QR-Code entsteht lokal in Home Assistant (Bibliothek
  [segno](https://github.com/heuer/segno)); die Überweisungsdaten gehen an
  keinen weiteren Dienst.
- Welche Buchungen schon bekannt sind, merkt sich die Integration in
  `.storage/kitafino.<Eintrags-ID>` – nur die internen Kennungen der Zeilen,
  keine Beträge oder Namen.
- kitafino.app ist eine Web-App ohne dokumentierte API. Die Integration meldet
  sich wie der Browser an und ruft die internen Abrufadressen des Portals auf.
  Diese Adressen ändern sich mit Portal-Updates; die Integration sucht sie dann
  selbst im öffentlichen Teil der Web-App neu (nur lesende Abrufe).
- Getestet mit einem Schulkonto mit Chipsystem. Kita-Konten mit
  Essensbestellung sollten genauso funktionieren, sind aber ungeprüft –
  Rückmeldungen willkommen.

Die kitafino-Bildmarke ist ein Zeichen der kitafino GmbH. Sie dient hier nur dazu,
den Dienst in Home Assistant kenntlich zu machen, und fällt nicht unter die
MIT-Lizenz dieses Projekts.

## Entwicklung mit KI-Unterstützung

Diese Integration wurde mit KI-Unterstützung entwickelt: Code, Tests und diese
Dokumentation hat größtenteils der KI-Assistent Claude (Claude Code von
Anthropic) nach den Vorgaben des Maintainers geschrieben. Getestet wird in
einer echten Home-Assistant-Instanz mit simulierten kitafino-Antworten und im
Alltag mit einem echten Elternkonto.

Was das für dich heißt:

- Der Code ist offen und überschaubar – lies ihn gern, bevor du deine
  Zugangsdaten einträgst. Die gesamte Kommunikation mit kitafino steht in
  [`api.py`](custom_components/kitafino/api.py).
- Fehler sind möglich wie in jeder Software. Meldungen und Korrekturen sind
  über [Issues](https://github.com/humplemann/ha-kitafino/issues) willkommen.

## English summary

Unofficial integration for [kitafino](https://kitafino.app), a German ordering
and billing platform for school and daycare meals.

- One device per child with **balance**, **low balance** (problem sensor with a
  configurable threshold), **last top-up**, **last transaction** (with a list
  of the ten most recent ones), a **new transaction** event entity
  (`top_up`, `debit`, `credit`), a **bank transfer QR code** (EPC QR code /
  GiroCode, rendered locally) and a **refresh** button.
- Install as a custom repository in the Marketplace/HACS
  (`https://github.com/humplemann/ha-kitafino`, type *Integration*), restart,
  then add the *kitafino* integration with the e-mail and password of your
  parent account.
- Read-only, cloud polling (default every 30 minutes, every 10 minutes around
  lunch on weekdays). There is no official API; the integration uses the same
  internal endpoints as the web portal and may break when the portal changes.
  If it cannot recover on its own, a repair issue tells you so.
- Developed with AI assistance: code, tests and documentation were largely
  written by the AI assistant Claude (Claude Code by Anthropic) under the
  direction of the maintainer and are tested in a real Home Assistant instance.

## Lizenz

[MIT](LICENSE)
