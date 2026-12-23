<p align="center">
  <img src="custom_components/kitafino/brand/icon@2x.png" width="128" alt="kitafino für Home Assistant">
</p>

# kitafino für Home Assistant

[![Validate](https://github.com/humplemann/ha-kitafino/actions/workflows/validate.yml/badge.svg)](https://github.com/humplemann/ha-kitafino/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/humplemann/ha-kitafino)](https://github.com/humplemann/ha-kitafino/releases)

Behält das Guthaben deiner Kinder bei [kitafino](https://kitafino.app) im Blick –
dem Bestell- und Abrechnungssystem für Schul- und Kita-Verpflegung (Mensa, Kiosk,
NFC-Chip). Home Assistant zeigt den aktuellen Stand und meldet, wenn es Zeit für
die nächste Überweisung ist.

> **Inoffiziell.** Diese Integration hat nichts mit der kitafino GmbH zu tun. Es
> gibt keine öffentliche Schnittstelle; sie liest dieselben Daten, die das
> Elternportal im Browser anzeigt. Sie liest nur – Bestellungen oder Zahlungen
> löst sie nicht aus.

*English: unofficial Home Assistant integration for the German school meal
platform kitafino. It shows each child's balance, warns when it runs low and
exposes the latest top-up and booking. See [English summary](#english-summary).*

## Inhalt

- [Was du bekommst](#was-du-bekommst)
- [Voraussetzungen](#voraussetzungen)
- [Installation](#installation)
- [Einrichtung](#einrichtung)
- [Einstellungen](#einstellungen)
- [Beispiele](#beispiele)
- [Fehlersuche](#fehlersuche)
- [Datenschutz und Technik](#datenschutz-und-technik)

## Was du bekommst

Pro aktivem Kind entsteht ein Gerät mit vier Entitäten:

| Entität | Typ | Inhalt |
| --- | --- | --- |
| **Guthaben** | Sensor (€) | Aktueller Stand. Mit Langzeitstatistik, also als Verlauf darstellbar |
| **Guthaben niedrig** | Binärsensor (Problem) | An, sobald das Guthaben unter deiner Schwelle liegt (Standard 10 €) |
| **Letzte Aufladung** | Sensor (Zeitpunkt) | Wann der letzte Zahlungseingang gebucht wurde |
| **Letzte Buchung** | Sensor (€) | Betrag der jüngsten Zeile im Kontoauszug |

Attribute:

| Entität | Attribut | Bedeutung |
| --- | --- | --- |
| Guthaben | `reference_code` | Kind-ID = Verwendungszweck für die Überweisung |
| Guthaben | `facility`, `group` | Einrichtung und Gruppe |
| Guthaben | `chip_present` | Ob ein Chip hinterlegt ist |
| Guthaben niedrig | `threshold`, `balance` | Schwelle und aktueller Stand |
| Letzte Aufladung / Letzte Buchung | `amount`, `kind`, `booking_date`, `receipt_no`, `purpose`, `sender`, `meal_date`, `cancelled` | Details der Buchung |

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

kitafino ordnet Zahlungseingänge nur mehrmals täglich zu – eine Überweisung
erscheint also nicht sofort, egal wie oft abgefragt wird.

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

Die Bankverbindung steht im Portal unter **Aufladen** – dort gibt es auch einen
GiroCode für die Banking-App.

### Dashboard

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
| Alle Entitäten nicht verfügbar, Protokoll meldet „kitafino changed its portal“ | Das Portal wurde grundlegend umgebaut. Bitte ein [Issue](https://github.com/humplemann/ha-kitafino/issues) anlegen |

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
- Es wird nur gelesen: Kinderliste mit Guthaben und der Kontoauszug je Kind.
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

## English summary

Unofficial integration for [kitafino](https://kitafino.app), a German ordering
and billing platform for school and daycare meals.

- One device per child with **balance**, **low balance** (problem sensor with a
  configurable threshold), **last top-up** and **last transaction**.
- Install as a custom repository in the Marketplace/HACS
  (`https://github.com/humplemann/ha-kitafino`, type *Integration*), restart,
  then add the *kitafino* integration with the e-mail and password of your
  parent account.
- Read-only, cloud polling (default every 30 minutes). There is no official
  API; the integration uses the same internal endpoints as the web portal and
  may break when the portal changes.

## Lizenz

[MIT](LICENSE)
