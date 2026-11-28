# Studien-Dashboard

Prototypisches Studien-Dashboard, entwickelt im Rahmen des Portfoliokurses
"Objektorientierte und funktionale Programmierung mit Python" (DLBDSOOFPP01_D)
an der IU Internationalen Hochschule.

Das Programm zeigt den Studienfortschritt übersichtlich an: erreichte und
ausstehende ECTS, Notendurchschnitt, Modul- und Prüfungsstatus sowie den
Stand gegenüber dem Zeitplan. Die Daten werden als JSON-Datei gespeichert
und geladen.

## Voraussetzungen

- Python 3.10 oder neuer
- tkinter (bei den üblichen Windows-Installationen von Python bereits enthalten)
- keine zusätzlichen Pakete erforderlich

## Starten

```
python dashboard.py
```

Das Programm öffnet ein Fenster und lädt die JSON-Dateien aus dem
Unterordner `daten`. Über die Dateiauswahl oben kann eine gespeicherte
Einschreibung geladen werden (z. B. `Christopher_Studien_Dashboard_TZ2.json`).

## Projektstruktur

```
dashboard.py   Hauptprogramm (Fachmodell, Speicherung, Steuerung, Oberfläche)
daten/         Gespeicherte Einschreibungen im JSON-Format
```
