# Paketverfolgung für Home Assistant

Verfolgt Sendungen von **DHL, GLS, Hermes und DPD** nur mit der Sendungsnummer. Kein Konto, kein API-Key, kein Postfach.

| Dienst | Status | Verlauf | Zustellfenster |
|---|---|---|---|
| DHL Paket | ja | ja | ja, sobald DHL es nennt |
| GLS | ja | nur mit passender PLZ | ja |
| Hermes | ja | ja | ja |
| DPD | ja | nur der Tag je Etappe | nein (steht hinter einem Captcha) |

DHL, GLS und Hermes sind mit echten Sendungen geprüft. Die Auswertung für DPD ist noch **nicht** mit einem echten Paket getestet, ebenso wenig das DHL-Zustellfenster und der GLS-Verlauf mit PLZ.

UPS und Amazon fehlen, weil beide ohne eigenen Zugang keine Daten herausgeben.

## Installation

Benötigt Home Assistant 2026.10 oder neuer.

1. Dieses Repository im Marketplace (HACS) als eigenes Repository vom Typ „Integration“ hinzufügen und herunterladen. Alternativ den Ordner `custom_components/paketverfolgung` nach `/config/custom_components/` kopieren.
2. Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Paketverfolgung**

Die Postleitzahl ist optional. Sie geht nur an GLS.

## Pakete hinzufügen

- in der Integration über **Paket hinzufügen**
- in der Dashboard-Karte, dort auch gleich mit Namen
- über das Textfeld **Neue Sendungsnummer**: Nummer eintippen, Enter
- mit der Aktion `paketverfolgung.add_parcel` (`number`, optional `name` und `carrier`)

Den Paketdienst erkennt die Integration an der Nummer. Passen mehrere, fragt sie diese nacheinander, bis einer die Sendung kennt. Bei zwölf Ziffern erfährt also auch GLS die Nummer, wenn DHL sie nicht kennt, und bei 14 Ziffern DPD, wenn Hermes sie nicht kennt. Wer das nicht möchte, wählt den Dienst von Hand.

Zugestellte Pakete werden nicht mehr abgefragt und nach drei Tagen entfernt (einstellbar, 0 = nie).

## Karte für das Dashboard

Die Karte kommt mit der Integration, es ist nichts extra zu installieren. Im Dashboard **Karte hinzufügen** wählen und nach „Paketverfolgung“ suchen. Taucht sie nach dem Einrichten nicht auf, die Seite einmal neu laden.

![Paketkarte im hellen und im kompakten Layout](docs/karte.png)

Ein Tipp auf ein Paket zeigt Verlauf, Sendungsnummer und den Link zum Paketdienst; dort lässt es sich auch entfernen. Die Karte passt sich dem Theme an und spricht Deutsch und Englisch.

| Option | Bedeutung | Standard |
|---|---|---|
| `title` | Überschrift | „Pakete“ |
| `layout` | `full` oder `compact` (eine Zeile je Paket, ohne Eingabefeld und ohne zugestellte Pakete) | `full` |
| `hide_add` | Eingabefeld ausblenden | `false` |
| `hide_delivered` | zugestellte Pakete ausblenden | `false` |

```yaml
type: custom:paket-karte
layout: compact
```

## Entitäten

| Entität | Inhalt |
|---|---|
| `sensor.paket_<nummer>` | Status des Pakets, Einzelheiten in den Attributen |
| Pakete heute | Anzahl der Pakete, die heute kommen; Liste im Attribut `parcels` |
| Pakete offen | Anzahl der noch nicht zugestellten Pakete; Liste im Attribut `parcels` |
| Neue Sendungsnummer | Textfeld zum Hinzufügen |

Statuswerte: `not_found`, `announced`, `in_transit`, `out_for_delivery`, `ready_for_pickup`, `delivered`, `problem`, `unknown_status`.

Ist ein Paketdienst nicht erreichbar, bleibt der letzte Stand stehen, und der Grund steht im Attribut `error`.

## Beispiele

Die Entitäts-IDs gelten für ein deutschsprachiges Home Assistant.

Eigene Markdown-Karte statt der mitgelieferten:

```yaml
type: markdown
content: |
  {% for p in state_attr('sensor.paketverfolgung_pakete_offen', 'parcels') or [] %}
  **{{ '[' ~ p.name ~ '](' ~ p.url ~ ')' if p.url else p.name }}** ({{ p.carrier or 'noch unbekannt' }})
  {{ p.status_text or 'Noch keine Daten' }}
  {%- if p.expected_from %}
  Zustellung: {{ (p.expected_from | as_datetime | as_local).strftime('%d.%m. %H:%M') }}
  {%- if p.expected_to %} bis {{ (p.expected_to | as_datetime | as_local).strftime('%H:%M') }}{% endif %}
  {%- endif %}

  {% else %}
  Keine Pakete unterwegs.
  {% endfor %}
```

Benachrichtigung bei jeder Statusänderung:

```yaml
triggers:
  - trigger: event
    event_type: paketverfolgung_status_changed
actions:
  - action: notify.notify
    data:
      title: "{{ trigger.event.data.name }} ({{ trigger.event.data.carrier }})"
      message: "{{ trigger.event.data.text }}"
```

Das Ereignis enthält `number`, `name`, `carrier`, `old_status`, `status`, `text`, `expected_from`, `expected_to` und `url`.

## Grenzen

Die Integration nutzt die Schnittstellen der öffentlichen Tracking-Seiten, keine offiziellen APIs. Ändert ein Paketdienst seine Seite, muss sie angepasst werden. Deshalb fragt sie standardmäßig nur alle 30 Minuten ab, mindestens aber 15 Minuten liegen zwischen zwei Abfragen. DHL antwortet nur auf Anfragen aus Deutschland.

## Entwicklung

```
pip install pytest-homeassistant-custom-component
pytest
python tools/abfrage.py <Sendungsnummer> [PLZ]
```

`tools/abfrage.py` fragt eine Sendung ohne Home Assistant ab. Bitte keine echten Sendungsnummern in Tests oder Issues verwenden.

## Dank

Das Wissen über die Antwortformate stammt zum Teil aus [ha-parcel-integrations](https://github.com/ha-parcel-integrations) und [parcel_tracker](https://github.com/SoerenKaiser99/parcel_tracker). Dieses Projekt ist mit keinem Paketdienst verbunden.
