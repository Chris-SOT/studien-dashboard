"""Studien-Dashboard - prototypische Umsetzung (Phase 3).

Das Programm zeigt den Fortschritt eines Studiums an: erreichte und
ausstehende ECTS, Notendurchschnitt, Modul- und Prüfungsstatus sowie
den Stand gegenüber dem Zeitplan. Die Daten werden als JSON-Datei
gespeichert und geladen.

Aufbau (von unten nach oben verwendet):
- Enums und das Fachmodell (Studiengang, Semester, Modul, Kurs,
  Belegung, Prüfungsversuch, Einschreibung)
- JsonSpeicher: Speichern und Laden als JSON
- DashboardSteuerung: verbindet Ansicht, Fachmodell und Speicher
- TkDashboardAnsicht: Oberfläche mit tkinter

Start:
    python dashboard.py

Die Oberfläche lädt die JSON-Dateien aus dem Unterordner "daten".

Voraussetzungen:
- Python 3.10 oder neuer mit tkinter (in den üblichen
  Windows-Installationen enthalten)
- keine zusätzlichen Pakete erforderlich
"""

from datetime import date, datetime
from enum import Enum
from calendar import monthrange
from math import isclose
from dataclasses import dataclass
from typing import Protocol
from pathlib import Path
import errno
import json
from tempfile import NamedTemporaryFile
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

class Deaktivierungsgrund(Enum):
    BEWERTET = "BEWERTET"
    DURCH_NOTENKORREKTUR_HINFAELLIG = "DURCH_NOTENKORREKTUR_HINFAELLIG"


class Versuchstatus(Enum):
    ANGELEGT = "ANGELEGT"
    ABGEGEBEN = "ABGEGEBEN"
    BESTANDEN = "BESTANDEN"
    NICHT_BESTANDEN = "NICHT_BESTANDEN"
    HINFAELLIG = "HINFAELLIG"


class Bearbeitungsstatus(Enum):
    BELEGT = "BELEGT"
    IN_BEARBEITUNG = "IN_BEARBEITUNG"
    IN_BEWERTUNG = "IN_BEWERTUNG"
    BESTANDEN = "BESTANDEN"
    ENDGUELTIG_NICHT_BESTANDEN = "ENDGUELTIG_NICHT_BESTANDEN"


class BelegungsArt(Enum):
    REGULAER = "REGULAER"
    ANERKANNT = "ANERKANNT"

class Pruefungskategorie(Enum):
    """Grobe Einordnung einer Prüfungsleistung."""

    KLAUSUR = "KLAUSUR"
    SCHRIFTLICH = "SCHRIFTLICH"
    MUENDLICH = "MUENDLICH"
    SONSTIGE = "SONSTIGE"


class Pruefungsform(Enum):
    """Konkrete Art der Prüfung."""

    KLAUSUR = "KLAUSUR"
    HAUSARBEIT = "HAUSARBEIT"
    SEMINARARBEIT = "SEMINARARBEIT"
    FALLSTUDIE = "FALLSTUDIE"
    PROJEKTBERICHT = "PROJEKTBERICHT"
    ADVANCED_WORKBOOK = "ADVANCED_WORKBOOK"
    FACHPRAESENTATION = "FACHPRAESENTATION"
    KONZEPTPRAESENTATION = "KONZEPTPRAESENTATION"
    PROJEKTPRAESENTATION = "PROJEKTPRAESENTATION"
    PORTFOLIO = "PORTFOLIO"
    CREATIVE_WORKBOOK = "CREATIVE_WORKBOOK"
    BACHELORARBEIT = "BACHELORARBEIT"
    KOLLOQUIUM = "KOLLOQUIUM"

class ModulzuordnungsArt(Enum):
    PFLICHT = "PFLICHT"
    WAHLPFLICHT = "WAHLPFLICHT"

class EinschreibungsStatus(Enum):
    IN_STUDIUM = "IN_STUDIUM"
    ABGESCHLOSSEN = "ABGESCHLOSSEN"

class Zeitplanstatus(Enum):
    VOR_DEM_ZEITPLAN = "VOR_DEM_ZEITPLAN"
    IM_ZEITPLAN = "IM_ZEITPLAN"
    HINTER_DEM_ZEITPLAN = "HINTER_DEM_ZEITPLAN"

class SpeicherfehlerArt(Enum):
    ZUGRIFF_VERWEIGERT = "ZUGRIFF_VERWEIGERT"
    SPEICHERPLATZ_VOLL = "SPEICHERPLATZ_VOLL"
    UNGUELTIGE_DATEN = "UNGUELTIGE_DATEN"
    DATEISYSTEMFEHLER = "DATEISYSTEMFEHLER"

class Ladestatus(Enum):
    VOLLSTAENDIG = "VOLLSTAENDIG"
    TEILWEISE = "TEILWEISE"
    FEHLGESCHLAGEN = "FEHLGESCHLAGEN"

class LadefehlerArt(Enum):
    DATEI_NICHT_GEFUNDEN = "DATEI_NICHT_GEFUNDEN"
    ZUGRIFF_VERWEIGERT = "ZUGRIFF_VERWEIGERT"
    UNGUELTIGE_DATEN = "UNGUELTIGE_DATEN"
    DATEISYSTEMFEHLER = "DATEISYSTEMFEHLER"

class BestaetigungErforderlich(ValueError):
    """Kennzeichnet eine Änderung, die ausdrücklich bestätigt werden muss."""

def positive_ganzzahl(wert, bezeichnung: str) -> int:
    """Stellt sicher, dass 'wert' eine echte positive Ganzzahl ist."""
    if isinstance(wert, bool) or not isinstance(wert, int):
        raise TypeError(f"{bezeichnung} muss eine ganze Zahl sein (kein bool).")
    if wert <= 0:
        raise ValueError(f"{bezeichnung} muss größer als 0 sein.")
    return wert


def nicht_leerer_text(wert, bezeichnung: str) -> str:
    """Prüft auf einen nicht-leeren String und gibt ihn getrimmt zurück."""
    if not isinstance(wert, str):
        raise TypeError(f"{bezeichnung} muss ein Text (str) sein.")
    if not wert.strip():
        raise ValueError(f"{bezeichnung} darf nicht leer sein.")
    return wert.strip()


def zahl_ohne_bool(wert, bezeichnung: str) -> float:
    """Prüft den Zahlentyp und gibt den Wert als float zurück."""
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        raise TypeError(
            f"{bezeichnung} muss eine Zahl sein (kein bool)."
        )

    # Sehr große Ganzzahlen lassen sich nicht als float darstellen.
    try:
        return float(wert)
    except OverflowError:
        raise ValueError(
            f"{bezeichnung} ist zu groß."
        ) from None

class Pruefungsleistung:
    """Beschreibt eine angebotene Prüfungsoption eines Kurses."""

    def __init__(self, form: Pruefungsform) -> None:
        if not isinstance(form, Pruefungsform):
            raise TypeError(
                "Die Prüfungsform muss ein Wert aus Pruefungsform sein."
            )
        self._form = form

    @property
    def form(self) -> Pruefungsform:
        """Liefert die konkrete Prüfungsform."""
        return self._form

    @property
    def kategorie(self) -> Pruefungskategorie:
        """Leitet die Anzeigekategorie aus der Prüfungsform ab."""
        kategorien = {
            Pruefungsform.KLAUSUR: Pruefungskategorie.KLAUSUR,
            Pruefungsform.HAUSARBEIT: Pruefungskategorie.SCHRIFTLICH,
            Pruefungsform.SEMINARARBEIT: Pruefungskategorie.SCHRIFTLICH,
            Pruefungsform.FALLSTUDIE: Pruefungskategorie.SCHRIFTLICH,
            Pruefungsform.PROJEKTBERICHT: Pruefungskategorie.SCHRIFTLICH,
            Pruefungsform.ADVANCED_WORKBOOK: Pruefungskategorie.SCHRIFTLICH,
            Pruefungsform.BACHELORARBEIT: Pruefungskategorie.SCHRIFTLICH,
            Pruefungsform.FACHPRAESENTATION: Pruefungskategorie.MUENDLICH,
            Pruefungsform.KONZEPTPRAESENTATION: Pruefungskategorie.MUENDLICH,
            Pruefungsform.PROJEKTPRAESENTATION: Pruefungskategorie.MUENDLICH,
            Pruefungsform.KOLLOQUIUM: Pruefungskategorie.MUENDLICH,
            Pruefungsform.PORTFOLIO: Pruefungskategorie.SONSTIGE,
            Pruefungsform.CREATIVE_WORKBOOK: Pruefungskategorie.SONSTIGE,
        }
        return kategorien[self.form]

class Kurs:
    """Repräsentiert einen Kurs mit ECTS-Umfang und Prüfungsoptionen."""

    def __init__(
        self,
        kursname: str,
        kurscode: str,
        ects: int,
        pruefungsleistungen: list[Pruefungsleistung] | None = None,
    ) -> None:
        self._kursname = nicht_leerer_text(kursname, "Der Kursname")
        self._kurscode = nicht_leerer_text(kurscode, "Der Kurscode")
        self._ects = positive_ganzzahl(ects, "Die ECTS-Punkte")

        gepruefte_leistungen: list[Pruefungsleistung] = []

        if pruefungsleistungen is not None:
            if not isinstance(pruefungsleistungen, list):
                raise TypeError(
                    "Die Prüfungsleistungen müssen als Liste "
                    "oder None übergeben werden."
                )

            vorhandene_formen: set[Pruefungsform] = set()

            for leistung in pruefungsleistungen:
                if not isinstance(leistung, Pruefungsleistung):
                    raise TypeError(
                        "Jeder Eintrag muss ein "
                        "Pruefungsleistung-Objekt sein."
                    )

                if leistung.form in vorhandene_formen:
                    raise ValueError(
                        f"Die Prüfungsform '{leistung.form.value}' "
                        "ist im Kurs bereits vorhanden."
                    )

                vorhandene_formen.add(leistung.form)
                gepruefte_leistungen.append(leistung)

        self._pruefungsleistungen = gepruefte_leistungen

    @property
    def kursname(self) -> str:
        """Liefert den Namen des Kurses."""
        return self._kursname

    @property
    def kurscode(self) -> str:
        """Liefert den Kurscode."""
        return self._kurscode

    @property
    def ects(self) -> int:
        """Liefert die ECTS-Punkte des Kurses."""
        return self._ects

    @property
    def pruefungsleistungen(self) -> tuple[Pruefungsleistung, ...]:
        """Liefert die angebotenen Prüfungsoptionen des Kurses."""
        return tuple(self._pruefungsleistungen)

    def hat_gleiche_kursdaten(self, anderer: "Kurs") -> bool:
        """Vergleicht Kurscode, Name, ECTS und angebotene Prüfungsformen."""
        return (
            self.kurscode == anderer.kurscode
            and self.kursname == anderer.kursname
            and self.ects == anderer.ects
            and {leistung.form for leistung in self.pruefungsleistungen}
            == {leistung.form for leistung in anderer.pruefungsleistungen}
        )

class Modul:
    """Ein Modul bündelt mehrere Kurse. Die Gesamt-ECTS ergeben sich
    aus der Summe der Kurse, deshalb speichere ich sie nicht extra."""

    def __init__(self, modulname: str, kurse: list[Kurs]) -> None:
        self.modulname = nicht_leerer_text(modulname, "Der Modulname")

        if not isinstance(kurse, list):
            raise TypeError("Die Kurse müssen als Liste übergeben werden.")
        if len(kurse) == 0:
            raise ValueError("Ein Modul braucht mindestens einen Kurs.")

        # Kurse durchgehen: Typ prüfen und gleiche Kurscodes abfangen.
        gesehene_kurscodes = set()
        for kurs in kurse:
            if not isinstance(kurs, Kurs):
                raise TypeError(
                    "Jeder Eintrag in der Kursliste muss ein Kurs-Objekt sein."
                )
            if kurs.kurscode in gesehene_kurscodes:
                raise ValueError(
                    f"Der Kurscode '{kurs.kurscode}' kommt im Modul doppelt vor."
                )
            gesehene_kurscodes.add(kurs.kurscode)

        # Eine eigene Liste verwenden, damit Änderungen an der
        # übergebenen Liste die Kurszuordnung nicht verändern.
        self._kurse = kurse.copy()

    @property
    def ects(self) -> int:
        return sum(kurs.ects for kurs in self._kurse)

    @property
    def kurse(self) -> tuple[Kurs, ...]:
        return tuple(self._kurse)


class Wahlbereich:
    """Ein Wahlbereich, aus dem eine festgelegte Anzahl Module gewählt wird."""

    def __init__(
        self,
        bezeichnung: str,
        erforderliche_anzahl: int
    ) -> None:
        self.bezeichnung = nicht_leerer_text(bezeichnung, "Die Bezeichnung")
        self.erforderliche_anzahl = positive_ganzzahl(
            erforderliche_anzahl, "Die erforderliche Anzahl"
        )


class Modulzuordnung:
    """Ordnet ein Modul einem Studienablaufplan zu - entweder als Pflicht
    oder als Wahlpflicht. Bei Wahlpflicht gehört immer ein Wahlbereich dazu."""

    def __init__(
        self,
        modul: Modul,
        art: ModulzuordnungsArt,
        reihenfolge: int | None = None,
        wahlbereich: Wahlbereich | None = None
    ) -> None:
        if not isinstance(modul, Modul):
            raise TypeError("Das Modul muss ein Modul-Objekt sein.")
        if not isinstance(art, ModulzuordnungsArt):
            raise TypeError("'art' muss ein Wert aus ModulzuordnungsArt sein.")

        # Reihenfolge ist optional; wenn gesetzt, muss sie positiv sein.
        if reihenfolge is not None:
            positive_ganzzahl(reihenfolge, "Die Reihenfolge")

        if wahlbereich is not None and not isinstance(wahlbereich, Wahlbereich):
            raise TypeError("Der Wahlbereich muss ein Wahlbereich-Objekt sein.")

        # Pflicht und Wahlbereich schließen sich aus, Wahlpflicht braucht einen.
        if art == ModulzuordnungsArt.PFLICHT and wahlbereich is not None:
            raise ValueError(
                "Ein Pflichtmodul darf keinem Wahlbereich zugeordnet werden."
            )
        if art == ModulzuordnungsArt.WAHLPFLICHT and wahlbereich is None:
            raise ValueError(
                "Ein Wahlpflichtmodul braucht einen Wahlbereich."
            )

        self.modul = modul
        self.art = art
        self.reihenfolge = reihenfolge
        self.wahlbereich = wahlbereich


class Studierender:
    """Name und Matrikelnummer einer studierenden Person."""

    def __init__(self, name: str, matrikelnummer: str) -> None:
        self.name = nicht_leerer_text(name, "Der Name")
        # Matrikelnummer bewusst als String - sonst gingen führende Nullen
        # wie bei "00123" verloren.
        self.matrikelnummer = nicht_leerer_text(
            matrikelnummer, "Die Matrikelnummer"
        )


class Studiengang:
    """Ein Studiengang mit Hochschule und den insgesamt nötigen ECTS."""

    def __init__(
        self,
        bezeichnung: str,
        hochschule: str,
        gesamte_ects: int
    ) -> None:
        self.bezeichnung = nicht_leerer_text(bezeichnung, "Die Bezeichnung")
        self.hochschule = nicht_leerer_text(hochschule, "Die Hochschule")
        self.gesamte_ects = positive_ganzzahl(
            gesamte_ects, "Die Gesamtzahl der ECTS"
        )


class Zeitmodell(Enum):
    VOLLZEIT = "VOLLZEIT"
    TEILZEIT_I = "TEILZEIT_I"
    TEILZEIT_II = "TEILZEIT_II"


class Semester:
    """Ein Plansemester mit vorgesehenen ECTS und seinen Modulzuordnungen."""

    def __init__(
        self,
        semester_nummer: int,
        erforderliche_ects: int
    ) -> None:
        self.semester_nummer = positive_ganzzahl(
            semester_nummer, "Die Semesternummer"
        )
        self.erforderliche_ects = positive_ganzzahl(
            erforderliche_ects, "Die erforderlichen ECTS"
        )
        self._modulzuordnungen: list[Modulzuordnung] = []

    def modul_hinzufuegen(self, zuordnung: Modulzuordnung) -> None:
        """Hängt eine Modulzuordnung an - aber kein Modul doppelt."""
        if not isinstance(zuordnung, Modulzuordnung):
            raise TypeError("Erwartet wird ein Modulzuordnung-Objekt.")

        # Vergleich über 'is', es geht um das konkrete Modulobjekt.
        for vorhandene_zuordnung in self._modulzuordnungen:
            if vorhandene_zuordnung.modul is zuordnung.modul:
                raise ValueError(
                    f"Das Modul '{zuordnung.modul.modulname}' ist diesem "
                    "Semester schon zugeordnet."
                )

        self._modulzuordnungen.append(zuordnung)

    @property
    def modulzuordnungen(self) -> tuple[Modulzuordnung, ...]:
        return tuple(self._modulzuordnungen)


class Studienablaufplan:
    """Verbindet einen Studiengang mit einem Zeitmodell und seinen Semesterabschnitten."""

    def __init__(
        self,
        studiengang: Studiengang,
        zeitmodell: Zeitmodell,
        regelstudienzeit_monate: int,
        semester: list[Semester]
    ) -> None:
        if not isinstance(studiengang, Studiengang):
            raise TypeError("Der Studiengang muss ein Studiengang-Objekt sein.")
        if not isinstance(zeitmodell, Zeitmodell):
            raise TypeError("Das Zeitmodell muss ein Wert aus Zeitmodell sein.")

        regelstudienzeit_monate = positive_ganzzahl(
            regelstudienzeit_monate, "Die Regelstudienzeit in Monaten"
        )

        if not isinstance(semester, list):
            raise TypeError("Die Semester müssen als Liste übergeben werden.")
        if len(semester) == 0:
            raise ValueError("Der Plan braucht mindestens ein Semester.")

        for plansemester in semester:
            if not isinstance(plansemester, Semester):
                raise TypeError(
                    "Jeder Listeneintrag muss ein Semester-Objekt sein."
                )

        # Die Nummern müssen 1, 2, 3, ... ohne Lücken sein. Ich vergleiche
        # die tatsächliche Nummer mit der erwarteten Position.
        for erwartete_nummer, plansemester in enumerate(semester, start=1):
            if plansemester.semester_nummer != erwartete_nummer:
                raise ValueError(
                    "Die Semesternummern müssen lückenlos bei 1 starten. "
                    f"Erwartet: {erwartete_nummer}, "
                    f"bekommen: {plansemester.semester_nummer}."
                )

        # Summe der Plan-ECTS muss zum Studiengang passen.
        gesamte_plan_ects = sum(s.erforderliche_ects for s in semester)
        if gesamte_plan_ects != studiengang.gesamte_ects:
            raise ValueError(
                f"Die Summe der Semester-ECTS ({gesamte_plan_ects}) passt nicht "
                f"zu den ECTS des Studiengangs ({studiengang.gesamte_ects})."
            )

        # Modellregel: Jedes Plansemester dauert sechs Monate.
        if len(semester) * 6 != regelstudienzeit_monate:
            raise ValueError(
                "Regelstudienzeit und Semesteranzahl passen nicht zusammen "
                "(sechs Monate je Semester)."
            )

        self.studiengang = studiengang
        self.zeitmodell = zeitmodell
        self.regelstudienzeit_monate = regelstudienzeit_monate
        # wieder eine Kopie, siehe Kommentar bei Modul
        self._semester = semester.copy()

        self.modulzuordnungen_pruefen()

    def modulzuordnungen_pruefen(self) -> None:
        """Prüft, ob jedes Modul im Plan nur einmal zugeordnet ist."""
        semester_nach_modul: dict[tuple[str, tuple[str, ...]], int] = {}

        for semester in self.semester:
            for zuordnung in semester.modulzuordnungen:
                modul = zuordnung.modul
                kurscodes = tuple(sorted(kurs.kurscode for kurs in modul.kurse))
                schluessel = (modul.modulname, kurscodes)

                if schluessel in semester_nach_modul:
                    bisher = semester_nach_modul[schluessel]
                    raise ValueError(
                        f"Modul '{modul.modulname}' ist Semester {bisher} "
                        f"bereits zugeordnet. Weitere Zuordnung in Semester "
                        f"{semester.semester_nummer}."
                    )

                semester_nach_modul[schluessel] = semester.semester_nummer

    @property
    def anzahl_semester(self) -> int:
        return len(self._semester)

    @property
    def semester(self) -> tuple[Semester, ...]:
        return tuple(self._semester)



class Pruefungsversuch:
    """Ein einzelner Prüfungsversuch. Note, Abgabe und ein möglicher
    Deaktivierungsgrund (bewertet / durch Korrektur hinfällig) liegen hier."""

    # Zulässige Notenstufen unseres Modells. 5.0 bedeutet nicht bestanden.
    ERLAUBTE_NOTEN = (
        1.0, 1.3, 1.7, 2.0, 2.3, 2.7,
        3.0, 3.3, 3.7, 4.0, 5.0,
    )

    def __init__(
        self,
        eintrags_id: int,
        versuchsnummer: int,
        abgabetermin: date | None = None
    ) -> None:
        self.eintrags_id = positive_ganzzahl(eintrags_id, "Die eintrags_id")

        # Unser Modell erlaubt die Versuchsnummern 1 bis 3.
        if isinstance(versuchsnummer, bool) or not isinstance(versuchsnummer, int):
            raise TypeError("Die versuchsnummer muss eine ganze Zahl sein.")
        if versuchsnummer not in (1, 2, 3):
            raise ValueError("Die versuchsnummer muss 1, 2 oder 3 sein.")
        self.versuchsnummer = versuchsnummer

        # 'type is date' statt isinstance, weil datetime von date erbt und
        # ich hier keine Uhrzeit mitschleppen will.
        if abgabetermin is not None and type(abgabetermin) is not date:
            raise TypeError("Der abgabetermin muss ein date oder None sein.")
        self.abgabetermin = abgabetermin

        self._note = None
        self.abgabedatum = None
        self.deaktivierungsgrund = None

    @property
    def note(self) -> float | None:
        return self._note

    @property
    def aktiv(self) -> bool:
        return self.deaktivierungsgrund is None

    @property
    def bestanden(self) -> bool | None:
        # Ohne Note gibt es noch kein Ergebnis -> None.
        if self.note is None:
            return None
        return self.note <= 4.0

    def _note_pruefen(self, note, bezeichnung: str) -> float:
        """Gemeinsame Prüfung für bewerten() und _note_korrigieren()."""
        wert = zahl_ohne_bool(note, bezeichnung)
        if wert not in self.ERLAUBTE_NOTEN:
            raise ValueError(
                f"{wert} ist keine gültige Note. "
                f"Erlaubt: {self.ERLAUBTE_NOTEN}"
            )
        return wert

    def abgeben(self, abgabedatum: date) -> None:
        if not self.aktiv:
            raise ValueError("Ein inaktiver Versuch kann nicht abgegeben werden.")
        if self.abgabedatum is not None:
            raise ValueError("Für diesen Versuch gibt es schon eine Abgabe.")
        if type(abgabedatum) is not date:
            raise TypeError("Das Abgabedatum muss ein date ohne Uhrzeit sein.")

        self.abgabedatum = abgabedatum

    def bewerten(self, note: float) -> None:
        if not self.aktiv:
            raise ValueError("Ein inaktiver Versuch kann nicht bewertet werden.")
        if self.abgabedatum is None:
            raise ValueError("Ohne Abgabe gibt es nichts zu bewerten.")
        if self.note is not None:
            raise ValueError("Dieser Versuch wurde bereits bewertet.")

        self._note = self._note_pruefen(note, "Die Note")
        self.deaktivierungsgrund = Deaktivierungsgrund.BEWERTET

    @property
    def status(self) -> Versuchstatus:
        # Reihenfolge ist wichtig: hinfällig schlägt alles andere.
        if (
            self.deaktivierungsgrund
            == Deaktivierungsgrund.DURCH_NOTENKORREKTUR_HINFAELLIG
        ):
            return Versuchstatus.HINFAELLIG

        if self.note is not None:
            return (
                Versuchstatus.BESTANDEN if self.bestanden
                else Versuchstatus.NICHT_BESTANDEN
            )

        # Keine Note: dann entscheidet, ob schon abgegeben wurde.
        if self.abgabedatum is not None:
            return Versuchstatus.ABGEGEBEN
        return Versuchstatus.ANGELEGT

    def _als_hinfaellig_markieren(self) -> None:
        self.deaktivierungsgrund = (
            Deaktivierungsgrund.DURCH_NOTENKORREKTUR_HINFAELLIG
        )

    def _note_korrigieren(self, neue_note: float) -> None:
        # Korrigieren geht nur, wenn überhaupt eine Note da ist.
        if self.note is None:
            raise ValueError("Keine zu korrigierende Note vorhanden.")
        self._note = self._note_pruefen(neue_note, "Die neue Note")


class Belegung:
    """Die Belegung eines Kurses durch eine Person. Sie ist entweder
    regulär (dann laufen Prüfungsversuche darüber) oder anerkannt
    (dann gilt der Kurs sofort als bestanden)."""

    def __init__(
            self,
            kurs: Kurs,
            art: BelegungsArt = BelegungsArt.REGULAER,
            anerkennungsnote: float | None = None,
            belegungsdatum: date | None = None,
    ) -> None:
        if not isinstance(kurs, Kurs):
            raise TypeError("Der Kurs muss ein Kurs-Objekt sein.")

        if not isinstance(art, BelegungsArt):
            raise TypeError(
                "Die Belegungsart muss aus BelegungsArt stammen."
            )

        # Eine Anerkennungsnote ist nur bei einer Anerkennung erlaubt.
        if art == BelegungsArt.REGULAER and anerkennungsnote is not None:
            raise ValueError(
                "Eine reguläre Belegung darf keine Anerkennungsnote haben."
            )

        if anerkennungsnote is not None:
            anerkennungsnote = zahl_ohne_bool(
                anerkennungsnote,
                "Die Anerkennungsnote",
            )
            if not 1.0 <= anerkennungsnote <= 4.0:
                raise ValueError(
                    "Die Anerkennungsnote muss zwischen 1.0 und 4.0 liegen."
                )

        if belegungsdatum is not None and type(belegungsdatum) is not date:
            raise TypeError(
                "Das Belegungsdatum muss ein date-Objekt oder None sein."
            )

        self.kurs = kurs
        self.art = art
        self.anerkennungsnote = anerkennungsnote
        self._belegungsdatum = belegungsdatum
        self._pruefungsleistung: Pruefungsleistung | None = None

        self._pruefungsversuche: list[Pruefungsversuch] = []
        self._naechste_eintrags_id: int = 1
        self.startdatum: date | None = None

    @property
    def belegungsdatum(self) -> date | None:
        """Liefert das tatsächliche Belegungsdatum, sofern bekannt."""
        return self._belegungsdatum

    @property
    def pruefungsleistung(self) -> Pruefungsleistung | None:
        """Liefert die gewählte Prüfungsoption oder None."""
        return self._pruefungsleistung

    def pruefungsleistung_waehlen(
        self,
        pruefungsleistung: Pruefungsleistung,
    ) -> None:
        """Wählt eine angebotene Prüfungsoption vor dem ersten Versuch."""
        if not isinstance(pruefungsleistung, Pruefungsleistung):
            raise TypeError(
                "Die Prüfungsleistung muss ein "
                "Pruefungsleistung-Objekt sein."
            )

        if self.art == BelegungsArt.ANERKANNT:
            raise ValueError(
                "Für eine anerkannte Belegung kann keine "
                "Prüfungsleistung gewählt werden."
            )

        if not any(
            angebot is pruefungsleistung
            for angebot in self.kurs.pruefungsleistungen
        ):
            raise ValueError(
                "Die Prüfungsleistung gehört nicht zum "
                "Angebot dieses Kurses."
            )

        if self._pruefungsleistung is pruefungsleistung:
            return

        if self._pruefungsversuche:
            raise ValueError(
                "Die Prüfungsleistung kann nach Anlage eines "
                "Prüfungsversuchs nicht mehr geändert werden."
            )

        self._pruefungsleistung = pruefungsleistung

    def _zaehlende_versuche(self) -> int:
        """Zählt Versuche, die ein Limit verbrauchen - also abgegebene oder
        benotete. Reine Historieneinträge (hinfällig, nie bearbeitet)
        zählen nicht mit."""
        return sum(
            1 for v in self._pruefungsversuche
            if v.abgabedatum is not None or v.note is not None
        )

    @property
    def bearbeitungsstatus(self) -> Bearbeitungsstatus:
        """Der aktuelle Stand der Belegung, abgeleitet aus Art, Startdatum
        und Versuchen. Ein bestandener Versuch gewinnt immer; eine Abgabe
        ohne Note hält die Belegung 'in Bewertung'."""
        if self.art == BelegungsArt.ANERKANNT:
            return Bearbeitungsstatus.BESTANDEN

        if any(
            v.status == Versuchstatus.BESTANDEN
            for v in self._pruefungsversuche
        ):
            return Bearbeitungsstatus.BESTANDEN

        # Abgegeben, aber noch nicht benotet - auch beim dritten Versuch.
        if any(
            v.status == Versuchstatus.ABGEGEBEN
            for v in self._pruefungsversuche
        ):
            return Bearbeitungsstatus.IN_BEWERTUNG

        zaehlende = self._zaehlende_versuche()

        # Drei verbrauchte Versuche, kein Bestehen, nichts mehr offen.
        if zaehlende >= 3:
            return Bearbeitungsstatus.ENDGUELTIG_NICHT_BESTANDEN

        # Schon ein Versuch verbraucht zählt als Bearbeitungsbeginn,
        # auch ohne explizit gesetztes Startdatum.
        if self.startdatum is not None or zaehlende > 0:
            return Bearbeitungsstatus.IN_BEARBEITUNG

        return Bearbeitungsstatus.BELEGT

    @property
    def abschlussnote(self) -> float | None:
        """Die Note, die in den Schnitt eingeht: bei Anerkennung die
        Anerkennungsnote, sonst die Note des bestandenen Versuchs."""
        if self.art == BelegungsArt.ANERKANNT:
            return self.anerkennungsnote

        for versuch in self._pruefungsversuche:
            if versuch.status == Versuchstatus.BESTANDEN:
                return versuch.note

        return None

    @property
    def abschlussdatum(self) -> date | None:
        """Liefert das Abgabedatum des bestandenen Prüfungsversuchs."""
        if self.art == BelegungsArt.ANERKANNT:
            return None

        for versuch in self._pruefungsversuche:
            if versuch.status == Versuchstatus.BESTANDEN:
                return versuch.abgabedatum

        return None

    @property
    def erreichte_ects(self) -> int:
        if self.bearbeitungsstatus == Bearbeitungsstatus.BESTANDEN:
            return self.kurs.ects
        return 0

    def _versuch_finden(self, eintrags_id: int) -> Pruefungsversuch:
        positive_ganzzahl(eintrags_id, "Die eintrags_id")

        for versuch in self._pruefungsversuche:
            if versuch.eintrags_id == eintrags_id:
                return versuch

        raise ValueError(
            f"Kein Prüfungsversuch mit der ID {eintrags_id} gefunden."
        )

    @property
    def pruefungsversuche(self) -> tuple[Pruefungsversuch, ...]:
        """Alle Versuche inklusive der hinfälligen Historieneinträge."""
        return tuple(self._pruefungsversuche)

    def pruefungsversuch_anlegen(
        self, abgabetermin: date | None = None
    ) -> Pruefungsversuch:
        if self.art == BelegungsArt.ANERKANNT:
            raise ValueError(
                "Für eine anerkannte Belegung können "
                "keine Prüfungsversuche angelegt werden."
            )

        if (
                self.kurs.pruefungsleistungen
                and self.pruefungsleistung is None
        ):
            raise ValueError(
                "Bitte wähle vor dem Anlegen eines "
                "Prüfungsversuchs eine Prüfungsform aus."
            )

        zaehlende_versuche = self._zaehlende_versuche()

        if zaehlende_versuche >= 3:
            raise ValueError("Es sind bereits 3 Prüfungsversuche verbraucht.")

        # Es darf nur ein aktiver Versuch gleichzeitig offen sein, und nach
        # dem Bestehen braucht es gar keinen neuen mehr.
        for versuch in self._pruefungsversuche:
            if versuch.aktiv:
                raise ValueError("Es läuft schon ein aktiver Prüfungsversuch.")
            if versuch.status == Versuchstatus.BESTANDEN:
                raise ValueError("Die Prüfung ist bereits bestanden.")

        neuer_versuch = Pruefungsversuch(
            eintrags_id=self._naechste_eintrags_id,
            versuchsnummer=zaehlende_versuche + 1,
            abgabetermin=abgabetermin
        )
        self._pruefungsversuche.append(neuer_versuch)
        self._naechste_eintrags_id += 1  # IDs bleiben über die Historie eindeutig
        return neuer_versuch

    def bearbeitung_starten(self, startdatum: date) -> None:
        """Hält den Bearbeitungsbeginn fest. Einmal gesetzt bleibt er stehen,
        und bei schon abgeschlossener Belegung ergibt ein Start keinen Sinn."""
        if self.startdatum is not None:
            raise ValueError("Die Bearbeitung wurde bereits gestartet.")
        if type(startdatum) is not date:
            raise TypeError("Das Startdatum muss ein date ohne Uhrzeit sein.")
        if self.bearbeitungsstatus in (
            Bearbeitungsstatus.BESTANDEN,
            Bearbeitungsstatus.ENDGUELTIG_NICHT_BESTANDEN,
        ):
            raise ValueError("Die Belegung ist schon abgeschlossen.")

        self.startdatum = startdatum

    def abgabe_erfassen(
        self, eintrags_id: int, abgabedatum: date
    ) -> None:
        self._versuch_finden(eintrags_id).abgeben(abgabedatum)

    def note_erfassen(self, eintrags_id: int, note: float) -> None:
        """Bewertet einen Versuch. War es ein Fehlversuch und sind noch
        Versuche übrig, wird direkt der nächste angelegt."""
        versuch = self._versuch_finden(eintrags_id)
        versuch.bewerten(note)

        if versuch.bestanden is False and self._zaehlende_versuche() < 3:
            self.pruefungsversuch_anlegen()

    def note_korrigieren(
        self,
        eintrags_id: int,
        neue_note: float,
        bestaetigt: bool = False
    ) -> None:
        """Korrigiert die Note eines bereits bewerteten Versuchs.

        Wird aus einem Fehlversuch nachträglich ein Bestehen, werden spätere
        Versuche hinfällig - wurden die aber schon bearbeitet, muss der Aufrufer
        das mit bestaetigt=True ausdrücklich absegnen. Umgekehrt (Bestehen ->
        Nichtbestehen) lege ich bei Bedarf einen neuen Versuch nach.

        Die Bestätigung habe ich eingebaut, um eine unabsichtliche Änderung
        zu verhindern - ein Folgeversuch wurde ja nicht ohne Grund bearbeitet.
        """
        if not isinstance(bestaetigt, bool):
            raise TypeError("'bestaetigt' muss True oder False sein.")

        versuch = self._versuch_finden(eintrags_id)

        if versuch.status == Versuchstatus.HINFAELLIG:
            raise ValueError(
                f"Versuch {eintrags_id} ist hinfällig und nicht mehr korrigierbar."
            )
        if versuch.note is None:
            raise ValueError("Keine zu korrigierende Note vorhanden.")

        neue_note = zahl_ohne_bool(neue_note, "Die neue Note")
        if neue_note not in Pruefungsversuch.ERLAUBTE_NOTEN:
            raise ValueError(f"Die Note {neue_note} ist keine gültige Stufe.")

        # Merken, in welche Richtung sich das Ergebnis dreht - vor der Änderung.
        wird_bestanden = versuch.bestanden is False and neue_note <= 4.0
        wird_nicht_bestanden = versuch.bestanden is True and neue_note > 4.0

        # Alle späteren, noch gültigen Versuche (über die ID bestimmt).
        folgeversuche = [
            v for v in self._pruefungsversuche
            if v.eintrags_id > versuch.eintrags_id
            and v.status != Versuchstatus.HINFAELLIG
        ]

        # Würde ein bereits bearbeiteter Folgeversuch verfallen, braucht es
        # das ausdrückliche OK.
        folge_schon_bearbeitet = any(
            v.abgabedatum is not None or v.note is not None
            for v in folgeversuche
        )
        if wird_bestanden and folge_schon_bearbeitet and not bestaetigt:
            raise BestaetigungErforderlich(
                "Durch die Korrektur ist die Prüfung bestanden. "
                "Mindestens ein bereits abgegebener oder benoteter "
                "Folgeversuch würde dadurch hinfällig. "
                "Möchtest du die Änderung wirklich durchführen?"
            )

        versuch._note_korrigieren(neue_note)

        if wird_bestanden:
            # Hinfällige Folgeversuche bleiben in der Historie, damit sich der
            # Verlauf später bei Rückfragen besser nachvollziehen lässt.
            for v in folgeversuche:
                v._als_hinfaellig_markieren()

        elif wird_nicht_bestanden:
            # Nur nachlegen, wenn nichts mehr offen/bestanden ist und noch Luft
            # bis zum Limit besteht.
            weiterer_versuch_vorhanden = any(
                v.aktiv or v.status == Versuchstatus.BESTANDEN
                for v in self._pruefungsversuche
            )
            if self._zaehlende_versuche() < 3 and not weiterer_versuch_vorhanden:
                self.pruefungsversuch_anlegen()


class Einschreibung:
    """Bringt eine studierende Person mit ihrem Studienablaufplan zusammen
    und hält fest, welche Kurse belegt und welche Wahlpflichtmodule
    persönlich gewählt wurden."""

    def __init__(
        self,
        studierender: Studierender,
        studienablaufplan: Studienablaufplan,
        einschreibedatum: date,
        geplantes_abschlussdatum: date
    ) -> None:
        if not isinstance(studierender, Studierender):
            raise TypeError("Erwartet wird ein Studierender-Objekt.")
        if not isinstance(studienablaufplan, Studienablaufplan):
            raise TypeError("Erwartet wird ein Studienablaufplan-Objekt.")
        if type(einschreibedatum) is not date:
            raise TypeError("Das Einschreibedatum muss ein date ohne Uhrzeit sein.")
        if type(geplantes_abschlussdatum) is not date:
            raise TypeError("Das Abschlussdatum muss ein date ohne Uhrzeit sein.")
        if geplantes_abschlussdatum <= einschreibedatum:
            raise ValueError("Der geplante Abschluss muss nach dem Start liegen.")

        self.studierender = studierender
        self.studienablaufplan = studienablaufplan
        self.einschreibedatum = einschreibedatum
        self.geplantes_abschlussdatum = geplantes_abschlussdatum
        self.tatsaechliches_abschlussdatum: date | None = None

        self._belegungen: list[Belegung] = []
        self._gewaehlte_wahlmodule: list[Modul] = []

    def kurs_belegen(
            self,
            kurs: Kurs,
            art: BelegungsArt = BelegungsArt.REGULAER,
            anerkennungsnote: float | None = None,
            belegungsdatum: date | None = None,
    ) -> Belegung:
        """Legt eine Belegung an. Steckt der Kurscode schon im Studienplan,
        müssen Name und ECTS exakt dazu passen. Kurse außerhalb des Plans
        darf man trotzdem belegen (z. B. freiwillige Zusatzkurse)."""
        if not isinstance(kurs, Kurs):
            raise TypeError("Der Kurs muss ein Kurs-Objekt sein.")

        # Bei gleichem Kurscode müssen die Kursdaten zum Plan passen.
        for semester in self.studienablaufplan.semester:
            for zuordnung in semester.modulzuordnungen:
                for plan_kurs in zuordnung.modul.kurse:
                    if plan_kurs.kurscode != kurs.kurscode:
                        continue

                    if not plan_kurs.hat_gleiche_kursdaten(kurs):
                        raise ValueError(
                            f"Die Angaben zum Kurs '{kurs.kurscode}' "
                            "widersprechen dem Studienablaufplan. "
                            "Kursname, ECTS und Prüfungsformen müssen übereinstimmen."
                        )

        # Denselben Kurscode nicht zweimal belegen.
        for vorhandene_belegung in self._belegungen:
            if vorhandene_belegung.kurs.kurscode == kurs.kurscode:
                raise ValueError(
                    f"Der Kurs '{kurs.kursname}' ({kurs.kurscode}) ist schon belegt."
                )

        # Belegung prüft Art, Anerkennungsnote und Belegungsdatum.
        neue_belegung = Belegung(
            kurs=kurs,
            art=art,
            anerkennungsnote=anerkennungsnote,
            belegungsdatum=belegungsdatum,
        )
        self._belegungen.append(neue_belegung)
        return neue_belegung

    @property
    def belegungen(self) -> tuple[Belegung, ...]:
        return tuple(self._belegungen)

    def _modulzuordnung_finden(self, modul: Modul) -> Modulzuordnung:
        """Liefert die Zuordnung dieses Moduls im eigenen Plan - oder wirft
        einen Fehler, wenn das Modul gar nicht zum Plan gehört."""
        if not isinstance(modul, Modul):
            raise TypeError("Erwartet wird ein Modul-Objekt.")

        for semester in self.studienablaufplan.semester:
            for zuordnung in semester.modulzuordnungen:
                if zuordnung.modul is modul:
                    return zuordnung

        raise ValueError(
            f"Das Modul '{modul.modulname}' gehört nicht zum Studienablaufplan."
        )

    def modul_bestanden(self, modul: Modul) -> bool:
        """True, wenn jeder Kurs des Moduls bestanden ist."""
        self._modulzuordnung_finden(modul)  # wirft, falls Modul fremd ist

        for kurs in modul.kurse:
            passende_belegung = next(
                (b for b in self._belegungen if b.kurs.kurscode == kurs.kurscode),
                None,
            )
            # Fehlt ein Kurs oder ist er nicht bestanden -> Modul nicht bestanden.
            if (
                passende_belegung is None
                or passende_belegung.bearbeitungsstatus
                != Bearbeitungsstatus.BESTANDEN
            ):
                return False

        return True

    def _wahlbereiche_erfuellt(self) -> bool:
        """True, wenn in jedem Wahlbereich genug gewählte Module bestanden sind."""
        for semester in self.studienablaufplan.semester:
            for zuordnung in semester.modulzuordnungen:
                if zuordnung.art != ModulzuordnungsArt.WAHLPFLICHT:
                    continue

                wahlbereich = zuordnung.wahlbereich
                bestandene_im_bereich = 0

                for gewaehltes_modul in self._gewaehlte_wahlmodule:
                    gewaehlte_zuordnung = self._modulzuordnung_finden(
                        gewaehltes_modul
                    )
                    if (
                        gewaehlte_zuordnung.wahlbereich is wahlbereich
                        and self.modul_bestanden(gewaehltes_modul)
                    ):
                        bestandene_im_bereich += 1

                if bestandene_im_bereich < wahlbereich.erforderliche_anzahl:
                    return False

        return True

    @property
    def abschluss_erreicht(self) -> bool:
        """Sind alle fachlichen Abschlussvoraussetzungen erfüllt?"""
        if self.ausstehende_ects > 0:
            return False

        # Jedes Pflichtmodul muss komplett bestanden sein.
        for semester in self.studienablaufplan.semester:
            for zuordnung in semester.modulzuordnungen:
                if zuordnung.art == ModulzuordnungsArt.PFLICHT:
                    if not self.modul_bestanden(zuordnung.modul):
                        return False

        return self._wahlbereiche_erfuellt()

    @property
    def status(self) -> EinschreibungsStatus:
        if self.abschluss_erreicht:
            return EinschreibungsStatus.ABGESCHLOSSEN
        return EinschreibungsStatus.IN_STUDIUM

    def wahlmodul_waehlen(self, modul: Modul) -> None:
        """Wählt ein Wahlpflichtmodul aus, sofern der Wahlbereich noch Platz hat."""
        zuordnung = self._modulzuordnung_finden(modul)  # prüft auch die Zugehörigkeit

        if zuordnung.art != ModulzuordnungsArt.WAHLPFLICHT:
            raise ValueError(
                f"Das Modul '{modul.modulname}' ist kein Wahlpflichtmodul."
            )
        if any(m is modul for m in self._gewaehlte_wahlmodule):
            raise ValueError(
                f"Das Modul '{modul.modulname}' wurde schon gewählt."
            )

        # Wie viele Module habe ich in diesem Wahlbereich bereits gewählt?
        bereits_gewaehlt = sum(
            1 for m in self._gewaehlte_wahlmodule
            if self._modulzuordnung_finden(m).wahlbereich is zuordnung.wahlbereich
        )
        if bereits_gewaehlt >= zuordnung.wahlbereich.erforderliche_anzahl:
            raise ValueError(
                f"Im Wahlbereich '{zuordnung.wahlbereich.bezeichnung}' sind "
                f"schon {zuordnung.wahlbereich.erforderliche_anzahl} Module gewählt."
            )

        self._gewaehlte_wahlmodule.append(modul)

    @staticmethod
    def _monate_addieren(startdatum: date, monate: int) -> date:
        """Addiert Monate auf ein Datum. Landet man in einem kürzeren Monat
        (z. B. 31.1. + 1 Monat), wird dessen letzter Tag genommen."""
        if type(startdatum) is not date:
            raise TypeError("Das Startdatum muss ein date ohne Uhrzeit sein.")
        if isinstance(monate, bool) or not isinstance(monate, int):
            raise TypeError("Die Monate müssen eine ganze Zahl sein.")
        if monate < 0:
            raise ValueError("Die Monate dürfen nicht negativ sein.")

        # Über einen fortlaufenden Monatsindex rechnen, dann Jahr/Monat zurück.
        monatsindex = startdatum.year * 12 + startdatum.month - 1 + monate
        zieljahr = monatsindex // 12
        zielmonat = monatsindex % 12 + 1

        letzter_tag = monthrange(zieljahr, zielmonat)[1]
        zieltag = min(startdatum.day, letzter_tag)
        return date(zieljahr, zielmonat, zieltag)

    @property
    def planmaessiges_abschlussdatum(self) -> date:
        """Berechnet das reguläre Studienende laut Regelstudienzeit des Plans."""
        return self._monate_addieren(
            self.einschreibedatum,
            self.studienablaufplan.regelstudienzeit_monate,
        )

    def zeitsemester_berechnen(self, stichtag: date) -> int:
        """In welchem Zeitsemester (6-Monats-Abschnitt ab Einschreibung) liegt
        der Stichtag? Zählt auch nach dem Planende einfach weiter."""
        if type(stichtag) is not date:
            raise TypeError("Der Stichtag muss ein date ohne Uhrzeit sein.")
        if stichtag < self.einschreibedatum:
            raise ValueError("Der Stichtag liegt vor dem Einschreibedatum.")

        # Grobe Schätzung über die Kalendermonate ...
        monatsabstand = (
            (stichtag.year - self.einschreibedatum.year) * 12
            + stichtag.month
            - self.einschreibedatum.month
        )
        zeitsemester = monatsabstand // 6 + 1

        # ... und dann am echten Semesterbeginn gegenprüfen, weil der Tag im
        # Monat die Grenze noch nach hinten schieben kann.
        semesterbeginn = self._monate_addieren(
            self.einschreibedatum, (zeitsemester - 1) * 6
        )
        if stichtag < semesterbeginn:
            zeitsemester -= 1

        return zeitsemester

    def soll_ects_berechnen(self, stichtag: date) -> float:
        """Wie viele ECTS sollten bis zum Stichtag geschafft sein? Jedes
        Semester wird in drei Zweimonatsabschnitte geteilt.

        Ich habe mich für die Zwei-Monats-Aufteilung entschieden, um am
        Stichtag den tatsächlichen Soll-Wert anzuzeigen und nicht erst
        nach sechs Monaten einen Sprung zu bekommen.
        """
        self.zeitsemester_berechnen(stichtag)  # validiert den Stichtag

        soll_ects = 0.0
        for semester in self.studienablaufplan.semester:
            for abschnitt in (1, 2, 3):
                monate = (semester.semester_nummer - 1) * 6 + abschnitt * 2
                abschnittsende = self._monate_addieren(
                    self.einschreibedatum, monate
                )
                if stichtag >= abschnittsende:
                    soll_ects += semester.erforderliche_ects / 3

        return soll_ects

    def zeitplanstatus_berechnen(self, stichtag: date) -> Zeitplanstatus:
        """Bewertet den Zeitplan mit Toleranz und Bewertungspuffer.

        Nur erreichte ECTS begründen einen Vorsprung.
        Unbewertete Abgaben können einen Rückstand ausgleichen.

        Da Benotungen teilweise mehr Zeit in Anspruch nehmen, rechne ich
        die noch in Bewertung befindlichen ECTS bewusst als Toleranz
        gegen einen Rückstand ein. Einen tatsächlichen Vorsprung stelle
        ich damit aber nicht dar, denn dafür zählen für mich nur die
        tatsächlich erreichten ECTS.
        """
        soll_ects = self.soll_ects_berechnen(stichtag)
        zeitsemester = self.zeitsemester_berechnen(stichtag)

        semester_index = min(
            zeitsemester,
            self.studienablaufplan.anzahl_semester,
        ) - 1
        plansemester = self.studienablaufplan.semester[semester_index]
        toleranz = plansemester.erforderliche_ects / 3

        # Einen Vorsprung ausschließlich aus erreichten ECTS ableiten.
        differenz = self.erreichte_ects - soll_ects

        if differenz > toleranz and not isclose(
            differenz,
            toleranz,
            rel_tol=0.0,
            abs_tol=1e-9,
        ):
            return Zeitplanstatus.VOR_DEM_ZEITPLAN

        # Bei Rückstand zusätzlich die noch unbewerteten Abgaben beachten.
        differenz_mit_puffer = differenz + self.ects_in_bewertung

        if differenz_mit_puffer < -toleranz and not isclose(
            differenz_mit_puffer,
            -toleranz,
            rel_tol=0.0,
            abs_tol=1e-9,
        ):
            return Zeitplanstatus.HINTER_DEM_ZEITPLAN

        return Zeitplanstatus.IM_ZEITPLAN

    @property
    def gewaehlte_wahlmodule(self) -> tuple[Modul, ...]:
        return tuple(self._gewaehlte_wahlmodule)

    @property
    def relevante_module(self) -> tuple[Modul, ...]:
        """Liefert Pflichtmodule und gewählte Wahlmodule ohne Duplikate."""
        module: list[Modul] = []

        for semester in self.studienablaufplan.semester:
            for zuordnung in semester.modulzuordnungen:
                ist_pflicht = zuordnung.art == ModulzuordnungsArt.PFLICHT
                ist_gewaehltes_wahlmodul = any(
                    gewaehltes_modul is zuordnung.modul
                    for gewaehltes_modul in self.gewaehlte_wahlmodule
                )

                if not (ist_pflicht or ist_gewaehltes_wahlmodul):
                    continue

                bereits_vorhanden = any(
                    vorhandenes_modul is zuordnung.modul
                    for vorhandenes_modul in module
                )
                if not bereits_vorhanden:
                    module.append(zuordnung.modul)

        return tuple(module)

    @property
    def abgeschlossene_module(self) -> tuple[Modul, ...]:
        """Liefert die vollständig bestandenen relevanten Module."""
        module: list[Modul] = []

        for modul in self.relevante_module:
            if self.modul_bestanden(modul):
                module.append(modul)

        return tuple(module)

    def modul_endgueltig_nicht_bestanden(self, modul: Modul) -> bool:
        """Prüft, ob ein Kurs des Moduls endgültig nicht bestanden ist."""
        kurscodes = {kurs.kurscode for kurs in modul.kurse}

        for belegung in self.belegungen:
            if (
                belegung.kurs.kurscode in kurscodes
                and belegung.bearbeitungsstatus
                == Bearbeitungsstatus.ENDGUELTIG_NICHT_BESTANDEN
            ):
                return True

        return False

    @property
    def endgueltig_nicht_bestandene_module(self) -> tuple[Modul, ...]:
        """Liefert die endgültig nicht bestandenen relevanten Module."""
        module: list[Modul] = []

        for modul in self.relevante_module:
            if self.modul_endgueltig_nicht_bestanden(modul):
                module.append(modul)

        return tuple(module)

    def modul_in_bewertung(self, modul: Modul) -> bool:
        """Prüft, ob ausschließlich Bewertungen zum Modulabschluss fehlen."""
        self._modulzuordnung_finden(modul)

        wartet_auf_bewertung = False

        for kurs in modul.kurse:
            belegung: Belegung | None = None

            for vorhandene_belegung in self._belegungen:
                if vorhandene_belegung.kurs.kurscode == kurs.kurscode:
                    belegung = vorhandene_belegung
                    break

            if belegung is None:
                return False

            status = belegung.bearbeitungsstatus

            if status == Bearbeitungsstatus.IN_BEWERTUNG:
                wartet_auf_bewertung = True
            elif status == Bearbeitungsstatus.BESTANDEN:
                continue
            else:
                return False

        return wartet_auf_bewertung

    @property
    def module_in_bewertung(self) -> tuple[Modul, ...]:
        """Liefert die relevanten Module, die auf Bewertungen warten."""
        ergebnis: list[Modul] = []

        for modul in self.relevante_module:
            if self.modul_in_bewertung(modul):
                ergebnis.append(modul)

        return tuple(ergebnis)

    def modul_in_bearbeitung(self, modul: Modul) -> bool:
        """Prüft, ob ein Modul begonnen wurde und noch Bearbeitung erfordert."""
        if (
                self.modul_bestanden(modul)
                or self.modul_endgueltig_nicht_bestanden(modul)
                or self.modul_in_bewertung(modul)
        ):
            return False

        kurscodes = {kurs.kurscode for kurs in modul.kurse}

        for belegung in self.belegungen:
            if belegung.kurs.kurscode not in kurscodes:
                continue

            if (
                    belegung.startdatum is not None
                    or bool(belegung.pruefungsversuche)
                    or belegung.bearbeitungsstatus == Bearbeitungsstatus.BESTANDEN
            ):
                return True

        return False

    @property
    def module_in_bearbeitung(self) -> tuple[Modul, ...]:
        """Liefert die begonnenen, weiterhin bearbeitbaren relevanten Module."""
        module: list[Modul] = []

        for modul in self.relevante_module:
            if self.modul_in_bearbeitung(modul):
                module.append(modul)

        return tuple(module)

    @property
    def nicht_begonnene_module(self) -> tuple[Modul, ...]:
        """Liefert die noch nicht begonnenen relevanten Module."""
        module: list[Modul] = []

        for modul in self.relevante_module:
            if not (
                    self.modul_bestanden(modul)
                    or self.modul_endgueltig_nicht_bestanden(modul)
                    or self.modul_in_bewertung(modul)
                    or self.modul_in_bearbeitung(modul)
            ):
                module.append(modul)

        return tuple(module)

    def _relevante_kurscodes(self) -> set[str]:
        """Liefert die Kurscodes der für den Abschluss relevanten Module."""
        relevante_codes: set[str] = set()

        for modul in self.relevante_module:
            for kurs in modul.kurse:
                relevante_codes.add(kurs.kurscode)

        return relevante_codes

    @property
    def relevante_belegungen(self) -> tuple[Belegung, ...]:
        """Nur die Belegungen, deren Kurscode für den Abschluss zählt."""
        relevante_codes = self._relevante_kurscodes()
        return tuple(
            belegung for belegung in self._belegungen
            if belegung.kurs.kurscode in relevante_codes
        )

    @property
    def erreichte_ects(self) -> int:
        return sum(b.erreichte_ects for b in self.relevante_belegungen)

    @property
    def ects_in_bewertung(self) -> int:
        """Summiert relevante Kurs-ECTS, deren Bewertung noch aussteht."""
        return sum(
            belegung.kurs.ects
            for belegung in self.relevante_belegungen
            if belegung.bearbeitungsstatus
            == Bearbeitungsstatus.IN_BEWERTUNG
        )

    @property
    def ausstehende_ects(self) -> int:
        gesamte_ects = self.studienablaufplan.studiengang.gesamte_ects
        return max(0, gesamte_ects - self.erreichte_ects)

    @property
    def fortschrittssemester(self) -> int:
        """Ermittelt das erste Plansemester, dessen ECTS-Grenze
        noch nicht erreicht ist. Nach der letzten Grenze bleibt
        es beim letzten Plansemester.
        """
        ects_grenze = 0
        erreichte_ects = self.erreichte_ects

        for semester in self.studienablaufplan.semester:
            ects_grenze += semester.erforderliche_ects
            if erreichte_ects < ects_grenze:
                return semester.semester_nummer

        # Alle Grenzen erreicht -> man bleibt im letzten Semester.
        return self.studienablaufplan.anzahl_semester

    @property
    def notendurchschnitt(self) -> float | None:
        """Berechnet den ECTS-gewichteten Schnitt der relevanten Abschlussnoten.
        Ohne anrechenbare Abschlussnote wird None zurückgegeben.
        """
        gewichtete_notensumme = 0.0
        ects_summe = 0

        for belegung in self.relevante_belegungen:
            note = belegung.abschlussnote
            if note is not None:
                gewichtete_notensumme += note * belegung.kurs.ects
                ects_summe += belegung.kurs.ects

        if ects_summe == 0:
            return None
        # Bewusst ungerundet - gerundet wird erst bei der Anzeige.
        return gewichtete_notensumme / ects_summe


@dataclass(frozen=True)
class Ladeergebnis:
    """Rückgabe eines Ladevorgangs: die Einschreibung (falls erfolgreich),
    eine Meldung und optional eine Fehlerart."""

    meldung: str
    einschreibung: Einschreibung | None = None
    fehlerart: LadefehlerArt | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.meldung, str):
            raise TypeError("Die Meldung muss ein String sein.")
        if self.einschreibung is not None and not isinstance(
            self.einschreibung, Einschreibung
        ):
            raise TypeError("'einschreibung' muss None oder eine Einschreibung sein.")
        if self.fehlerart is not None and not isinstance(
            self.fehlerart, LadefehlerArt
        ):
            raise TypeError("'fehlerart' muss None oder eine LadefehlerArt sein.")
        # Irgendwas muss gesetzt sein - sonst ist das Ergebnis aussagelos.
        if self.einschreibung is None and self.fehlerart is None:
            raise ValueError(
                "Einschreibung und Fehlerart dürfen nicht beide None sein."
            )

    @property
    def status(self) -> Ladestatus:
        if self.einschreibung is not None and self.fehlerart is None:
            return Ladestatus.VOLLSTAENDIG
        if self.einschreibung is not None and self.fehlerart is not None:
            return Ladestatus.TEILWEISE
        return Ladestatus.FEHLGESCHLAGEN


@dataclass(frozen=True)
class Speicherergebnis:
    """Rückgabe eines Speichervorgangs: eine Meldung und - falls etwas
    schiefging - die passende Fehlerart."""

    meldung: str
    fehlerart: SpeicherfehlerArt | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.meldung, str):
            raise TypeError("Die Meldung muss ein String sein.")
        if self.fehlerart is not None and not isinstance(
            self.fehlerart, SpeicherfehlerArt
        ):
            raise TypeError("'fehlerart' muss None oder eine SpeicherfehlerArt sein.")

    @property
    def erfolg(self) -> bool:
        return self.fehlerart is None


class Speicher(Protocol):
    """Schnittstelle für beliebige Speicher-Backends (hier: JSON)."""

    def dateien_auflisten(self) -> list[str]:
        ...

    def laden(self, dateiname: str) -> Ladeergebnis:
        ...

    def speichern(
        self,
        einschreibung: Einschreibung,
        dateiname: str
    ) -> Speicherergebnis:
        ...


class JsonSpeicher:
    """Speichert und lädt Einschreibungen als JSON-Dateien."""

    def __init__(self, verzeichnis: str | Path) -> None:
        if not isinstance(verzeichnis, (str, Path)):
            raise TypeError("Das Verzeichnis muss ein str oder Path sein.")
        if isinstance(verzeichnis, str) and not verzeichnis.strip():
            raise ValueError("Ein leerer Pfad ist nicht erlaubt.")

        self._verzeichnis = Path(verzeichnis)

    def dateien_auflisten(self) -> list[str]:
        """Alle .json-Dateien direkt im Speicherordner, alphabetisch sortiert.
        Existiert der Ordner noch nicht, ist die Liste einfach leer."""
        if not self._verzeichnis.exists():
            return []
        if not self._verzeichnis.is_dir():
            raise NotADirectoryError(
                f"'{self._verzeichnis}' ist kein Verzeichnis."
            )

        json_dateien = [
            eintrag.name
            for eintrag in self._verzeichnis.iterdir()
            if eintrag.is_file() and eintrag.suffix.lower() == ".json"
        ]
        return sorted(json_dateien)

    def speichern(
        self,
        einschreibung: Einschreibung,
        dateiname: str
    ) -> Speicherergebnis:
        """Speichert die Einschreibung über eine temporäre JSON-Datei."""
        # Daten vollständig vorbereiten, bevor eine Datei verändert wird.
        try:
            zielpfad = self._dateipfad(dateiname)
            daten = self._einschreibung_zu_daten(einschreibung)
            json_text = json.dumps(
                daten,
                ensure_ascii=False,
                indent=4,
                allow_nan=False
            )
        except (TypeError, ValueError) as fehler:
            return Speicherergebnis(
                meldung=f"Das Speichern konnte nicht vorbereitet werden: {fehler}",
                fehlerart=SpeicherfehlerArt.UNGUELTIGE_DATEN
            )

        temporaerer_pfad: Path | None = None

        try:
            # Das Speicherverzeichnis bei Bedarf anlegen.
            self._verzeichnis.mkdir(parents=True, exist_ok=True)

            # Zuerst in eine temporäre Datei im selben Verzeichnis schreiben.
            with NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self._verzeichnis,
                suffix=".tmp",
                delete=False
            ) as datei:
                temporaerer_pfad = Path(datei.name)
                datei.write(json_text)

            # Erst nach erfolgreichem Schreiben und Schließen ersetzen.
            temporaerer_pfad.replace(zielpfad)

            return Speicherergebnis(
                meldung=f"Die Einschreibung wurde in '{dateiname}' gespeichert."
            )

        except PermissionError as fehler:
            return Speicherergebnis(
                meldung=f"Zugriff verweigert beim Schreiben der Datei: {fehler}",
                fehlerart=SpeicherfehlerArt.ZUGRIFF_VERWEIGERT
            )

        except OSError as fehler:
            if fehler.errno == errno.ENOSPC:
                return Speicherergebnis(
                    meldung=(
                        "Kein Speicherplatz auf dem Datenträger verfügbar: "
                        f"{fehler}"
                    ),
                    fehlerart=SpeicherfehlerArt.SPEICHERPLATZ_VOLL
                )

            return Speicherergebnis(
                meldung=f"Dateisystemfehler beim Speichern: {fehler}",
                fehlerart=SpeicherfehlerArt.DATEISYSTEMFEHLER
            )

        finally:
            # Eine übrig gebliebene temporäre Datei entfernen.
            if temporaerer_pfad is not None:
                try:
                    temporaerer_pfad.unlink(missing_ok=True)
                except OSError:
                    # Das Speicherergebnis beibehalten, auch wenn
                    # die temporäre Datei nicht entfernt werden konnte.
                    pass

    def _dateipfad(self, dateiname: str) -> Path:
        """Baut aus einem reinen Dateinamen den vollen Pfad. Pfadangaben oder
        falsche Endungen werden abgelehnt - niemand soll aus dem Ordner
        ausbrechen können."""
        if not isinstance(dateiname, str):
            raise TypeError("Der Dateiname muss ein String sein.")
        if not dateiname.strip():
            raise ValueError("Der Dateiname darf nicht leer sein.")
        # Trennzeichen bewusst verbieten, damit kein Unterordner/Laufwerk gemeint ist.
        if any(zeichen in dateiname for zeichen in ("/", "\\", ":")):
            raise ValueError(
                "Nur ein Dateiname ohne Pfad erlaubt (kein '/', '\\' oder ':')."
            )
        if Path(dateiname).suffix.lower() != ".json":
            raise ValueError("Der Dateiname muss auf '.json' enden.")

        return self._verzeichnis / dateiname

    @staticmethod
    def _kurs_zu_daten(kurs: Kurs) -> dict:
        """Wandelt einen Kurs einschließlich seiner Prüfungsoptionen um."""
        if not isinstance(kurs, Kurs):
            raise TypeError("Erwartet wird ein Kurs-Objekt.")

        return {
            "kursname": kurs.kursname,
            "kurscode": kurs.kurscode,
            "ects": kurs.ects,
            "pruefungsleistungen": [
                leistung.form.value
                for leistung in kurs.pruefungsleistungen
            ],
        }

    def _modul_zu_daten(self, modul: Modul) -> dict:
        if not isinstance(modul, Modul):
            raise TypeError("Erwartet wird ein Modul-Objekt.")
        # Die berechneten Modul-ECTS speichere ich nicht - sie ergeben sich
        # beim Laden wieder aus den Kursen.
        return {
            "modulname": modul.modulname,
            "kurse": [self._kurs_zu_daten(kurs) for kurs in modul.kurse],
        }

    @staticmethod
    def _wahlbereich_zu_daten(wahlbereich: Wahlbereich) -> dict:
        if not isinstance(wahlbereich, Wahlbereich):
            raise TypeError("Erwartet wird ein Wahlbereich-Objekt.")
        return {
            "bezeichnung": wahlbereich.bezeichnung,
            "erforderliche_anzahl": wahlbereich.erforderliche_anzahl,
        }

    @staticmethod
    def _wahlbereiche_sammeln(
        studienablaufplan: Studienablaufplan
    ) -> list[Wahlbereich]:
        """Sammelt alle Wahlbereiche des Plans - jedes Objekt nur einmal.
        Der Vergleich läuft über 'is', weil zwei Wahlbereiche mit gleichem
        Namen trotzdem verschieden sein dürfen."""
        if not isinstance(studienablaufplan, Studienablaufplan):
            raise TypeError("Erwartet wird ein Studienablaufplan-Objekt.")

        wahlbereiche: list[Wahlbereich] = []
        for semester in studienablaufplan.semester:
            for zuordnung in semester.modulzuordnungen:
                wahlbereich = zuordnung.wahlbereich
                if wahlbereich is not None and not any(
                    vorhandener is wahlbereich for vorhandener in wahlbereiche
                ):
                    wahlbereiche.append(wahlbereich)

        return wahlbereiche

    @staticmethod
    def _wahlbereich_id_ermitteln(
            wahlbereich: Wahlbereich | None,
            wahlbereiche: list[Wahlbereich]
    ) -> int | None:
        """Liefert die 1-basierte Position eines Wahlbereichs in der Liste.
        Pflichtmodule haben keinen -> None."""
        if wahlbereich is None:
            return None
        if not isinstance(wahlbereich, Wahlbereich):
            raise TypeError("Erwartet wird ein Wahlbereich oder None.")

        for kennung, vorhandener in enumerate(wahlbereiche, start=1):
            if vorhandener is wahlbereich:
                return kennung

        raise ValueError("Dieser Wahlbereich steht nicht in der Liste.")

    def _modulzuordnung_zu_daten(
        self,
        zuordnung: Modulzuordnung,
        wahlbereiche: list[Wahlbereich]
    ) -> dict:
        """Serialisiert eine Modulzuordnung. Der Wahlbereich wird nur über
        seine Kennung referenziert, nicht erneut ausgeschrieben."""
        if not isinstance(zuordnung, Modulzuordnung):
            raise TypeError("Erwartet wird eine Modulzuordnung.")
        return {
            "modul": self._modul_zu_daten(zuordnung.modul),
            "art": zuordnung.art.value,
            "reihenfolge": zuordnung.reihenfolge,
            "wahlbereich_id": self._wahlbereich_id_ermitteln(
                zuordnung.wahlbereich, wahlbereiche
            ),
        }

    def _semester_zu_daten(
        self,
        semester: Semester,
        wahlbereiche: list[Wahlbereich]
    ) -> dict:
        if not isinstance(semester, Semester):
            raise TypeError("Erwartet wird ein Semester-Objekt.")
        return {
            "semester_nummer": semester.semester_nummer,
            "erforderliche_ects": semester.erforderliche_ects,
            "modulzuordnungen": [
                self._modulzuordnung_zu_daten(zuordnung, wahlbereiche)
                for zuordnung in semester.modulzuordnungen
            ],
        }

    def _studienablaufplan_zu_daten(
        self,
        studienablaufplan: Studienablaufplan
    ) -> dict:
        """Serialisiert den ganzen Plan. Wahlbereiche landen einmal mit
        Kennung in einer Liste; die Zuordnungen verweisen nur darauf."""
        if not isinstance(studienablaufplan, Studienablaufplan):
            raise TypeError("Erwartet wird ein Studienablaufplan-Objekt.")

        studienablaufplan.modulzuordnungen_pruefen()
        wahlbereiche = self._wahlbereiche_sammeln(studienablaufplan)

        return {
            "studiengang": self._studiengang_zu_daten(
                studienablaufplan.studiengang
            ),
            "zeitmodell": studienablaufplan.zeitmodell.value,
            "regelstudienzeit_monate": (
                studienablaufplan.regelstudienzeit_monate
            ),
            "wahlbereiche": [
                {
                    "id": kennung,
                    "daten": self._wahlbereich_zu_daten(wahlbereich),
                }
                for kennung, wahlbereich in enumerate(
                    wahlbereiche, start=1
                )
            ],
            "semester": [
                self._semester_zu_daten(semester, wahlbereiche)
                for semester in studienablaufplan.semester
            ],
        }

    @staticmethod
    def _modulposition_ermitteln(
        modul: Modul,
        studienablaufplan: Studienablaufplan
    ) -> dict:
        """Findet die erste Stelle, an der das Modul im Plan vorkommt
        (Semester + Position in der Zuordnungsliste)."""
        if not isinstance(modul, Modul):
            raise TypeError("Erwartet wird ein Modul-Objekt.")
        if not isinstance(studienablaufplan, Studienablaufplan):
            raise TypeError("Erwartet wird ein Studienablaufplan-Objekt.")

        for semester in studienablaufplan.semester:
            for nummer, zuordnung in enumerate(
                semester.modulzuordnungen, start=1
            ):
                if zuordnung.modul is modul:
                    return {
                        "semester_nummer": semester.semester_nummer,
                        "zuordnungsnummer": nummer,
                    }

        raise ValueError(
            f"Das Modul '{modul.modulname}' steckt nicht im Studienablaufplan."
        )

    @staticmethod
    def _studierender_zu_daten(studierender: Studierender) -> dict:
        if not isinstance(studierender, Studierender):
            raise TypeError("Erwartet wird ein Studierender-Objekt.")
        return {
            "name": studierender.name,
            "matrikelnummer": studierender.matrikelnummer,
        }

    @staticmethod
    def _studiengang_zu_daten(studiengang: Studiengang) -> dict:
        if not isinstance(studiengang, Studiengang):
            raise TypeError("Erwartet wird ein Studiengang-Objekt.")
        return {
            "bezeichnung": studiengang.bezeichnung,
            "hochschule": studiengang.hochschule,
            "gesamte_ects": studiengang.gesamte_ects,
        }

    @staticmethod
    def _versuch_zu_daten(versuch: Pruefungsversuch) -> dict:
        if not isinstance(versuch, Pruefungsversuch):
            raise TypeError("Erwartet wird ein Pruefungsversuch-Objekt.")
        # Datumsfelder als ISO-String, Enum über seinen .value - beides
        # lässt sich problemlos nach JSON schreiben und wieder einlesen.
        return {
            "eintrags_id": versuch.eintrags_id,
            "versuchsnummer": versuch.versuchsnummer,
            "note": versuch.note,
            "abgabedatum": (
                versuch.abgabedatum.isoformat()
                if versuch.abgabedatum is not None else None
            ),
            "abgabetermin": (
                versuch.abgabetermin.isoformat()
                if versuch.abgabetermin is not None else None
            ),
            "deaktivierungsgrund": (
                versuch.deaktivierungsgrund.value
                if versuch.deaktivierungsgrund is not None else None
            ),
        }

    def _belegung_zu_daten(self, belegung: Belegung) -> dict:
        """Wandelt eine Belegung mit Prüfungswahl und Versuchshistorie um."""
        if not isinstance(belegung, Belegung):
            raise TypeError("Erwartet wird ein Belegung-Objekt.")

        return {
            "kurscode": belegung.kurs.kurscode,
            "art": belegung.art.value,
            "anerkennungsnote": belegung.anerkennungsnote,
            "belegungsdatum": (
                belegung.belegungsdatum.isoformat()
                if belegung.belegungsdatum is not None
                else None
            ),
            "pruefungsform": (
                belegung.pruefungsleistung.form.value
                if belegung.pruefungsleistung is not None
                else None
            ),
            "startdatum": (
                belegung.startdatum.isoformat()
                if belegung.startdatum is not None
                else None
            ),
            "pruefungsversuche": [
                self._versuch_zu_daten(versuch)
                for versuch in belegung.pruefungsversuche
            ],
        }

    def _zusatzkurse_zu_daten(self, einschreibung: Einschreibung) -> list[dict]:
        """Sammelt die Daten belegter Kurse, die nicht im Studienablaufplan stehen."""
        if not isinstance(einschreibung, Einschreibung):
            raise TypeError("Erwartet wird ein Einschreibung-Objekt.")

        # Alle Kurscodes des Plans sammeln, auch aus nicht gewählten Modulen.
        plan_kurscodes: set[str] = set()

        for semester in einschreibung.studienablaufplan.semester:
            for zuordnung in semester.modulzuordnungen:
                for kurs in zuordnung.modul.kurse:
                    plan_kurscodes.add(kurs.kurscode)

        # Nur Kurse außerhalb des Plans zusätzlich speichern.
        return [
            self._kurs_zu_daten(belegung.kurs)
            for belegung in einschreibung.belegungen
            if belegung.kurs.kurscode not in plan_kurscodes
        ]

    def _einschreibung_zu_daten(self, einschreibung: Einschreibung) -> dict:
        """Fasst die Einschreibung und ihre zugehörigen Daten für das Speichern zusammen."""
        if not isinstance(einschreibung, Einschreibung):
            raise TypeError(
                "Erwartet wird ein Einschreibung-Objekt"
            )

        return {
            "studierender": self._studierender_zu_daten(einschreibung.studierender),
            "studienablaufplan": self._studienablaufplan_zu_daten(
                einschreibung.studienablaufplan
            ),
            "einschreibedatum": einschreibung.einschreibedatum.isoformat(),
            "geplantes_abschlussdatum": einschreibung.geplantes_abschlussdatum.isoformat(),
            "tatsaechliches_abschlussdatum": (
                einschreibung.tatsaechliches_abschlussdatum.isoformat()
                if einschreibung.tatsaechliches_abschlussdatum is not None
                else None
            ),
            "gewaehlte_wahlmodule": [
                self._modulposition_ermitteln(modul, einschreibung.studienablaufplan)
                for modul in einschreibung.gewaehlte_wahlmodule
            ],
            "zusatzkurse": self._zusatzkurse_zu_daten(einschreibung),
            "belegungen": [
                self._belegung_zu_daten(belegung)
                for belegung in einschreibung.belegungen
            ],
        }

    @staticmethod
    def _kurs_aus_daten(daten: dict) -> Kurs:
        """Erstellt einen Kurs mit seinen gespeicherten Prüfungsoptionen."""
        if not isinstance(daten, dict):
            raise TypeError("Kursdaten müssen ein Dictionary sein.")

        for schluessel in ("kursname", "kurscode", "ects"):
            if schluessel not in daten:
                raise ValueError(
                    "Fehlender Pflichtschlüssel in den Kursdaten: "
                    f"'{schluessel}'."
                )

        formen_daten = daten.get("pruefungsleistungen", [])
        if not isinstance(formen_daten, list):
            raise TypeError(
                "Die Prüfungsleistungen eines Kurses müssen "
                "als Liste gespeichert sein."
            )

        pruefungsleistungen: list[Pruefungsleistung] = []

        for form_text in formen_daten:
            if not isinstance(form_text, str):
                raise TypeError(
                    "Jede gespeicherte Prüfungsform muss "
                    "eine Zeichenkette sein."
                )

            try:
                form = Pruefungsform(form_text)
            except ValueError as fehler:
                raise ValueError(
                    f"Unbekannte Prüfungsform: '{form_text}'."
                ) from fehler

            pruefungsleistungen.append(Pruefungsleistung(form))

        return Kurs(
            kursname=daten["kursname"],
            kurscode=daten["kurscode"],
            ects=daten["ects"],
            pruefungsleistungen=pruefungsleistungen,
        )

    def _modul_aus_daten(self, daten: dict) -> Modul:
        """Erstellt ein Modul aus den gespeicherten Daten."""
        if not isinstance(daten, dict):
            raise TypeError(
                "Die Moduldaten müssen als Dictionary übergeben werden."
            )

        erforderliche_schluessel = ("modulname", "kurse")
        fehlende_schluessel = [
            schluessel
            for schluessel in erforderliche_schluessel
            if schluessel not in daten
        ]
        if fehlende_schluessel:
            raise ValueError(
                f"In den Moduldaten fehlen folgende Schlüssel: "
                f"{', '.join(fehlende_schluessel)}"
            )

        if not isinstance(daten["kurse"], list):
            raise TypeError(
                "Der Eintrag 'kurse' muss eine Liste sein."
            )

        kurse = [
            self._kurs_aus_daten(kursdaten)
            for kursdaten in daten["kurse"]
        ]

        return Modul(
            modulname=daten["modulname"],
            kurse=kurse,
        )

    @staticmethod
    def _wahlbereich_aus_daten(daten: dict) -> Wahlbereich:
        """Erstellt einen Wahlbereich aus den gespeicherten Angaben."""
        if not isinstance(daten, dict):
            raise TypeError(
                "Die Wahlbereichsdaten müssen als Dictionary übergeben werden."
            )

        erforderliche_schluessel = ("bezeichnung", "erforderliche_anzahl")
        fehlende_schluessel = [
            schluessel
            for schluessel in erforderliche_schluessel
            if schluessel not in daten
        ]

        if fehlende_schluessel:
            raise ValueError(
                f"In den Wahlbereichsdaten fehlen folgende Schlüssel: "
                f"{', '.join(fehlende_schluessel)}"
            )

        # Die Werte werden beim Erstellen des Wahlbereichs geprüft.
        return Wahlbereich(
            bezeichnung=daten["bezeichnung"],
            erforderliche_anzahl=daten["erforderliche_anzahl"]
        )

    @staticmethod
    def _studierender_aus_daten(daten: dict) -> Studierender:
        """Erstellt einen Studierenden aus den gespeicherten Angaben."""
        if not isinstance(daten, dict):
            raise TypeError(
                "Die Daten für den Studierenden müssen als Dictionary "
                "übergeben werden."
            )

        erforderliche_schluessel = ("name", "matrikelnummer")
        fehlende_schluessel = [
            schluessel
            for schluessel in erforderliche_schluessel
            if schluessel not in daten
        ]

        if fehlende_schluessel:
            raise ValueError(
                f"In den Daten des Studierenden fehlen folgende Schlüssel: "
                f"{', '.join(fehlende_schluessel)}"
            )

        # Die Werte werden beim Erstellen des Studierenden geprüft.
        return Studierender(
            name=daten["name"],
            matrikelnummer=daten["matrikelnummer"]
        )

    @staticmethod
    def _studiengang_aus_daten(daten: dict) -> Studiengang:
        """Erstellt einen Studiengang aus den gespeicherten Angaben."""
        if not isinstance(daten, dict):
            raise TypeError(
                "Die Daten für den Studiengang müssen als Dictionary "
                "übergeben werden."
            )

        erforderliche_schluessel = ("bezeichnung", "hochschule", "gesamte_ects")
        fehlende_schluessel = [
            schluessel
            for schluessel in erforderliche_schluessel
            if schluessel not in daten
        ]

        if fehlende_schluessel:
            raise ValueError(
                f"In den Daten des Studiengangs fehlen folgende Schlüssel: "
                f"{', '.join(fehlende_schluessel)}"
            )

        # Die Werte werden beim Erstellen des Studiengangs geprüft.
        return Studiengang(
            bezeichnung=daten["bezeichnung"],
            hochschule=daten["hochschule"],
            gesamte_ects=daten["gesamte_ects"]
        )

    def _wahlbereiche_aus_daten(self, daten: list) -> dict[int, Wahlbereich]:
        """Stellt die Wahlbereiche her und ordnet sie ihren gespeicherten IDs zu."""
        if not isinstance(daten, list):
            raise TypeError(
                "Die Wahlbereichsdaten müssen als Liste übergeben werden."
            )

        wahlbereiche_by_id: dict[int, Wahlbereich] = {}

        for eintrag in daten:
            if not isinstance(eintrag, dict):
                raise TypeError(
                    "Jeder Wahlbereichseintrag muss ein Dictionary sein."
                )

            # Jeder Eintrag braucht eine ID und die zugehörigen Daten.
            erforderliche_schluessel = ("id", "daten")
            fehlende_schluessel = [
                schluessel
                for schluessel in erforderliche_schluessel
                if schluessel not in eintrag
            ]

            if fehlende_schluessel:
                raise ValueError(
                    f"Im Wahlbereichseintrag fehlen folgende Schlüssel: "
                    f"{', '.join(fehlende_schluessel)}"
                )

            wb_id = positive_ganzzahl(eintrag["id"], "Wahlbereich-ID")

            # Bereits gespeicherte Wahlbereiche nicht überschreiben.
            if wb_id in wahlbereiche_by_id:
                raise ValueError(
                    f"Die Wahlbereich-ID {wb_id} ist doppelt vergeben."
                )

            wahlbereiche_by_id[wb_id] = self._wahlbereich_aus_daten(
                eintrag["daten"]
            )

        return wahlbereiche_by_id

    def _modulzuordnung_aus_daten(
        self,
        daten: dict,
        wahlbereiche_by_id: dict[int, Wahlbereich]
    ) -> Modulzuordnung:
        """Stellt eine Modulzuordnung mit dem zugehörigen Wahlbereich wieder her."""
        if not isinstance(daten, dict):
            raise TypeError(
                "Die Daten für die Modulzuordnung müssen als Dictionary "
                "übergeben werden."
            )

        # Auch optionale Angaben müssen als Schlüssel vorhanden sein.
        erforderliche_schluessel = (
            "modul", "art", "reihenfolge", "wahlbereich_id"
        )
        fehlende_schluessel = [
            schluessel
            for schluessel in erforderliche_schluessel
            if schluessel not in daten
        ]

        if fehlende_schluessel:
            raise ValueError(
                f"In den Daten der Modulzuordnung fehlen folgende Schlüssel: "
                f"{', '.join(fehlende_schluessel)}"
            )

        if not isinstance(daten["art"], str):
            raise TypeError(
                "Der Eintrag 'art' in der Modulzuordnung muss "
                "eine Zeichenkette sein."
            )

        art = ModulzuordnungsArt(daten["art"])

        # Den bereits wiederhergestellten Wahlbereich verwenden.
        wb_id_raw = daten["wahlbereich_id"]

        if wb_id_raw is None:
            wahlbereich = None
        else:
            wb_id = positive_ganzzahl(wb_id_raw, "Wahlbereich-ID")

            if wb_id not in wahlbereiche_by_id:
                raise ValueError(
                    f"Die Wahlbereich-ID {wb_id} wurde in den "
                    "gespeicherten Wahlbereichen nicht gefunden."
                )

            wahlbereich = wahlbereiche_by_id[wb_id]

        modul = self._modul_aus_daten(daten["modul"])

        # Der Konstruktor prüft die fachlich zulässige Kombination.
        return Modulzuordnung(
            modul=modul,
            art=art,
            reihenfolge=daten["reihenfolge"],
            wahlbereich=wahlbereich
        )

    def _semester_aus_daten(
        self,
        daten: dict,
        wahlbereiche_by_id: dict[int, Wahlbereich]
    ) -> Semester:
        """Stellt ein Semester mit seinen Modulzuordnungen wieder her."""
        if not isinstance(daten, dict):
            raise TypeError(
                "Die Daten für das Semester müssen als Dictionary "
                "übergeben werden."
            )

        erforderliche_schluessel = (
            "semester_nummer",
            "erforderliche_ects",
            "modulzuordnungen",
        )
        fehlende_schluessel = [
            schluessel
            for schluessel in erforderliche_schluessel
            if schluessel not in daten
        ]

        if fehlende_schluessel:
            raise ValueError(
                f"In den Daten des Semesters fehlen folgende Schlüssel: "
                f"{', '.join(fehlende_schluessel)}"
            )

        if not isinstance(daten["modulzuordnungen"], list):
            raise TypeError(
                "Der Eintrag 'modulzuordnungen' in den Semesterdaten "
                "muss eine Liste sein."
            )

        # Der Konstruktor prüft Semesternummer und ECTS.
        semester = Semester(
            semester_nummer=daten["semester_nummer"],
            erforderliche_ects=daten["erforderliche_ects"]
        )

        # Die Modulzuordnungen wiederherstellen und hinzufügen.
        for zuordnung_daten in daten["modulzuordnungen"]:
            zuordnung = self._modulzuordnung_aus_daten(
                zuordnung_daten, wahlbereiche_by_id
            )
            semester.modul_hinzufuegen(zuordnung)

        return semester

    def _studienablaufplan_aus_daten(self, daten: dict) -> Studienablaufplan:
        """Stellt den Studienablaufplan mit Wahlbereichen und Semestern wieder her."""
        if not isinstance(daten, dict):
            raise TypeError(
                "Die Daten für den Studienablaufplan müssen als Dictionary "
                "übergeben werden."
            )

        erforderliche_schluessel = (
            "studiengang",
            "zeitmodell",
            "regelstudienzeit_monate",
            "wahlbereiche",
            "semester",
        )
        fehlende_schluessel = [
            schluessel
            for schluessel in erforderliche_schluessel
            if schluessel not in daten
        ]

        if fehlende_schluessel:
            raise ValueError(
                f"In den Daten des Studienablaufplans fehlen folgende Schlüssel: "
                f"{', '.join(fehlende_schluessel)}"
            )

        if not isinstance(daten["zeitmodell"], str):
            raise TypeError(
                "Der Eintrag 'zeitmodell' im Studienablaufplan "
                "muss eine Zeichenkette sein."
            )

        zeitmodell = Zeitmodell(daten["zeitmodell"])

        if not isinstance(daten["semester"], list):
            raise TypeError(
                "Der Eintrag 'semester' im Studienablaufplan "
                "muss eine Liste sein."
            )

        # Die Wahlbereiche einmal für den gesamten Plan erstellen.
        studiengang = self._studiengang_aus_daten(daten["studiengang"])
        wahlbereiche_by_id = self._wahlbereiche_aus_daten(
            daten["wahlbereiche"]
        )

        # Alle Semester verwenden dieselben Wahlbereich-Objekte.
        semester_liste = [
            self._semester_aus_daten(semester_daten, wahlbereiche_by_id)
            for semester_daten in daten["semester"]
        ]

        # Der Konstruktor prüft Semesterfolge, ECTS-Summe und Studiendauer.
        return Studienablaufplan(
            studiengang=studiengang,
            zeitmodell=zeitmodell,
            regelstudienzeit_monate=daten["regelstudienzeit_monate"],
            semester=semester_liste
        )

    @staticmethod
    def _datum_aus_daten(
        wert: str | None,
        bezeichnung: str,
        optional: bool = False
    ) -> date | None:
        """Wandelt ein gespeichertes Datum wieder in ein date-Objekt um."""
        # Fehlende Datumswerte nur bei optionalen Angaben zulassen.
        if wert is None:
            if optional:
                return None
            raise ValueError(
                f"{bezeichnung} darf nicht fehlen."
            )

        if not isinstance(wert, str):
            raise TypeError(
                f"{bezeichnung} muss als Zeichenkette übergeben werden."
            )

        try:
            return date.fromisoformat(wert)
        except ValueError as fehler:
            raise ValueError(
                f"{bezeichnung} enthält kein gültiges Datum."
            ) from fehler

    @staticmethod
    def _pruefungsversuch_aus_daten(daten: dict) -> Pruefungsversuch:
        """Stellt einen Prüfungsversuch mit Abgabe und Bewertung wieder her."""
        if not isinstance(daten, dict):
            raise TypeError(
                "Die Daten für den Prüfungsversuch müssen als Dictionary "
                "übergeben werden."
            )

        # Auch optionale Angaben müssen als Schlüssel vorhanden sein.
        erforderliche_schluessel = (
            "eintrags_id",
            "versuchsnummer",
            "note",
            "abgabedatum",
            "abgabetermin",
            "deaktivierungsgrund",
        )
        fehlende_schluessel = [
            schluessel
            for schluessel in erforderliche_schluessel
            if schluessel not in daten
        ]

        if fehlende_schluessel:
            raise ValueError(
                f"In den Daten des Prüfungsversuchs fehlen folgende Schlüssel: "
                f"{', '.join(fehlende_schluessel)}"
            )

        # Gespeicherte Datumswerte umwandeln; None bleibt erlaubt.
        abgabetermin = JsonSpeicher._datum_aus_daten(
            daten["abgabetermin"], "Der Abgabetermin", optional=True
        )
        abgabedatum = JsonSpeicher._datum_aus_daten(
            daten["abgabedatum"], "Das Abgabedatum", optional=True
        )

        # Den gespeicherten Grund in das passende Enum umwandeln.
        grund_raw = daten["deaktivierungsgrund"]

        if grund_raw is None:
            grund = None
        else:
            if not isinstance(grund_raw, str):
                raise TypeError(
                    "Der Deaktivierungsgrund muss eine Zeichenkette "
                    "oder None sein."
                )

            grund = Deaktivierungsgrund(grund_raw)

        # Widersprüchliche Angaben vor dem Wiederherstellen ablehnen.
        note = daten["note"]

        if note is not None and abgabedatum is None:
            raise ValueError(
                "Eine Bewertung setzt ein Abgabedatum voraus."
            )

        if grund == Deaktivierungsgrund.BEWERTET and note is None:
            raise ValueError(
                "Ein als BEWERTET markierter Versuch muss eine Note enthalten."
            )

        if note is not None and grund is None:
            raise ValueError(
                "Ein bewerteter Versuch muss einen Deaktivierungsgrund haben."
            )

        # Der Konstruktor prüft ID, Versuchsnummer und Abgabetermin.
        versuch = Pruefungsversuch(
            eintrags_id=daten["eintrags_id"],
            versuchsnummer=daten["versuchsnummer"],
            abgabetermin=abgabetermin
        )

        # Abgabe und Bewertung über die vorhandenen Methoden wiederherstellen.
        if abgabedatum is not None:
            versuch.abgeben(abgabedatum)

        if note is not None:
            versuch.bewerten(note)

        # Erst danach deaktivieren, damit die Wiederherstellung möglich bleibt.
        if grund == Deaktivierungsgrund.DURCH_NOTENKORREKTUR_HINFAELLIG:
            versuch._als_hinfaellig_markieren()

        return versuch

    def _belegung_aus_daten(
        self,
        daten: dict,
        kurse_by_code: dict[str, Kurs]
    ) -> Belegung:
        """Stellt eine Belegung mit ihrem Kurs und ihrer Versuchshistorie wieder her."""
        if not isinstance(daten, dict):
            raise TypeError(
                "Die Daten für die Belegung müssen als Dictionary "
                "übergeben werden."
            )

        erforderliche_schluessel = (
            "kurscode",
            "art",
            "anerkennungsnote",
            "startdatum",
            "pruefungsversuche",
        )
        fehlende_schluessel = [
            schluessel
            for schluessel in erforderliche_schluessel
            if schluessel not in daten
        ]

        if fehlende_schluessel:
            raise ValueError(
                f"In den Belegungsdaten fehlen folgende Schlüssel: "
                f"{', '.join(fehlende_schluessel)}"
            )

        # Das bereits wiederhergestellte Kursobjekt verwenden.
        kurscode = daten["kurscode"]

        if not isinstance(kurscode, str):
            raise TypeError(
                "Der Kurscode muss eine Zeichenkette sein."
            )

        if kurscode not in kurse_by_code:
            raise ValueError(
                f"Der Kurscode '{kurscode}' wurde nicht in den "
                "gespeicherten Kursdaten gefunden."
            )

        kurs = kurse_by_code[kurscode]

        art_raw = daten["art"]

        if not isinstance(art_raw, str):
            raise TypeError(
                "Der Eintrag 'art' in der Belegung muss "
                "eine Zeichenkette sein."
            )

        art = BelegungsArt(art_raw)

        if not isinstance(daten["pruefungsversuche"], list):
            raise TypeError(
                "Der Eintrag 'pruefungsversuche' in der Belegung "
                "muss eine Liste sein."
            )

        startdatum = self._datum_aus_daten(
            daten["startdatum"],
            "Das Startdatum",
            optional=True,
        )

        belegungsdatum = self._datum_aus_daten(
            daten.get("belegungsdatum"),
            "Das Belegungsdatum",
            optional=True,
        )

        # Der Konstruktor prüft auch das eingelesene Belegungsdatum.
        belegung = Belegung(
            kurs=kurs,
            art=art,
            anerkennungsnote=daten["anerkennungsnote"],
            belegungsdatum=belegungsdatum,
        )

        # Gespeicherte Prüfungswahl vor der Versuchshistorie wiederherstellen.
        form_text = daten.get("pruefungsform")

        if form_text is not None:
            if not isinstance(form_text, str):
                raise TypeError(
                    "Die gespeicherte Prüfungsform muss "
                    "eine Zeichenkette oder None sein."
                )

            try:
                form = Pruefungsform(form_text)
            except ValueError as fehler:
                raise ValueError(
                    f"Unbekannte Prüfungsform: '{form_text}'."
                ) from fehler

            gewaehlte_leistung: Pruefungsleistung | None = None

            for leistung in kurs.pruefungsleistungen:
                if leistung.form == form:
                    gewaehlte_leistung = leistung
                    break

            if gewaehlte_leistung is None:
                raise ValueError(
                    f"Die gespeicherte Prüfungsform '{form_text}' "
                    "gehört nicht zum Angebot des Kurses "
                    f"'{kurs.kurscode}'."
                )

            belegung.pruefungsleistung_waehlen(gewaehlte_leistung)

        if (
            kurs.pruefungsleistungen
            and daten["pruefungsversuche"]
            and form_text is None
        ):
            raise ValueError(
                "Für die gespeicherten Prüfungsversuche fehlt "
                "die gewählte Prüfungsform."
            )

        # Die Historie zunächst unabhängig von der Belegung aufbauen.
        versuche = [
            self._pruefungsversuch_aus_daten(v_daten)
            for v_daten in daten["pruefungsversuche"]
        ]

        # Anerkannte Belegungen haben keine eigene Prüfungsbearbeitung.
        if belegung.art == BelegungsArt.ANERKANNT:
            if versuche or startdatum is not None:
                raise ValueError(
                    "Eine anerkannte Belegung darf weder Prüfungsversuche "
                    "noch ein Startdatum enthalten."
                )

        # Eintrags-IDs müssen innerhalb der Belegung eindeutig sein.
        gesehene_ids: set[int] = set()

        for versuch in versuche:
            if versuch.eintrags_id in gesehene_ids:
                raise ValueError(
                    f"Die Eintrags-ID {versuch.eintrags_id} kommt "
                    "in der Versuchshistorie doppelt vor."
                )

            gesehene_ids.add(versuch.eintrags_id)

        # Abgegebene oder benotete Historieneinträge zählen weiterhin.
        gezaehlte_versuche = [
            versuch
            for versuch in versuche
            if versuch.abgabedatum is not None or versuch.note is not None
        ]

        if len(gezaehlte_versuche) > 3:
            raise ValueError(
                "Eine Belegung darf maximal drei abgegebene "
                "oder bewertete Prüfungsversuche enthalten."
            )

        aktive_versuche = [
            versuch for versuch in versuche if versuch.aktiv
        ]

        if len(aktive_versuche) > 1:
            raise ValueError(
                "Es darf höchstens ein aktiver Prüfungsversuch existieren."
            )

        # Hinfällige Versuche mit positiver Note gelten hier nicht als bestanden.
        bestandene_versuche = [
            versuch
            for versuch in versuche
            if versuch.status == Versuchstatus.BESTANDEN
        ]

        if len(bestandene_versuche) > 1:
            raise ValueError(
                "Es darf höchstens ein gültiger bestandener "
                "Prüfungsversuch existieren."
            )

        if bestandene_versuche and aktive_versuche:
            raise ValueError(
                "Bei einer bereits bestandenen Belegung darf "
                "kein aktiver Prüfungsversuch existieren."
            )

        # Ein abgegebener dritter Versuch darf noch auf seine Note warten.
        # Ein zusätzlicher unbearbeiteter Versuch ist dagegen unzulässig.
        if len(gezaehlte_versuche) == 3:
            if any(
                versuch.abgabedatum is None
                for versuch in aktive_versuche
            ):
                raise ValueError(
                    "Wenn bereits drei Versuche abgegeben oder bewertet "
                    "wurden, darf kein zusätzlicher offener Versuch "
                    "ohne Abgabe existieren."
                )

        # Versuchsnummern gegen die chronologische Historie prüfen.
        verbrauchte_versuche = 0

        for versuch in sorted(
            versuche,
            key=lambda eintrag: eintrag.eintrags_id,
        ):
            erwartete_nummer = verbrauchte_versuche + 1

            if versuch.versuchsnummer != erwartete_nummer:
                raise ValueError(
                    f"Versuch mit Eintrags-ID {versuch.eintrags_id}: "
                    f"Erwartete Versuchsnummer {erwartete_nummer}, "
                    f"gespeichert ist {versuch.versuchsnummer}."
                )

            if versuch.abgabedatum is not None or versuch.note is not None:
                verbrauchte_versuche += 1

        # Erst nach allen Prüfungen den gespeicherten Zustand übernehmen.
        belegung.startdatum = startdatum
        belegung._pruefungsversuche = versuche

        # Auch IDs hinfälliger Einträge dürfen nicht erneut vergeben werden.
        belegung._naechste_eintrags_id = max(
            (versuch.eintrags_id for versuch in versuche),
            default=0
        ) + 1

        return belegung

    def _kurse_nach_code(
        self,
        studienablaufplan: Studienablaufplan,
        zusatzkurse: list
    ) -> dict[str, Kurs]:
        """Sammelt die Kurse des Plans und ergänzt gespeicherte Zusatzkurse."""
        if not isinstance(studienablaufplan, Studienablaufplan):
            raise TypeError(
                "Es muss eine Instanz von 'Studienablaufplan' "
                "übergeben werden."
            )

        if not isinstance(zusatzkurse, list):
            raise TypeError(
                "Der Eintrag 'zusatzkurse' muss eine Liste sein."
            )

        kurse_by_code: dict[str, Kurs] = {}

        # Gleiche Kurscodes dürfen keine unterschiedlichen Angaben haben.
        for semester in studienablaufplan.semester:
            for zuordnung in semester.modulzuordnungen:
                for kurs in zuordnung.modul.kurse:
                    code = kurs.kurscode

                    if code in kurse_by_code:
                        vorhandener_kurs = kurse_by_code[code]

                        if not vorhandener_kurs.hat_gleiche_kursdaten(kurs):
                            raise ValueError(
                                f"Der Kurscode '{code}' kommt im Studienablaufplan "
                                "mit unterschiedlichen Kursnamen, ECTS oder "
                                "Prüfungsformen vor."
                            )
                    else:
                        kurse_by_code[code] = kurs

        # Zusatzkurse dürfen weder Plankurse noch andere Zusatzkurse doppeln.
        for kursdaten in zusatzkurse:
            zusatzkurs = self._kurs_aus_daten(kursdaten)
            code = zusatzkurs.kurscode

            if code in kurse_by_code:
                raise ValueError(
                    f"Der Zusatzkurs mit dem Code '{code}' ist bereits "
                    "im Studienablaufplan oder den Zusatzkursen vorhanden."
                )

            kurse_by_code[code] = zusatzkurs

        return kurse_by_code

    @staticmethod
    def _modul_aus_position(
        daten: dict,
        studienablaufplan: Studienablaufplan
    ) -> Modul:
        """Findet ein vorhandenes Planmodul anhand seiner gespeicherten Position."""
        if not isinstance(daten, dict):
            raise TypeError(
                "Die Positionsdaten müssen als Dictionary übergeben werden."
            )

        if not isinstance(studienablaufplan, Studienablaufplan):
            raise TypeError(
                "Es muss eine Instanz von 'Studienablaufplan' "
                "übergeben werden."
            )

        erforderliche_schluessel = ("semester_nummer", "zuordnungsnummer")
        fehlende_schluessel = [
            schluessel
            for schluessel in erforderliche_schluessel
            if schluessel not in daten
        ]

        if fehlende_schluessel:
            raise ValueError(
                f"In den Modulpositionsdaten fehlen folgende Schlüssel: "
                f"{', '.join(fehlende_schluessel)}"
            )

        # Positive Ganzzahlen prüfen; bool ist nicht erlaubt.
        sem_nr = positive_ganzzahl(
            daten["semester_nummer"], "Semesternummer"
        )
        zuordnungsnr = positive_ganzzahl(
            daten["zuordnungsnummer"], "Zuordnungsnummer"
        )

        # Das Semester anhand seiner Nummer suchen.
        passendes_semester = next(
            (
                semester
                for semester in studienablaufplan.semester
                if semester.semester_nummer == sem_nr
            ),
            None
        )

        if passendes_semester is None:
            raise ValueError(
                f"Das Semester mit der Nummer {sem_nr} wurde "
                "im Studienablaufplan nicht gefunden."
            )

        if zuordnungsnr > len(passendes_semester.modulzuordnungen):
            raise ValueError(
                f"Die Zuordnungsnummer {zuordnungsnr} ist "
                f"im Semester {sem_nr} ungültig."
            )

        # Gespeicherte Positionen beginnen bei 1, Listenindizes bei 0.
        return passendes_semester.modulzuordnungen[zuordnungsnr - 1].modul

    def _einschreibung_grunddaten_aus_daten(
            self,
            daten: dict
    ) -> tuple[Einschreibung, dict[str, Kurs]]:
        """Stellt die Einschreibung und ihre Kurszuordnung ohne Belegungen her."""
        if not isinstance(daten, dict):
            raise TypeError(
                "Die Daten für die Einschreibung müssen als Dictionary "
                "übergeben werden."
            )

        erforderliche_schluessel = (
            "studierender",
            "studienablaufplan",
            "einschreibedatum",
            "geplantes_abschlussdatum",
            "tatsaechliches_abschlussdatum",
            "gewaehlte_wahlmodule",
            "zusatzkurse",
            "belegungen",
        )
        fehlende_schluessel = [
            schluessel
            for schluessel in erforderliche_schluessel
            if schluessel not in daten
        ]
        if fehlende_schluessel:
            raise ValueError(
                "In den Daten der Einschreibung fehlen folgende Schlüssel: "
                f"{', '.join(fehlende_schluessel)}"
            )

        # Die gespeicherten Sammlungen müssen Listen sein.
        if not isinstance(daten["gewaehlte_wahlmodule"], list):
            raise TypeError(
                "Der Eintrag 'gewaehlte_wahlmodule' muss eine Liste sein."
            )

        if not isinstance(daten["zusatzkurse"], list):
            raise TypeError(
                "Der Eintrag 'zusatzkurse' muss eine Liste sein."
            )

        if not isinstance(daten["belegungen"], list):
            raise TypeError(
                "Der Eintrag 'belegungen' muss eine Liste sein."
            )

        # Studierenden und Studienablaufplan wiederherstellen.
        studierender = self._studierender_aus_daten(daten["studierender"])
        studienablaufplan = self._studienablaufplan_aus_daten(
            daten["studienablaufplan"]
        )

        # Datumsangaben umwandeln.
        einschreibedatum = self._datum_aus_daten(
            daten["einschreibedatum"],
            "Das Einschreibedatum",
        )
        geplantes_abschlussdatum = self._datum_aus_daten(
            daten["geplantes_abschlussdatum"],
            "Das geplante Abschlussdatum",
        )
        tatsaechliches_abschlussdatum = self._datum_aus_daten(
            daten["tatsaechliches_abschlussdatum"],
            "Das tatsächliche Abschlussdatum",
            optional=True,
        )

        # Ein tatsächlicher Abschluss darf nicht vor der Einschreibung liegen.
        if (
                tatsaechliches_abschlussdatum is not None
                and tatsaechliches_abschlussdatum < einschreibedatum
        ):
            raise ValueError(
                "Das tatsächliche Abschlussdatum darf nicht "
                "vor dem Einschreibedatum liegen."
            )

        # Der Konstruktor prüft auch das geplante Abschlussdatum.
        einschreibung = Einschreibung(
            studierender=studierender,
            studienablaufplan=studienablaufplan,
            einschreibedatum=einschreibedatum,
            geplantes_abschlussdatum=geplantes_abschlussdatum,
        )
        einschreibung.tatsaechliches_abschlussdatum = (
            tatsaechliches_abschlussdatum
        )

        # Plan- und Zusatzkurse anhand ihrer Kurscodes zusammenstellen.
        kurse_by_code = self._kurse_nach_code(
            studienablaufplan,
            daten["zusatzkurse"],
        )

        # Vorhandene Planmodule auswählen.
        for positionsdaten in daten["gewaehlte_wahlmodule"]:
            modul = self._modul_aus_position(
                positionsdaten,
                studienablaufplan,
            )
            einschreibung.wahlmodul_waehlen(modul)

        return einschreibung, kurse_by_code

    def _einschreibung_aus_daten(self, daten: dict) -> Einschreibung:
        """Stellt eine Einschreibung mit Wahlmodulen und Belegungen wieder her."""
        # Grunddaten und Kursverzeichnis wiederherstellen.
        einschreibung, kurse_by_code = (
            self._einschreibung_grunddaten_aus_daten(daten)
        )

        # Belegungen samt Historie wiederherstellen.
        gesehene_kurscodes: set[str] = set()
        belegungen: list[Belegung] = []

        for belegungsdaten in daten["belegungen"]:
            belegung = self._belegung_aus_daten(
                belegungsdaten,
                kurse_by_code,
            )
            kurscode = belegung.kurs.kurscode

            # Jeden Kurscode innerhalb der Einschreibung nur einmal zulassen.
            if kurscode in gesehene_kurscodes:
                raise ValueError(
                    f"Der Kurscode '{kurscode}' kommt in den "
                    "Belegungsdaten doppelt vor."
                )

            gesehene_kurscodes.add(kurscode)
            belegungen.append(belegung)

        # Erst nach allen Prüfungen die vollständige Liste übernehmen.
        einschreibung._belegungen = belegungen

        return einschreibung

    def laden(self, dateiname: str) -> Ladeergebnis:
        """Lädt eine Einschreibung und meldet unvollständige Daten."""
        try:
            zielpfad = self._dateipfad(dateiname)

            with open(zielpfad, "r", encoding="utf-8") as datei:
                daten = json.load(datei)

            # Gültige Belegungen übernehmen und ausgelassene Einträge melden.
            return self._einschreibung_teilweise_aus_daten(daten)

        except FileNotFoundError as fehler:
            return Ladeergebnis(
                meldung=f"Die Datei '{dateiname}' wurde nicht gefunden: {fehler}",
                fehlerart=LadefehlerArt.DATEI_NICHT_GEFUNDEN,
            )

        except PermissionError as fehler:
            return Ladeergebnis(
                meldung=f"Zugriff verweigert beim Laden von '{dateiname}': {fehler}",
                fehlerart=LadefehlerArt.ZUGRIFF_VERWEIGERT,
            )

        except OSError as fehler:
            return Ladeergebnis(
                meldung=f"Dateisystemfehler beim Laden von '{dateiname}': {fehler}",
                fehlerart=LadefehlerArt.DATEISYSTEMFEHLER,
            )

        except (TypeError, ValueError) as fehler:
            return Ladeergebnis(
                meldung=f"Die Daten konnten nicht geladen werden: {fehler}",
                fehlerart=LadefehlerArt.UNGUELTIGE_DATEN,
            )

    def _einschreibung_teilweise_aus_daten(
            self,
            daten: dict
    ) -> Ladeergebnis:
        """Stellt gültige Belegungen wieder her und meldet ausgelassene Einträge."""
        # Fehlerhafte Grunddaten führen zum vollständigen Ladefehler.
        einschreibung, kurse_by_code = (
            self._einschreibung_grunddaten_aus_daten(daten)
        )

        # Kurscodes vorab zählen, um alle doppelten Einträge zu erkennen.
        code_zaehler: dict[str, int] = {}

        for eintrag in daten["belegungen"]:
            if isinstance(eintrag, dict):
                kurscode = eintrag.get("kurscode")
                if isinstance(kurscode, str):
                    code_zaehler[kurscode] = (
                            code_zaehler.get(kurscode, 0) + 1
                    )

        doppelte_codes = {
            kurscode
            for kurscode, anzahl in code_zaehler.items()
            if anzahl > 1
        }

        belegungen: list[Belegung] = []
        hinweise: list[str] = []

        # Jede Belegung vollständig prüfen, einschließlich ihrer Historie.
        for index, belegungsdaten in enumerate(
                daten["belegungen"],
                start=1,
        ):
            # Bei doppelten Kurscodes keinen der betroffenen Einträge übernehmen.
            if isinstance(belegungsdaten, dict):
                kurscode = belegungsdaten.get("kurscode")
                if (
                        isinstance(kurscode, str)
                        and kurscode in doppelte_codes
                ):
                    hinweise.append(
                        f"Eintrag {index}: Belegung für Kurscode "
                        f"'{kurscode}' ausgelassen, da der Kurscode "
                        "im Datensatz mehrfach vorkommt."
                    )
                    continue

            try:
                belegung = self._belegung_aus_daten(
                    belegungsdaten,
                    kurse_by_code,
                )
            except (TypeError, ValueError) as fehler:
                hinweise.append(
                    f"Eintrag {index}: Belegung ausgelassen ({fehler})"
                )
            else:
                belegungen.append(belegung)

        # Nur vollständig geprüfte Belegungen übernehmen.
        einschreibung._belegungen = belegungen

        # Einschreibung und Fehlerart ergeben den Ladestatus TEILWEISE.
        if hinweise:
            meldung = (
                    "Die Einschreibung wurde unvollständig geladen. "
                    f"Folgende {len(hinweise)} Belegung(en) wurden ausgelassen:\n- "
                    + "\n- ".join(hinweise)
            )
            return Ladeergebnis(
                meldung=meldung,
                einschreibung=einschreibung,
                fehlerart=LadefehlerArt.UNGUELTIGE_DATEN,
            )

        # Ohne ausgelassene Einträge ist die Wiederherstellung vollständig.
        return Ladeergebnis(
            meldung="Die Einschreibung wurde erfolgreich geladen.",
            einschreibung=einschreibung,
        )

class DashboardAnsicht(Protocol):
    """Beschreibt die Ansichtsmethoden."""

    def dashboard_anzeigen(
        self, einschreibung: Einschreibung, schreibgeschuetzt: bool = False
    ) -> None:
        """Stellt die Einschreibung und den Schreibschutzstatus dar."""
        ...

    def aenderungsstatus_anzeigen(
        self, ungespeicherte_aenderungen: bool
    ) -> None:
        """Zeigt an, ob ungespeicherte Änderungen vorliegen."""
        ...

    def meldung_anzeigen(self, meldung: str) -> None:
        """Stellt eine Textmeldung dar."""
        ...

    def bestaetigung_abfragen(self, meldung: str) -> bool:
        """Fragt eine Bestätigung ab und gibt True oder False zurück."""
        ...


class DashboardSteuerung:
    """Verbindet die Dashboardansicht mit dem Fachmodell und dem Speicher."""

    def __init__(
        self,
        ansicht: DashboardAnsicht,
        speicher: Speicher,
    ) -> None:
        self.ansicht = ansicht
        self.speicher = speicher
        self.aktuelle_einschreibung: Einschreibung | None = None
        self.aktueller_dateiname: str | None = None
        self.ungespeicherte_aenderungen: bool = False
        self.schreibgeschuetzt: bool = False

    def _aenderbare_einschreibung(self) -> Einschreibung:
        """Gibt die aktuelle Einschreibung zurück, sofern Änderungen erlaubt sind."""
        if self.aktuelle_einschreibung is None:
            raise ValueError("Es wurde noch keine Einschreibung ausgewählt.")

        if self.schreibgeschuetzt:
            raise ValueError(
                "Die Einschreibung ist schreibgeschützt und darf nicht verändert werden."
            )

        return self.aktuelle_einschreibung

    def _ansicht_aktualisieren(self) -> None:
        """Aktualisiert das Dashboard und die Anzeige ungespeicherter Änderungen."""
        if self.aktuelle_einschreibung is not None:
            self.ansicht.dashboard_anzeigen(
                self.aktuelle_einschreibung,
                schreibgeschuetzt=self.schreibgeschuetzt,
            )
        self.ansicht.aenderungsstatus_anzeigen(self.ungespeicherte_aenderungen)

    def _aenderung_vermerken(self) -> None:
        """Merkt eine erfolgreiche Änderung vor und aktualisiert die Ansicht."""
        self.ungespeicherte_aenderungen = True
        self._ansicht_aktualisieren()

    def _wechsel_erlaubt(self) -> bool:
        """Fragt vor einem Wechsel nach, wenn ungespeicherte Änderungen vorliegen."""
        if not self.ungespeicherte_aenderungen:
            return True

        return self.ansicht.bestaetigung_abfragen(
            "ACHTUNG! Es gibt ungespeicherte Änderungen. Möchtest du diese verwerfen und fortfahren?"
        )
    def einschreibung_auswaehlen(self, dateiname: str) -> None:
        """Lädt eine Einschreibung und berücksichtigt den Schreibschutz."""
        if not self._wechsel_erlaubt():
            return

        ergebnis = self.speicher.laden(dateiname)

        if ergebnis.status == Ladestatus.FEHLGESCHLAGEN:
            self.ansicht.meldung_anzeigen(ergebnis.meldung)
            return

        self.aktuelle_einschreibung = ergebnis.einschreibung
        self.aktueller_dateiname = dateiname
        self.schreibgeschuetzt = (
            ergebnis.status == Ladestatus.TEILWEISE
        )
        self.ungespeicherte_aenderungen = False

        self._ansicht_aktualisieren()

        meldung = ergebnis.meldung
        if self.schreibgeschuetzt:
            meldung += (
                "\nDie Einschreibung ist schreibgeschützt. "
                "Die angezeigten Kennzahlen können unvollständig sein."
            )

        self.ansicht.meldung_anzeigen(meldung)

    def einschreibung_speichern(self, dateiname: str) -> bool:
        """Speichert die aktuelle Einschreibung und meldet den Erfolg zurück."""
        try:
            einschreibung = self._aenderbare_einschreibung()
        except ValueError as fehler:
            self.ansicht.meldung_anzeigen(str(fehler))
            return False

        ergebnis = self.speicher.speichern(einschreibung, dateiname)

        if ergebnis.erfolg:
            self.aktueller_dateiname = dateiname
            self.ungespeicherte_aenderungen = False
            self._ansicht_aktualisieren()

        self.ansicht.meldung_anzeigen(ergebnis.meldung)
        return ergebnis.erfolg

    def aktuelle_einschreibung_speichern(self) -> None:
        """Speichert direkt in die aktuell geöffnete Datei."""
        try:
            self._aenderbare_einschreibung()
        except ValueError as fehler:
            self.ansicht.meldung_anzeigen(str(fehler))
            return

        if self.aktueller_dateiname is None:
            self.ansicht.meldung_anzeigen(
                "Für diese Einschreibung ist noch kein Dateiname festgelegt."
            )
            return

        self.einschreibung_speichern(self.aktueller_dateiname)

    def einschreibungen_auflisten(self) -> list[str]:
        """Gibt die Namen der verfügbaren Speicherdateien zurück."""
        try:
            return self.speicher.dateien_auflisten()
        except OSError as fehler:
            self.ansicht.meldung_anzeigen(
                f"Fehler beim Auflisten der Speicherdateien: {fehler}"
            )
            return []

    def einschreibung_anlegen(
        self,
        studierender: Studierender,
        studienablaufplan: Studienablaufplan,
        einschreibedatum: date,
        geplantes_abschlussdatum: date,
    ) -> None:
        """Legt eine neue Einschreibung an und zeigt sie im Dashboard."""
        if not self._wechsel_erlaubt():
            return

        try:
            neue_einschreibung = Einschreibung(
                studierender=studierender,
                studienablaufplan=studienablaufplan,
                einschreibedatum=einschreibedatum,
                geplantes_abschlussdatum=geplantes_abschlussdatum,
            )
        except (TypeError, ValueError) as fehler:
            self.ansicht.meldung_anzeigen(
                f"Die Einschreibung konnte nicht angelegt werden: {fehler}"
            )
            return

        self.aktuelle_einschreibung = neue_einschreibung
        self.aktueller_dateiname = None
        self.schreibgeschuetzt = False
        self._aenderung_vermerken()

        self.ansicht.meldung_anzeigen(
            "Die neue Einschreibung wurde erfolgreich angelegt."
        )

    def kurs_belegen(
        self,
        kurs: Kurs,
        art: BelegungsArt = BelegungsArt.REGULAER,
        anerkennungsnote: float | None = None,
        belegungsdatum: date | None = None,
    ) -> None:
        """Belegt einen Kurs in der aktuellen Einschreibung."""
        try:
            einschreibung = self._aenderbare_einschreibung()
            einschreibung.kurs_belegen(
                kurs=kurs,
                art=art,
                anerkennungsnote=anerkennungsnote,
                belegungsdatum=belegungsdatum,
            )
        except (TypeError, ValueError) as fehler:
            self.ansicht.meldung_anzeigen(str(fehler))
            return

        self._aenderung_vermerken()

    def wahlmodul_waehlen(self, modul: Modul) -> None:
        """Wählt ein Wahlpflichtmodul aus."""
        try:
            einschreibung = self._aenderbare_einschreibung()
            einschreibung.wahlmodul_waehlen(modul)
        except (TypeError, ValueError) as fehler:
            self.ansicht.meldung_anzeigen(str(fehler))
            return

        self._aenderung_vermerken()

    def _aenderbare_belegung(self, belegung: Belegung) -> Belegung:
        """Prüft, ob die Belegung zur aktuellen, bearbeitbaren Einschreibung gehört."""
        einschreibung = self._aenderbare_einschreibung()

        if not isinstance(belegung, Belegung):
            raise TypeError("Es muss ein gültiges Belegung-Objekt übergeben werden.")

        ist_enthalten = any(b is belegung for b in einschreibung.belegungen)
        if not ist_enthalten:
            raise ValueError("Die Belegung gehört nicht zur aktuellen Einschreibung.")

        return belegung

    def pruefungsleistung_waehlen(
        self,
        belegung: Belegung,
        pruefungsleistung: Pruefungsleistung,
    ) -> None:
        """Wählt eine Prüfungsoption und vermerkt eine tatsächliche Änderung."""
        try:
            gepruefte_belegung = self._aenderbare_belegung(belegung)
            bisherige_leistung = gepruefte_belegung.pruefungsleistung

            gepruefte_belegung.pruefungsleistung_waehlen(
                pruefungsleistung
            )
        except (TypeError, ValueError) as fehler:
            self.ansicht.meldung_anzeigen(str(fehler))
            return

        if bisherige_leistung is not gepruefte_belegung.pruefungsleistung:
            self._aenderung_vermerken()

    def bearbeitung_starten(
        self,
        belegung: Belegung,
        startdatum: date
    ) -> None:
        """Startet die Bearbeitung einer Belegung."""
        try:
            gepruefte_belegung = self._aenderbare_belegung(belegung)
            gepruefte_belegung.bearbeitung_starten(startdatum)
        except (TypeError, ValueError) as fehler:
            self.ansicht.meldung_anzeigen(str(fehler))
            return

        self._aenderung_vermerken()

    def pruefungsversuch_anlegen(
        self,
        belegung: Belegung,
        abgabetermin: date | None = None
    ) -> None:
        """Legt einen Prüfungsversuch für eine Belegung an."""
        try:
            gepruefte_belegung = self._aenderbare_belegung(belegung)
            gepruefte_belegung.pruefungsversuch_anlegen(
                abgabetermin=abgabetermin
            )
        except (TypeError, ValueError) as fehler:
            self.ansicht.meldung_anzeigen(str(fehler))
            return

        self._aenderung_vermerken()

    def abgabe_erfassen(
            self,
            belegung: Belegung,
            eintrags_id: int,
            abgabedatum: date,
    ) -> None:
        """Erfasst die Abgabe eines Prüfungsversuchs."""
        try:
            gepruefte_belegung = self._aenderbare_belegung(belegung)
            gepruefte_belegung.abgabe_erfassen(
                eintrags_id=eintrags_id, abgabedatum=abgabedatum
            )
        except (TypeError, ValueError) as fehler:
            self.ansicht.meldung_anzeigen(str(fehler))
            return

        self._aenderung_vermerken()

    def note_erfassen(
            self,
            belegung: Belegung,
            eintrags_id: int,
            note: float,
    ) -> None:
        """Erfasst die Note eines Prüfungsversuchs."""
        try:
            gepruefte_belegung = self._aenderbare_belegung(belegung)
            gepruefte_belegung.note_erfassen(
                eintrags_id=eintrags_id, note=note
            )
        except (TypeError, ValueError) as fehler:
            self.ansicht.meldung_anzeigen(str(fehler))
            return

        self._aenderung_vermerken()

    def note_korrigieren(
        self,
        belegung: Belegung,
        eintrags_id: int,
        neue_note: float
    ) -> None:
        """Korrigiert eine Note und fragt bei betroffenen Folgeversuchen nach."""
        try:
            gepruefte_belegung = self._aenderbare_belegung(belegung)

            try:
                gepruefte_belegung.note_korrigieren(
                    eintrags_id=eintrags_id,
                    neue_note=neue_note,
                )
            except BestaetigungErforderlich as hinweis:
                if not self.ansicht.bestaetigung_abfragen(str(hinweis)):
                    return

                gepruefte_belegung.note_korrigieren(
                    eintrags_id=eintrags_id,
                    neue_note=neue_note,
                    bestaetigt=True,
                )

        except (TypeError, ValueError) as fehler:
            self.ansicht.meldung_anzeigen(str(fehler))
            return

        self._aenderung_vermerken()

    def beenden_erlaubt(self) -> bool:
        """Prüft, ob die Anwendung geschlossen werden darf."""
        return self._wechsel_erlaubt()


class TkDashboardAnsicht:
    """Stellt das Dashboard in einem Tkinter-Fenster dar."""

    def __init__(self, fenster: tk.Tk) -> None:
        """Erstellt die Anzeigeelemente des Dashboards."""
        self.fenster = fenster
        self.steuerung: "DashboardSteuerung | None" = None
        self._belegungen_nach_zeile: dict[str, Belegung] = {}
        self._versuche_nach_zeile: dict[str, int] = {}
        self._angezeigte_belegung: Belegung | None = None
        self._belegbare_kurse: dict[str, Kurs] = {}
        self._wahlmodule: dict[str, Modul] = {}
        self._pruefungsoptionen: dict[str, Pruefungsleistung] = {}
        self._module_nach_zeile: dict[str, Modul] = {}

        self.wahlmodul_text = tk.StringVar(
            master=self.fenster,
            value="",
        )
        self.pruefungsform_text = tk.StringVar(
            master=self.fenster,
            value="",
        )
        self.neuer_kurs_text = tk.StringVar(
            master=self.fenster,
            value="",
        )
        self.dateiname_text = tk.StringVar(
            master=self.fenster,
            value="",
        )
        self.studienbeginn_text = tk.StringVar(
            master=self.fenster,
            value="Studienbeginn: –",
        )
        self.zeitmodell_text = tk.StringVar(
            master=self.fenster,
            value="Zeitmodell: –",
        )
        self.notenziel_text = tk.StringVar(
            master=self.fenster,
            value="Notenziel: 2,50 – noch keine benoteten Leistungen",
        )

        self.moduluebersicht_text = tk.StringVar(
            master=self.fenster,
            value="Module: Noch keine Einschreibung geladen",
        )

        self.fenster.title("Studien-Dashboard")
        self.fenster.minsize(750, 350)
        self.fenster.protocol(
            "WM_DELETE_WINDOW",
            self._beenden_anfragen,
        )

        # Textvariablen mit Anfangstexten initialisieren.
        self.studierenden_text = tk.StringVar(
            master=self.fenster, value="Keine Einschreibung ausgewählt"
        )
        self.studiengang_text = tk.StringVar(
            master=self.fenster, value="Studiengang: –"
        )
        self.ects_text = tk.StringVar(
            master=self.fenster, value="ECTS: –"
        )
        self.ausstehende_ects_text = tk.StringVar(
            master=self.fenster,
            value="Ausstehende ECTS: –",
        )
        self.fortschrittssemester_text = tk.StringVar(
            master=self.fenster,
            value="Semester nach Fortschritt: –",
        )
        self.zeitsemester_text = tk.StringVar(
            master=self.fenster,
            value="Semester laut Zeitmodell: –",
        )
        self.soll_ects_text = tk.StringVar(
            master=self.fenster,
            value="ECTS laut Zeitplan: –",
        )
        self.zeitplanstatus_text = tk.StringVar(
            master=self.fenster,
            value="Zeitplanstatus: –",
        )
        self.ects_abweichung_text = tk.StringVar(
            master=self.fenster,
            value="ECTS-Abweichung ohne Bewertungspuffer: –",
        )
        self.bewertungspuffer_text = tk.StringVar(
            master=self.fenster,
            value="In Bewertung: –",
        )
        self.abschlussziel_text = tk.StringVar(
            master=self.fenster,
            value="Persönliches Abschlussziel: –",
        )
        self.planende_text = tk.StringVar(
            master=self.fenster,
            value="Ende laut Studienablaufplan: –",
        )
        self.notenschnitt_text = tk.StringVar(
            master=self.fenster, value="Notendurchschnitt: –"
        )
        self.schreibschutz_text = tk.StringVar(
            master=self.fenster, value="Keine Einschreibung geladen"
        )
        self.aenderungsstatus_text = tk.StringVar(
            master=self.fenster, value="Keine ungespeicherten Änderungen"
        )
        self.kurszeitraum_text = tk.StringVar(
            master=self.fenster,
            value="Ausgewählter Kurs – Belegt: – · Beginn: – · Abschluss: –",
        )

        # Gemeinsamer äußerer Rahmen.
        rahmen = ttk.Frame(self.fenster, padding=15)
        rahmen.pack(fill="both", expand=True)

        # Statusanzeigen bleiben auf beiden Registerkarten sichtbar.
        ttk.Label(
            rahmen,
            textvariable=self.schreibschutz_text,
        ).pack(anchor="w", pady=(0, 2))

        ttk.Label(
            rahmen,
            textvariable=self.aenderungsstatus_text,
        ).pack(anchor="w", pady=(0, 8))

        # Gemeinsame Dateiauswahl und Speicherfunktionen.
        dateirahmen = ttk.Frame(rahmen)
        dateirahmen.pack(fill="x")

        self.dateiauswahl = ttk.Combobox(
            dateirahmen,
            textvariable=self.dateiname_text,
            state="readonly",
        )
        self.dateiauswahl.pack(
            side="left",
            fill="x",
            expand=True,
            padx=(0, 5),
        )

        self.aktualisieren_button = ttk.Button(
            dateirahmen,
            text="Aktualisieren",
            command=self._dateiliste_aktualisieren,
            state="disabled",
        )
        self.aktualisieren_button.pack(side="left", padx=(0, 5))

        self.laden_button = ttk.Button(
            dateirahmen,
            text="Laden",
            command=self._einschreibung_laden,
            state="disabled",
        )
        self.laden_button.pack(side="left", padx=(0, 5))

        self.speichern_button = ttk.Button(
            dateirahmen,
            text="Speichern",
            command=self._einschreibung_speichern,
            state="disabled",
        )
        self.speichern_button.pack(side="left", padx=(0, 5))

        self.speichern_unter_button = ttk.Button(
            dateirahmen,
            text="Speichern unter …",
            command=self._einschreibung_speichern_unter,
            state="disabled",
        )
        self.speichern_unter_button.pack(side="left")

        # Registerkarten unterhalb der gemeinsamen Bedienelemente.
        register = ttk.Notebook(rahmen)
        register.pack(fill="both", expand=True, pady=(10, 0))

        uebersichtsseite = ttk.Frame(register, padding=10)
        kursseite = ttk.Frame(register, padding=10)
        modulseite = ttk.Frame(register, padding=10)

        register.add(
            uebersichtsseite,
            text="Studienübersicht",
        )
        register.add(
            kursseite,
            text="Kurse und Prüfungen",
        )

        register.add(
            modulseite,
            text="Module",
        )

        # ------------------------------------------------------------
        # Registerkarte 1: Studienübersicht
        # ------------------------------------------------------------

        uebersichtsrahmen = ttk.Frame(uebersichtsseite)
        uebersichtsrahmen.pack(fill="both", expand=True)
        uebersichtsrahmen.columnconfigure(0, weight=1)
        uebersichtsrahmen.columnconfigure(1, weight=1)

        stammdatenrahmen = ttk.Frame(uebersichtsrahmen)
        stammdatenrahmen.grid(
            row=0,
            column=0,
            sticky="nw",
            padx=(0, 25),
        )

        fortschrittsrahmen = ttk.Frame(uebersichtsrahmen)
        fortschrittsrahmen.grid(
            row=0,
            column=1,
            sticky="nw",
        )

        # Linke Spalte: Stammdaten, Leistungen und Module.
        ttk.Label(
            stammdatenrahmen,
            textvariable=self.studierenden_text,
        ).pack(anchor="w", pady=2)

        ttk.Label(
            stammdatenrahmen,
            textvariable=self.studiengang_text,
        ).pack(anchor="w", pady=2)

        ttk.Label(
            stammdatenrahmen,
            textvariable=self.zeitmodell_text,
        ).pack(anchor="w", pady=2)

        ttk.Label(
            stammdatenrahmen,
            textvariable=self.studienbeginn_text,
        ).pack(anchor="w", pady=2)

        ttk.Label(
            stammdatenrahmen,
            textvariable=self.ects_text,
        ).pack(anchor="w", pady=2)

        ttk.Label(
            stammdatenrahmen,
            textvariable=self.notenschnitt_text,
        ).pack(anchor="w", pady=2)

        self.notenziel_label = ttk.Label(
            stammdatenrahmen,
            textvariable=self.notenziel_text,
            foreground="gray",
        )
        self.notenziel_label.pack(anchor="w", pady=2)

        ttk.Label(
            stammdatenrahmen,
            textvariable=self.moduluebersicht_text,
            justify="left",
        ).pack(anchor="w", pady=(8, 2))

        # Rechte Spalte: Fortschritt und Zeitplan.
        ttk.Label(
            fortschrittsrahmen,
            textvariable=self.ausstehende_ects_text,
        ).pack(anchor="w", pady=2)

        ttk.Label(
            fortschrittsrahmen,
            textvariable=self.fortschrittssemester_text,
        ).pack(anchor="w", pady=2)

        ttk.Label(
            fortschrittsrahmen,
            textvariable=self.zeitsemester_text,
        ).pack(anchor="w", pady=2)

        ttk.Label(
            fortschrittsrahmen,
            textvariable=self.soll_ects_text,
        ).pack(anchor="w", pady=2)

        self.zeitplanstatus_label = ttk.Label(
            fortschrittsrahmen,
            textvariable=self.zeitplanstatus_text,
            foreground="gray",
        )
        self.zeitplanstatus_label.pack(anchor="w", pady=2)

        ttk.Label(
            fortschrittsrahmen,
            textvariable=self.ects_abweichung_text,
        ).pack(anchor="w", pady=2)

        ttk.Label(
            fortschrittsrahmen,
            textvariable=self.bewertungspuffer_text,
        ).pack(anchor="w", pady=2)

        ttk.Label(
            fortschrittsrahmen,
            textvariable=self.abschlussziel_text,
        ).pack(anchor="w", pady=2)

        ttk.Label(
            fortschrittsrahmen,
            textvariable=self.planende_text,
        ).pack(anchor="w", pady=2)

        # ------------------------------------------------------------
        # Registerkarte 2: Kurse und Prüfungen
        # ------------------------------------------------------------

        # Wahlpflichtmodule auswählen.
        wahlrahmen = ttk.Frame(kursseite)
        wahlrahmen.pack(fill="x", pady=(0, 5))

        self.wahlmodulauswahl = ttk.Combobox(
            wahlrahmen,
            textvariable=self.wahlmodul_text,
            state="disabled",
        )
        self.wahlmodulauswahl.pack(
            side="left",
            fill="x",
            expand=True,
            padx=(0, 5),
        )

        self.wahlmodul_button = ttk.Button(
            wahlrahmen,
            text="Wahlmodul wählen",
            command=self._wahlmodul_waehlen,
            state="disabled",
        )
        self.wahlmodul_button.pack(side="left")

        # Neue Kurse belegen oder als Anerkennung erfassen.
        belegungsrahmen = ttk.Frame(kursseite)
        belegungsrahmen.pack(fill="x", pady=(0, 5))

        self.kursauswahl = ttk.Combobox(
            belegungsrahmen,
            textvariable=self.neuer_kurs_text,
            state="disabled",
        )
        self.kursauswahl.pack(
            side="left",
            fill="x",
            expand=True,
            padx=(0, 5),
        )

        self.belegen_button = ttk.Button(
            belegungsrahmen,
            text="Kurs belegen",
            command=self._kurs_belegen,
            state="disabled",
        )
        self.belegen_button.pack(side="left")

        self.anerkennung_button = ttk.Button(
            belegungsrahmen,
            text="Als anerkannt erfassen",
            command=self._anerkennung_erfassen,
            state="disabled",
        )
        self.anerkennung_button.pack(side="left", padx=(5, 0))

        # Tabelle der belegten Kurse.
        self.kurstabelle = ttk.Treeview(
            kursseite,
            columns=("code", "kurs", "ects", "status", "note"),
            show="headings",
            height=5,
            selectmode="browse",
        )

        self.kurstabelle.heading("code", text="Kurscode")
        self.kurstabelle.column("code", width=110, anchor="w")

        self.kurstabelle.heading("kurs", text="Kurs")
        self.kurstabelle.column("kurs", width=250, anchor="w")

        self.kurstabelle.heading("ects", text="ECTS")
        self.kurstabelle.column("ects", width=60, anchor="center")

        self.kurstabelle.heading("status", text="Status")
        self.kurstabelle.column("status", width=210, anchor="w")

        self.kurstabelle.heading("note", text="Note")
        self.kurstabelle.column("note", width=80, anchor="center")

        self.kurstabelle.pack(
            fill="both",
            expand=True,
            pady=(5, 0),
        )

        # Aktionen für den ausgewählten Kurs.
        aktionsrahmen = ttk.Frame(kursseite)
        aktionsrahmen.pack(fill="x", pady=(5, 0))

        self.bearbeitung_button = ttk.Button(
            aktionsrahmen,
            text="Bearbeitung starten",
            command=self._bearbeitung_starten,
            state="disabled",
        )
        self.bearbeitung_button.pack(side="left", padx=(0, 5))

        self.versuch_button = ttk.Button(
            aktionsrahmen,
            text="Prüfungsversuch anlegen",
            command=self._pruefungsversuch_anlegen,
            state="disabled",
        )
        self.versuch_button.pack(side="left", padx=(0, 5))

        # Prüfungsform des ausgewählten Kurses.
        pruefungsrahmen = ttk.Frame(kursseite)
        pruefungsrahmen.pack(fill="x", pady=(5, 0))

        ttk.Label(
            pruefungsrahmen,
            text="Prüfungsform:",
        ).pack(side="left", padx=(0, 5))

        self.pruefungsformauswahl = ttk.Combobox(
            pruefungsrahmen,
            textvariable=self.pruefungsform_text,
            state="disabled",
        )
        self.pruefungsformauswahl.pack(
            side="left",
            fill="x",
            expand=True,
            padx=(0, 5),
        )

        self.pruefungsform_button = ttk.Button(
            pruefungsrahmen,
            text="Prüfungsform wählen",
            command=self._pruefungsleistung_waehlen,
            state="disabled",
        )
        self.pruefungsform_button.pack(side="left")

        # Datumsangaben des ausgewählten Kurses.
        ttk.Label(
            kursseite,
            textvariable=self.kurszeitraum_text,
        ).pack(anchor="w", pady=(5, 0))

        # Historie der Prüfungsversuche.
        ttk.Label(
            kursseite,
            text="Prüfungsversuche des ausgewählten Kurses",
        ).pack(anchor="w", pady=(10, 5))

        self.versuchstabelle = ttk.Treeview(
            kursseite,
            columns=("id", "versuch", "abgabe", "note", "status"),
            show="headings",
            height=3,
            selectmode="browse",
        )

        self.versuchstabelle.heading("id", text="Eintrags-ID")
        self.versuchstabelle.column("id", width=90, anchor="center")

        self.versuchstabelle.heading("versuch", text="Versuch")
        self.versuchstabelle.column("versuch", width=70, anchor="center")

        self.versuchstabelle.heading("abgabe", text="Abgegeben am")
        self.versuchstabelle.column("abgabe", width=120, anchor="center")

        self.versuchstabelle.heading("note", text="Note")
        self.versuchstabelle.column("note", width=80, anchor="center")

        self.versuchstabelle.heading("status", text="Status")
        self.versuchstabelle.column("status", width=210, anchor="w")

        self.versuchstabelle.pack(fill="both", expand=True)

        # Aktionen für den ausgewählten Prüfungsversuch.
        versuchsaktionen = ttk.Frame(kursseite)
        versuchsaktionen.pack(fill="x", pady=(5, 0))

        self.abgabe_button = ttk.Button(
            versuchsaktionen,
            text="Abgabe erfassen",
            command=self._abgabe_erfassen,
            state="disabled",
        )
        self.abgabe_button.pack(side="left", padx=(0, 5))

        self.note_button = ttk.Button(
            versuchsaktionen,
            text="Note erfassen",
            command=self._note_erfassen,
            state="disabled",
        )
        self.note_button.pack(side="left", padx=(0, 5))

        self.notenkorrektur_button = ttk.Button(
            versuchsaktionen,
            text="Note korrigieren",
            command=self._note_korrigieren,
            state="disabled",
        )
        self.notenkorrektur_button.pack(side="left", padx=(0, 5))

        # Kursauswahl mit der Detailanzeige verbinden.
        self.kurstabelle.bind(
            "<<TreeviewSelect>>",
            self._kursauswahl_geaendert,
        )

        # Modultabelle innerhalb von __init__ erstellen.
        modultabellenrahmen = ttk.Frame(modulseite)
        modultabellenrahmen.pack(fill="both", expand=True)

        self.modultabelle = ttk.Treeview(
            modultabellenrahmen,
            columns=("kurse", "status"),
            show="tree headings",
            height=10,
            selectmode="browse",
        )

        self.modultabelle.heading("#0", text="Modul / Statusgruppe")
        self.modultabelle.heading("kurse", text="Anzahl Kurse")
        self.modultabelle.heading("status", text="Status")

        self.modultabelle.column("#0", width=320, anchor="w")
        self.modultabelle.column("kurse", width=100, anchor="center")
        self.modultabelle.column("status", width=240, anchor="w")

        modulscrollbar = ttk.Scrollbar(
            modultabellenrahmen,
            orient="vertical",
            command=self.modultabelle.yview,
        )
        self.modultabelle.configure(
            yscrollcommand=modulscrollbar.set,
        )

        modulscrollbar.pack(side="right", fill="y")
        self.modultabelle.pack(side="left", fill="both", expand=True)

        # Kurse des ausgewählten Moduls anzeigen.
        ttk.Label(
            modulseite,
            text="Kurse des ausgewählten Moduls",
        ).pack(anchor="w", pady=(10, 4))

        modulkursrahmen = ttk.Frame(modulseite)
        modulkursrahmen.pack(fill="both", expand=True)

        self.modulkurstabelle = ttk.Treeview(
            modulkursrahmen,
            columns=("code", "kurs", "ects"),
            show="headings",
            height=5,
            selectmode="browse",
        )

        self.modulkurstabelle.heading("code", text="Kurscode")
        self.modulkurstabelle.heading("kurs", text="Kurs")
        self.modulkurstabelle.heading("ects", text="ECTS")

        self.modulkurstabelle.column("code", width=130, anchor="w")
        self.modulkurstabelle.column("kurs", width=350, anchor="w")
        self.modulkurstabelle.column("ects", width=80, anchor="center")

        modulkursscrollbar = ttk.Scrollbar(
            modulkursrahmen,
            orient="vertical",
            command=self.modulkurstabelle.yview,
        )
        self.modulkurstabelle.configure(
            yscrollcommand=modulkursscrollbar.set,
        )

        modulkursscrollbar.pack(side="right", fill="y")
        self.modulkurstabelle.pack(
            side="left",
            fill="both",
            expand=True,
        )

        self.modultabelle.bind(
            "<<TreeviewSelect>>",
            self._modulauswahl_geaendert,
        )

    def steuerung_verbinden(
        self,
        steuerung: "DashboardSteuerung",
    ) -> None:
        """Verbindet die Ansicht mit der Steuerung und lädt die Dateiliste."""
        self.steuerung = steuerung
        self.aktualisieren_button.configure(state="normal")
        self._dateiliste_aktualisieren()

    def _dateiliste_aktualisieren(self) -> None:
        """Aktualisiert die auswählbaren Speicherdateien."""
        if self.steuerung is None:
            return

        bisherige_auswahl = self.dateiname_text.get()
        dateien = self.steuerung.einschreibungen_auflisten()
        self.dateiauswahl.configure(values=dateien)

        if not dateien:
            self.dateiname_text.set("")
            self.laden_button.configure(state="disabled")
        elif bisherige_auswahl in dateien:
            self.laden_button.configure(state="normal")
        else:
            self.dateiname_text.set(dateien[0])
            self.laden_button.configure(state="normal")

    def _einschreibung_laden(self) -> None:
        """Übergibt die ausgewählte Datei zum Laden an die Steuerung."""
        if self.steuerung is None:
            return

        dateiname = self.dateiname_text.get()
        if not dateiname:
            self.meldung_anzeigen("Bitte wähle eine Datei aus.")
            return

        self.steuerung.einschreibung_auswaehlen(dateiname)

    def dashboard_anzeigen(
        self,
        einschreibung: Einschreibung,
        schreibgeschuetzt: bool = False,
    ) -> None:
        """Aktualisiert die angezeigten Studiendaten."""
        studierender = einschreibung.studierender
        studiengang = einschreibung.studienablaufplan.studiengang

        self.studierenden_text.set(
            f"{studierender.name} · Matrikelnummer: {studierender.matrikelnummer}"
        )
        self.studiengang_text.set(
            f"Studiengang: {studiengang.bezeichnung}"
        )
        zeitmodelltexte = {
            Zeitmodell.VOLLZEIT: "Vollzeit",
            Zeitmodell.TEILZEIT_I: "Teilzeit I",
            Zeitmodell.TEILZEIT_II: "Teilzeit II",
        }
        zeitmodell_text = zeitmodelltexte[
            einschreibung.studienablaufplan.zeitmodell
        ]
        self.zeitmodell_text.set(f"Zeitmodell: {zeitmodell_text}")

        studienbeginn = einschreibung.einschreibedatum.strftime(
            "%d.%m.%Y"
        )
        self.studienbeginn_text.set(
            f"Studienbeginn: {studienbeginn}"
        )
        self.ects_text.set(
            f"ECTS: {einschreibung.erreichte_ects} / {studiengang.gesamte_ects}"
        )
        ausstehende_ects = einschreibung.ausstehende_ects
        self.ausstehende_ects_text.set(
            f"Ausstehende ECTS: {ausstehende_ects}"
        )

        if ausstehende_ects == 0:
            self.fortschrittssemester_text.set(
                "Studienfortschritt: ECTS-Ziel erreicht"
            )
        else:
            self.fortschrittssemester_text.set(
                f"Semester nach Fortschritt: {einschreibung.fortschrittssemester}"
            )
        schnitt = einschreibung.notendurchschnitt
        if schnitt is None:
            self.notenschnitt_text.set(
                "Notendurchschnitt: Noch keine benoteten Leistungen"
            )
        else:
            note_formatiert = f"{schnitt:.2f}".replace(".", ",")
            self.notenschnitt_text.set(
                f"Notendurchschnitt: {note_formatiert}"
            )

        notenziel = 2.5

        if schreibgeschuetzt:
            self.notenziel_text.set(
                "Notenziel: 2,50 – wegen unvollständiger Daten "
                "nicht verlässlich beurteilbar"
            )
            self.notenziel_label.configure(foreground="gray")
        elif schnitt is None:
            self.notenziel_text.set(
                "Notenziel: 2,50 – noch keine benoteten Leistungen"
            )
            self.notenziel_label.configure(foreground="gray")
        elif schnitt <= notenziel:
            self.notenziel_text.set(
                "Notenziel: 2,50 – aktuell erreicht"
            )
            self.notenziel_label.configure(foreground="darkgreen")
        else:
            self.notenziel_text.set(
                "Notenziel: 2,50 – aktuell noch nicht erreicht"
            )
            self.notenziel_label.configure(foreground="red")

        abgeschlossen = len(einschreibung.abgeschlossene_module)
        in_bearbeitung = len(einschreibung.module_in_bearbeitung)
        in_bewertung = len(einschreibung.module_in_bewertung)
        nicht_begonnen = len(einschreibung.nicht_begonnene_module)
        endgueltig_nicht_bestanden = len(
            einschreibung.endgueltig_nicht_bestandene_module
        )

        modul_text = (
            "Module – Pflicht und gewählte Wahlmodule:\n"
            f"Abgeschlossen: {abgeschlossen} · In Bearbeitung: {in_bearbeitung}\n"
            f"Auf Bewertung wartend: {in_bewertung}\n"
            f"Noch nicht begonnen: {nicht_begonnen} · "
            f"Endgültig nicht bestanden: {endgueltig_nicht_bestanden}"
        )

        if schreibgeschuetzt:
            modul_text += (
                "\nAngaben wegen unvollständiger Daten möglicherweise unvollständig."
            )

        self.moduluebersicht_text.set(modul_text)

        if schreibgeschuetzt:
            self.schreibschutz_text.set(
                "Schreibgeschützt – Daten und Kennzahlen möglicherweise unvollständig"
            )
            self.speichern_button.configure(state="disabled")
            self.speichern_unter_button.configure(state="disabled")
            self.bearbeitung_button.configure(state="disabled")
            self.versuch_button.configure(state="disabled")
            self.abgabe_button.configure(state="disabled")
            self.note_button.configure(state="disabled")
            self.notenkorrektur_button.configure(state="disabled")
        else:
            self.schreibschutz_text.set("Bearbeitung möglich")
            self.speichern_button.configure(state="normal")
            self.speichern_unter_button.configure(state="normal")
            self.bearbeitung_button.configure(state="normal")
            self.versuch_button.configure(state="normal")
            self.abgabe_button.configure(state="normal")
            self.note_button.configure(state="normal")
            self.notenkorrektur_button.configure(state="normal")
        stichtag = date.today()

        if stichtag < einschreibung.einschreibedatum:
            self.zeitsemester_text.set(
                "Semester laut Zeitmodell: Studium noch nicht begonnen"
            )
            self.soll_ects_text.set(
                "ECTS laut Zeitplan: Studium noch nicht begonnen"
            )
            self.zeitplanstatus_text.set(
                "Zeitplanstatus: Studium noch nicht begonnen"
            )
            self.zeitplanstatus_label.configure(foreground="gray")
            self.ects_abweichung_text.set(
                "ECTS-Abweichung: Studium noch nicht begonnen"
            )
        else:
            zeitsemester = einschreibung.zeitsemester_berechnen(stichtag)
            self.zeitsemester_text.set(
                f"Semester laut Zeitmodell: {zeitsemester}"
            )

            soll_ects = einschreibung.soll_ects_berechnen(stichtag)
            soll_ects_formatiert = f"{soll_ects:.1f}".replace(".", ",")
            self.soll_ects_text.set(
                f"ECTS laut Zeitplan: {soll_ects_formatiert}"
            )

            zeitplanstatus = einschreibung.zeitplanstatus_berechnen(stichtag)
            zeitplanstatustexte = {
                Zeitplanstatus.VOR_DEM_ZEITPLAN: "Vor dem Zeitplan",
                Zeitplanstatus.IM_ZEITPLAN: "Im Zeitplan",
                Zeitplanstatus.HINTER_DEM_ZEITPLAN: "Hinter dem Zeitplan",
            }
            self.zeitplanstatus_text.set(
                f"Zeitplanstatus: {zeitplanstatustexte[zeitplanstatus]}"
            )

            if schreibgeschuetzt:
                zeitplanfarbe = "gray"
            elif zeitplanstatus == Zeitplanstatus.HINTER_DEM_ZEITPLAN:
                zeitplanfarbe = "red"
            else:
                zeitplanfarbe = "darkgreen"

            self.zeitplanstatus_label.configure(foreground=zeitplanfarbe)


            abweichung = einschreibung.erreichte_ects - soll_ects
            abweichung_formatiert = (
                f"{abs(abweichung):.1f}".replace(".", ",")
            )

            if isclose(
                    abweichung,
                    0.0,
                    rel_tol=0.0,
                    abs_tol=1e-9,
            ):
                abweichung_text = "Genau im Soll"
            elif abweichung < 0:
                abweichung_text = (
                    f"{abweichung_formatiert} ECTS hinter dem Soll"
                )
            else:
                abweichung_text = (
                    f"{abweichung_formatiert} ECTS vor dem Soll"
                )

            self.ects_abweichung_text.set(
                "ECTS-Abweichung ohne Bewertungspuffer: "
                f"{abweichung_text}"
            )

        ects_in_bewertung = einschreibung.ects_in_bewertung
        if ects_in_bewertung > 0:
            self.bewertungspuffer_text.set(
                f"In Bewertung: {ects_in_bewertung} ECTS "
                "(Puffer gegen Zeitplanrückstand)"
            )
        else:
            self.bewertungspuffer_text.set("In Bewertung: 0 ECTS")

        self._abschlusstermine_anzeigen(
            einschreibung,
            stichtag,
            schreibgeschuetzt,
        )

        self._modultabelle_aktualisieren(einschreibung)
        self._kurstabelle_aktualisieren(einschreibung)

        self._wahlmodulauswahl_aktualisieren(
            einschreibung,
            schreibgeschuetzt,
        )

        self._kursauswahl_aktualisieren(
            einschreibung,
            schreibgeschuetzt,
        )

    def _abschlusstermine_anzeigen(
        self,
        einschreibung: Einschreibung,
        stichtag: date,
        schreibgeschuetzt: bool,
    ) -> None:
        """Zeigt die Abschlusstermine mit ihrem Terminstatus an."""
        termine = (
            (
                "Persönliches Abschlussziel",
                einschreibung.geplantes_abschlussdatum,
                self.abschlussziel_text,
            ),
            (
                "Ende laut Studienablaufplan",
                einschreibung.planmaessiges_abschlussdatum,
                self.planende_text,
            ),
        )

        for beschriftung, termin, textvariable in termine:
            datum_formatiert = termin.strftime("%d.%m.%Y")

            if schreibgeschuetzt:
                zusatz = "Abschlussstatus wegen unvollständiger Daten unklar"
            elif einschreibung.abschluss_erreicht:
                zusatz = "Abschlussvoraussetzungen erfüllt"
            else:
                tage = (termin - stichtag).days

                if tage == 1:
                    zusatz = "noch 1 Tag"
                elif tage > 1:
                    zusatz = f"noch {tage} Tage"
                elif tage == 0:
                    zusatz = "heute fällig"
                else:
                    ueberfaellige_tage = abs(tage)

                    if ueberfaellige_tage == 1:
                        zusatz = "seit 1 Tag überschritten"
                    else:
                        zusatz = (
                            f"seit {ueberfaellige_tage} Tagen überschritten"
                        )

            textvariable.set(
                f"{beschriftung}: {datum_formatiert} – {zusatz}"
            )

    def _modulauswahl_geaendert(self, event=None) -> None:
        """Zeigt alle Kurse des ausgewählten Moduls."""
        for zeile in self.modulkurstabelle.get_children():
            self.modulkurstabelle.delete(zeile)

        auswahl = self.modultabelle.selection()
        if not auswahl:
            return

        modul = self._module_nach_zeile.get(auswahl[0])
        if modul is None:
            return

        for kurs in modul.kurse:
            self.modulkurstabelle.insert(
                "",
                "end",
                values=(
                    kurs.kurscode,
                    kurs.kursname,
                    kurs.ects,
                ),
            )

    def _modultabelle_aktualisieren(
        self,
        einschreibung: Einschreibung,
    ) -> None:
        """Gruppiert die Module nach Status und erhält die Modulauswahl."""
        # Vor dem Leeren merken, welches Modul ausgewählt ist.
        bisheriges_modul = None
        auswahl = self.modultabelle.selection()
        if auswahl:
            bisheriges_modul = self._module_nach_zeile.get(auswahl[0])

        # Die obersten Zeilen sind die Gruppen. Ihren Klappzustand merken.
        gruppen_offen = {}
        for gruppen_id in self.modultabelle.get_children():
            offen = self.modultabelle.item(gruppen_id, "open")
            gruppen_offen[gruppen_id] = self.modultabelle.tk.getboolean(offen)
            self.modultabelle.delete(gruppen_id)

        self._module_nach_zeile.clear()

        gruppen = (
            ("nicht_begonnen", "Noch nicht begonnen",
             einschreibung.nicht_begonnene_module),
            ("in_bearbeitung", "In Bearbeitung",
             einschreibung.module_in_bearbeitung),
            ("in_bewertung", "Auf Bewertung wartend",
             einschreibung.module_in_bewertung),
            ("abgeschlossen", "Abgeschlossen",
             einschreibung.abgeschlossene_module),
            ("endgueltig_nicht_bestanden", "Endgültig nicht bestanden",
             einschreibung.endgueltig_nicht_bestandene_module),
        )

        ausgewaehlte_zeile = None

        for gruppen_id, beschriftung, module in gruppen:
            # Eine Gruppenüberschrift auf der obersten Ebene einfügen.
            self.modultabelle.insert(
                "",
                "end",
                iid=gruppen_id,
                text=f"{beschriftung} ({len(module)})",
                open=gruppen_offen.get(gruppen_id, True),
            )

            # Jedes Modul unter seiner Gruppenüberschrift einfügen.
            for modul in module:
                zeilen_id = self.modultabelle.insert(
                    gruppen_id,
                    "end",
                    text=modul.modulname,
                    values=(len(modul.kurse), beschriftung),
                )
                self._module_nach_zeile[zeilen_id] = modul

                if modul is bisheriges_modul:
                    ausgewaehlte_zeile = zeilen_id

        if ausgewaehlte_zeile is not None:
            self.modultabelle.selection_set(ausgewaehlte_zeile)
            self.modultabelle.focus(ausgewaehlte_zeile)
            self.modultabelle.see(ausgewaehlte_zeile)

        self._modulauswahl_geaendert()

    def _kurstabelle_aktualisieren(
        self,
        einschreibung: Einschreibung,
    ) -> None:
        """Aktualisiert die Kursübersicht und erhält bestehende Auswahlen."""
        # Ausgewählte Belegung und Eintrags-ID vor dem Leeren merken.
        bisherige_belegung: Belegung | None = None
        auswahl = self.kurstabelle.selection()
        if auswahl:
            bisherige_belegung = self._belegungen_nach_zeile.get(
                auswahl[0]
            )

        bisherige_eintrags_id: int | None = None
        versuchsauswahl = self.versuchstabelle.selection()
        if versuchsauswahl:
            bisherige_eintrags_id = self._versuche_nach_zeile.get(
                versuchsauswahl[0]
            )

        # Historie, Kurszuordnung und Kurszeilen leeren.
        self._versuchstabelle_aktualisieren(None)
        self._belegungen_nach_zeile.clear()

        for eintrag in self.kurstabelle.get_children():
            self.kurstabelle.delete(eintrag)

        statustexte = {
            Bearbeitungsstatus.BELEGT: "Belegt",
            Bearbeitungsstatus.IN_BEARBEITUNG: "In Bearbeitung",
            Bearbeitungsstatus.IN_BEWERTUNG: "Auf Note wartend",
            Bearbeitungsstatus.BESTANDEN: "Bestanden",
            Bearbeitungsstatus.ENDGUELTIG_NICHT_BESTANDEN: (
                "Endgültig nicht bestanden"
            ),
        }

        wiederherzustellende_zeile: str | None = None

        for belegung in einschreibung.belegungen:
            if belegung.art == BelegungsArt.ANERKANNT:
                status_text = "Anerkannt"
            else:
                status_text = statustexte[belegung.bearbeitungsstatus]

            abschlussnote = belegung.abschlussnote
            if abschlussnote is None:
                note_text = "–"
            else:
                note_text = f"{abschlussnote:.2f}".replace(".", ",")

            zeilen_id = self.kurstabelle.insert(
                "",
                "end",
                values=(
                    belegung.kurs.kurscode,
                    belegung.kurs.kursname,
                    belegung.kurs.ects,
                    status_text,
                    note_text,
                ),
            )
            self._belegungen_nach_zeile[zeilen_id] = belegung

            if belegung is bisherige_belegung:
                wiederherzustellende_zeile = zeilen_id

        # Auswahl nur innerhalb derselben Belegung wiederherstellen.
        if wiederherzustellende_zeile is not None:
            self.kurstabelle.selection_set(wiederherzustellende_zeile)
            self.kurstabelle.focus(wiederherzustellende_zeile)
            self.kurstabelle.see(wiederherzustellende_zeile)

            self._versuchstabelle_aktualisieren(
                bisherige_belegung,
                bisherige_eintrags_id,
            )

    def _kursauswahl_geaendert(self, event=None) -> None:
        """Aktualisiert die Historie bei einem Wechsel der Kursauswahl."""
        auswahl = self.kurstabelle.selection()
        belegung = (
            self._belegungen_nach_zeile.get(auswahl[0])
            if auswahl
            else None
        )

        # Bereits aufgebaute Historie samt Versuchsauswahl erhalten.
        if belegung is self._angezeigte_belegung:
            return

        self._versuchstabelle_aktualisieren(belegung)

    def _pruefungsformauswahl_aktualisieren(
        self,
        belegung: Belegung | None,
    ) -> None:
        """Zeigt Prüfungsoptionen und berücksichtigt die Änderungssperren."""
        # Alte Zuordnung und Anzeige zurücksetzen.
        self._pruefungsoptionen.clear()
        self.pruefungsformauswahl.configure(
            values=(),
            state="disabled",
        )
        self.pruefungsform_button.configure(state="disabled")
        self.pruefungsform_text.set("")

        if belegung is None:
            return

        if belegung.art == BelegungsArt.ANERKANNT:
            self.pruefungsform_text.set(
                "Anerkennung – keine eigene Prüfung"
            )
            return

        # Lesbare Bezeichnungen für die Oberfläche.
        formtexte = {
            Pruefungsform.KLAUSUR: "Klausur",
            Pruefungsform.HAUSARBEIT: "Hausarbeit",
            Pruefungsform.SEMINARARBEIT: "Seminararbeit",
            Pruefungsform.FALLSTUDIE: "Fallstudie",
            Pruefungsform.PROJEKTBERICHT: "Projektbericht",
            Pruefungsform.ADVANCED_WORKBOOK: "Advanced Workbook",
            Pruefungsform.FACHPRAESENTATION: "Fachpräsentation",
            Pruefungsform.KONZEPTPRAESENTATION: "Konzeptpräsentation",
            Pruefungsform.PROJEKTPRAESENTATION: "Projektpräsentation",
            Pruefungsform.PORTFOLIO: "Portfolio",
            Pruefungsform.CREATIVE_WORKBOOK: "Creative Workbook",
            Pruefungsform.BACHELORARBEIT: "Bachelorarbeit",
            Pruefungsform.KOLLOQUIUM: "Kolloquium",
        }

        for leistung in belegung.kurs.pruefungsleistungen:
            anzeigetext = formtexte[leistung.form]
            self._pruefungsoptionen[anzeigetext] = leistung

        auswahlwerte = list(self._pruefungsoptionen)
        self.pruefungsformauswahl.configure(values=auswahlwerte)

        # Gespeicherte Auswahl anzeigen, auch wenn sie gesperrt ist.
        if belegung.pruefungsleistung is not None:
            self.pruefungsform_text.set(
                formtexte[belegung.pruefungsleistung.form]
            )
        elif belegung.pruefungsversuche:
            self.pruefungsform_text.set(
                "Keine Prüfungsform gespeichert"
            )
        elif auswahlwerte:
            self.pruefungsform_text.set("Bitte auswählen")
        else:
            self.pruefungsform_text.set(
                "Keine Prüfungsoptionen hinterlegt"
            )

        # Nur vor dem ersten Versuch und ohne Schreibschutz freigeben.
        if (
            not auswahlwerte
            or self.steuerung is None
            or self.steuerung.schreibgeschuetzt
            or belegung.pruefungsversuche
        ):
            return

        self.pruefungsformauswahl.configure(state="readonly")
        self.pruefungsform_button.configure(state="normal")

    def _kurszeitraum_anzeigen(
            self,
            belegung: Belegung | None,
    ) -> None:
        """Zeigt Belegungsdatum, Bearbeitungsbeginn und Kursabschluss."""
        if belegung is None:
            self.kurszeitraum_text.set(
                "Ausgewählter Kurs – Belegt: – · Beginn: – · Abschluss: –"
            )
            return

        if belegung.belegungsdatum is None:
            belegt_text = "unbekannt"
        else:
            belegt_text = belegung.belegungsdatum.strftime("%d.%m.%Y")

        if belegung.art == BelegungsArt.ANERKANNT:
            beginn_text = "entfällt"
        elif belegung.startdatum is None:
            beginn_text = "nicht erfasst"
        else:
            beginn_text = belegung.startdatum.strftime("%d.%m.%Y")

        abschlussdatum = belegung.abschlussdatum

        if belegung.art == BelegungsArt.ANERKANNT:
            abschluss_text = "unbekannt (Anerkennung)"
        elif abschlussdatum is not None:
            abschluss_text = abschlussdatum.strftime("%d.%m.%Y")
        elif belegung.bearbeitungsstatus == Bearbeitungsstatus.BESTANDEN:
            abschluss_text = "unbekannt"
        else:
            abschluss_text = "noch nicht abgeschlossen"

        self.kurszeitraum_text.set(
            f"Ausgewählter Kurs – Belegt: {belegt_text} · "
            f"Beginn: {beginn_text} · "
            f"Abschluss: {abschluss_text}"
        )

    def _versuchstabelle_aktualisieren(
        self,
        belegung: Belegung | None,
        eintrags_id: int | None = None,
    ) -> None:
        """Zeigt die Historie und stellt optional die Versuchsauswahl wieder her."""
        self._angezeigte_belegung = belegung
        self._pruefungsformauswahl_aktualisieren(belegung)
        self._kurszeitraum_anzeigen(belegung)

        # Bisherige Zuordnung und Historienzeilen leeren.
        self._versuche_nach_zeile.clear()

        for eintrag in self.versuchstabelle.get_children():
            self.versuchstabelle.delete(eintrag)

        if belegung is None:
            return

        statustexte = {
            Versuchstatus.ANGELEGT: "Angelegt",
            Versuchstatus.ABGEGEBEN: "Auf Note wartend",
            Versuchstatus.BESTANDEN: "Bestanden",
            Versuchstatus.NICHT_BESTANDEN: "Nicht bestanden",
            Versuchstatus.HINFAELLIG: "Hinfällig",
        }

        wiederherzustellende_zeile: str | None = None

        for versuch in belegung.pruefungsversuche:
            if versuch.abgabedatum is None:
                abgabe_text = "–"
            else:
                abgabe_text = versuch.abgabedatum.strftime("%d.%m.%Y")

            if versuch.note is None:
                note_text = "–"
            else:
                note_text = f"{versuch.note:.2f}".replace(".", ",")

            zeilen_id = self.versuchstabelle.insert(
                "",
                "end",
                values=(
                    versuch.eintrags_id,
                    versuch.versuchsnummer,
                    abgabe_text,
                    note_text,
                    statustexte[versuch.status],
                ),
            )
            self._versuche_nach_zeile[zeilen_id] = versuch.eintrags_id

            if versuch.eintrags_id == eintrags_id:
                wiederherzustellende_zeile = zeilen_id

        if wiederherzustellende_zeile is not None:
            self.versuchstabelle.selection_set(wiederherzustellende_zeile)
            self.versuchstabelle.focus(wiederherzustellende_zeile)
            self.versuchstabelle.see(wiederherzustellende_zeile)

    def aenderungsstatus_anzeigen(
        self,
        ungespeicherte_aenderungen: bool,
    ) -> None:
        """Zeigt den aktuellen Änderungsstatus an."""
        if ungespeicherte_aenderungen:
            self.aenderungsstatus_text.set(
                "Ungespeicherte Änderungen vorhanden"
            )
        else:
            self.aenderungsstatus_text.set(
                "Keine ungespeicherten Änderungen"
            )

    def meldung_anzeigen(self, meldung: str) -> None:
        """Öffnet einen Informationsdialog."""
        messagebox.showinfo(
            title="Studien-Dashboard",
            message=meldung,
            parent=self.fenster,
        )

    def bestaetigung_abfragen(self, meldung: str) -> bool:
        """Fragt eine ausdrückliche Zustimmung ab."""
        return messagebox.askyesno(
            title="Bestätigung",
            message=meldung,
            parent=self.fenster,
            default=messagebox.NO,
        )

    def _wahlmodulauswahl_aktualisieren(
        self,
        einschreibung: Einschreibung,
        schreibgeschuetzt: bool,
    ) -> None:
        """Zeigt noch nicht gewählte Wahlpflichtmodule an."""
        bisherige_auswahl = self.wahlmodul_text.get()
        self._wahlmodule.clear()

        # Noch nicht gewählte Wahlpflichtmodule sammeln.
        for semester in einschreibung.studienablaufplan.semester:
            for zuordnung in semester.modulzuordnungen:
                if zuordnung.art != ModulzuordnungsArt.WAHLPFLICHT:
                    continue

                bereits_gewaehlt = any(
                    modul is zuordnung.modul
                    for modul in einschreibung.gewaehlte_wahlmodule
                )
                if bereits_gewaehlt:
                    continue

                bereits_aufgenommen = any(
                    modul is zuordnung.modul
                    for modul in self._wahlmodule.values()
                )
                if bereits_aufgenommen:
                    continue

                nummer = len(self._wahlmodule) + 1
                anzeigetext = (
                    f"{nummer}: {zuordnung.wahlbereich.bezeichnung} – "
                    f"{zuordnung.modul.modulname} "
                    f"(Semester {semester.semester_nummer})"
                )
                self._wahlmodule[anzeigetext] = zuordnung.modul

        # Auswahlwerte und angezeigten Text aktualisieren.
        auswahlwerte = list(self._wahlmodule.keys())
        self.wahlmodulauswahl.configure(values=auswahlwerte)

        if bisherige_auswahl in self._wahlmodule:
            self.wahlmodul_text.set(bisherige_auswahl)
        elif auswahlwerte:
            self.wahlmodul_text.set(auswahlwerte[0])
        else:
            self.wahlmodul_text.set("")

        if auswahlwerte and not schreibgeschuetzt:
            self.wahlmodulauswahl.configure(state="readonly")
            self.wahlmodul_button.configure(state="normal")
        else:
            self.wahlmodulauswahl.configure(state="disabled")
            self.wahlmodul_button.configure(state="disabled")

    def _wahlmodul_waehlen(self) -> None:
        """Übergibt das ausgewählte Wahlmodul an die Steuerung."""
        if self.steuerung is None:
            return

        auswahltext = self.wahlmodul_text.get()
        modul = self._wahlmodule.get(auswahltext)
        if modul is None:
            self.meldung_anzeigen("Bitte wähle ein Wahlmodul aus.")
            return

        self.steuerung.wahlmodul_waehlen(modul)

    def _kursauswahl_aktualisieren(
        self,
        einschreibung: Einschreibung,
        schreibgeschuetzt: bool,
    ) -> None:
        """Zeigt die noch belegbaren Kurse des Studienablaufplans an."""
        # Bisherige Auswahl merken und Zuordnung leeren.
        bisherige_auswahl = self.neuer_kurs_text.get()
        self._belegbare_kurse.clear()

        belegte_codes = {
            belegung.kurs.kurscode
            for belegung in einschreibung.belegungen
        }
        aufgenommene_codes: set[str] = set()

        # Pflichtmodule und bereits gewählte Wahlmodule berücksichtigen.
        for semester in einschreibung.studienablaufplan.semester:
            for zuordnung in semester.modulzuordnungen:
                ist_pflicht = (
                    zuordnung.art == ModulzuordnungsArt.PFLICHT
                )
                ist_gewaehltes_wahlmodul = any(
                    modul is zuordnung.modul
                    for modul in einschreibung.gewaehlte_wahlmodule
                )

                if not (ist_pflicht or ist_gewaehltes_wahlmodul):
                    continue

                for kurs in zuordnung.modul.kurse:
                    if kurs.kurscode in belegte_codes:
                        continue
                    if kurs.kurscode in aufgenommene_codes:
                        continue

                    aufgenommene_codes.add(kurs.kurscode)
                    anzeigetext = f"{kurs.kurscode} – {kurs.kursname}"
                    self._belegbare_kurse[anzeigetext] = kurs

        # Auswahlwerte und angezeigten Text aktualisieren.
        auswahlwerte = list(self._belegbare_kurse.keys())
        self.kursauswahl.configure(values=auswahlwerte)

        if bisherige_auswahl in self._belegbare_kurse:
            self.neuer_kurs_text.set(bisherige_auswahl)
        elif auswahlwerte:
            self.neuer_kurs_text.set(auswahlwerte[0])
        else:
            self.neuer_kurs_text.set("")

        # Verfügbarkeit und Schreibschutz berücksichtigen.
        if auswahlwerte and not schreibgeschuetzt:
            self.kursauswahl.configure(state="readonly")
            self.belegen_button.configure(state="normal")
            self.anerkennung_button.configure(state="normal")
        else:
            self.kursauswahl.configure(state="disabled")
            self.belegen_button.configure(state="disabled")
            self.anerkennung_button.configure(state="disabled")

    def _belegungsdatum_abfragen(self) -> date | None:
        """Fragt das Belegungsdatum ab; bei Abbruch oder Fehler folgt None."""
        eingabe = simpledialog.askstring(
            title="Belegungsdatum",
            prompt="Belegungsdatum (TT.MM.JJJJ):",
            initialvalue=date.today().strftime("%d.%m.%Y"),
            parent=self.fenster,
        )

        if eingabe is None:
            return None

        try:
            return datetime.strptime(
                eingabe.strip(),
                "%d.%m.%Y",
            ).date()
        except ValueError:
            self.meldung_anzeigen(
                "Bitte gib ein gültiges Datum im Format TT.MM.JJJJ ein."
            )
            return None

    def _kurs_belegen(self) -> None:
        """Fragt das Belegungsdatum ab und veranlasst die Kursbelegung."""
        if self.steuerung is None:
            return

        auswahltext = self.neuer_kurs_text.get()
        kurs = self._belegbare_kurse.get(auswahltext)

        if kurs is None:
            self.meldung_anzeigen(
                "Bitte wähle einen belegbaren Kurs aus."
            )
            return

        belegungsdatum = self._belegungsdatum_abfragen()
        if belegungsdatum is None:
            return

        self.steuerung.kurs_belegen(
            kurs,
            belegungsdatum=belegungsdatum,
        )

    def _anerkennung_erfassen(self) -> None:
        """Erfasst eine Anerkennung mit optionaler Note und Belegungsdatum."""
        if self.steuerung is None:
            return

        auswahltext = self.neuer_kurs_text.get()
        kurs = self._belegbare_kurse.get(auswahltext)

        if kurs is None:
            self.meldung_anzeigen(
                "Bitte wähle einen belegbaren Kurs aus."
            )
            return

        eingabe = simpledialog.askstring(
            title="Anerkennung erfassen",
            prompt=(
                "Anerkennungsnote eingeben oder für eine "
                "Anerkennung ohne Note leer lassen:"
            ),
            parent=self.fenster,
        )
        if eingabe is None:
            return

        eingabe = eingabe.strip()

        if not eingabe:
            anerkennungsnote = None
        else:
            try:
                anerkennungsnote = float(eingabe.replace(",", "."))
            except ValueError:
                self.meldung_anzeigen(
                    "Bitte eine Zahl eingeben oder leer lassen."
                )
                return

        belegungsdatum = self._belegungsdatum_abfragen()
        if belegungsdatum is None:
            return

        self.steuerung.kurs_belegen(
            kurs,
            art=BelegungsArt.ANERKANNT,
            anerkennungsnote=anerkennungsnote,
            belegungsdatum=belegungsdatum,
        )

    def _ausgewaehlte_belegung(self) -> Belegung | None:
        """Ermittelt die ausgewählte Belegung oder zeigt einen Hinweis."""
        auswahl = self.kurstabelle.selection()
        if not auswahl:
            self.meldung_anzeigen("Bitte wähle zuerst einen Kurs aus.")
            return None

        belegung = self._belegungen_nach_zeile.get(auswahl[0])
        if belegung is None:
            self.meldung_anzeigen("Bitte wähle den Kurs erneut aus.")
            return None

        return belegung

    def _pruefungsleistung_waehlen(self) -> None:
        """Übergibt die ausgewählte Prüfungsoption an die Steuerung."""
        if self.steuerung is None:
            return

        belegung = self._ausgewaehlte_belegung()
        if belegung is None:
            return

        auswahltext = self.pruefungsform_text.get()
        pruefungsleistung = self._pruefungsoptionen.get(auswahltext)

        if pruefungsleistung is None:
            self.meldung_anzeigen(
                "Bitte wähle eine angebotene Prüfungsform aus."
            )
            return

        self.steuerung.pruefungsleistung_waehlen(
            belegung,
            pruefungsleistung,
        )

    def _bearbeitung_starten(self) -> None:
        """Fragt den tatsächlichen Bearbeitungsbeginn ab."""
        if self.steuerung is None:
            return

        belegung = self._ausgewaehlte_belegung()
        if belegung is None:
            return

        eingabe = simpledialog.askstring(
            title="Bearbeitungsbeginn",
            prompt="Tatsächlicher Bearbeitungsbeginn (TT.MM.JJJJ):",
            initialvalue=date.today().strftime("%d.%m.%Y"),
            parent=self.fenster,
        )
        if eingabe is None:
            return

        try:
            startdatum = datetime.strptime(
                eingabe.strip(),
                "%d.%m.%Y",
            ).date()
        except ValueError:
            self.meldung_anzeigen(
                "Bitte gib ein gültiges Datum im Format TT.MM.JJJJ ein."
            )
            return

        self.steuerung.bearbeitung_starten(
            belegung,
            startdatum=startdatum,
        )

    def _pruefungsversuch_anlegen(self) -> None:
        """Legt einen Prüfungsversuch an."""
        if self.steuerung is None:
            return

        belegung = self._ausgewaehlte_belegung()
        if belegung is None:
            return

        self.steuerung.pruefungsversuch_anlegen(belegung)

    def _ausgewaehlter_versuch(self) -> tuple[Belegung, int] | None:
        """Ermittelt die Belegung und die Eintrags-ID des gewählten Versuchs."""
        belegung = self._ausgewaehlte_belegung()
        if belegung is None:
            return None

        auswahl = self.versuchstabelle.selection()
        if not auswahl:
            self.meldung_anzeigen(
                "Bitte wähle zuerst einen Prüfungsversuch aus."
            )
            return None

        eintrags_id = self._versuche_nach_zeile.get(auswahl[0])
        if eintrags_id is None:
            self.meldung_anzeigen(
                "Bitte wähle den Prüfungsversuch erneut aus."
            )
            return None

        return belegung, eintrags_id

    def _abgabe_erfassen(self) -> None:
        """Fragt das Abgabedatum ab und übergibt es an die Steuerung."""
        if self.steuerung is None:
            return

        auswahl = self._ausgewaehlter_versuch()
        if auswahl is None:
            return

        belegung, eintrags_id = auswahl

        eingabe = simpledialog.askstring(
            title="Abgabe erfassen",
            prompt="Abgabedatum (TT.MM.JJJJ):",
            initialvalue=date.today().strftime("%d.%m.%Y"),
            parent=self.fenster,
        )
        if eingabe is None:
            return

        try:
            abgabedatum = datetime.strptime(
                eingabe.strip(),
                "%d.%m.%Y",
            ).date()
        except ValueError:
            self.meldung_anzeigen(
                "Bitte gib ein gültiges Datum im Format TT.MM.JJJJ ein."
            )
            return

        self.steuerung.abgabe_erfassen(
            belegung,
            eintrags_id,
            abgabedatum,
        )

    def _note_erfassen(self) -> None:
        """Fragt eine Note ab und übergibt sie an die Steuerung."""
        if self.steuerung is None:
            return

        auswahl = self._ausgewaehlter_versuch()
        if auswahl is None:
            return

        belegung, eintrags_id = auswahl

        eingabe = simpledialog.askstring(
            title="Note erfassen",
            prompt="Note eingeben, zum Beispiel 2,3:",
            parent=self.fenster,
        )
        if eingabe is None:
            return

        try:
            note = float(eingabe.strip().replace(",", "."))
        except ValueError:
            self.meldung_anzeigen(
                "Bitte gib eine Zahl ein, zum Beispiel 2,3."
            )
            return

        self.steuerung.note_erfassen(
            belegung,
            eintrags_id,
            note,
        )

    def _note_korrigieren(self) -> None:
        """Fragt eine korrigierte Note ab und übergibt sie an die Steuerung."""
        if self.steuerung is None:
            return

        auswahl = self._ausgewaehlter_versuch()
        if auswahl is None:
            return

        belegung, eintrags_id = auswahl

        eingabe = simpledialog.askstring(
            title="Note korrigieren",
            prompt="Neue Note eingeben, zum Beispiel 2,3:",
            parent=self.fenster,
        )
        if eingabe is None:
            return

        try:
            neue_note = float(eingabe.strip().replace(",", "."))
        except ValueError:
            self.meldung_anzeigen(
                "Bitte gib eine Zahl ein, zum Beispiel 2,3."
            )
            return

        self.steuerung.note_korrigieren(
            belegung,
            eintrags_id,
            neue_note,
        )

    def _beenden_anfragen(self) -> None:
        """Schließt das Fenster, sofern die Steuerung das Beenden erlaubt."""
        if self.steuerung is None:
            self.fenster.destroy()
            return

        if self.steuerung.beenden_erlaubt():
            self.fenster.destroy()

    def _einschreibung_speichern(self) -> None:
        """Speichert direkt oder fragt beim ersten Speichern nach einem Namen."""
        if self.steuerung is None:
            return

        if self.steuerung.aktueller_dateiname is None:
            self._einschreibung_speichern_unter()
            return

        self.steuerung.aktuelle_einschreibung_speichern()
        self._dateiliste_aktualisieren()

    def _einschreibung_speichern_unter(self) -> None:
        """Fragt einen Dateinamen ab und veranlasst das Speichern."""
        if self.steuerung is None:
            return

        dateiname = simpledialog.askstring(
            title="Speichern unter",
            prompt="Dateiname mit der Endung .json:",
            parent=self.fenster,
        )
        if dateiname is None:
            return

        dateiname = dateiname.strip()
        if not dateiname:
            self.meldung_anzeigen("Bitte gib einen Dateinamen ein.")
            return

        dateien = self.steuerung.einschreibungen_auflisten()
        datei_vorhanden = any(
            vorhanden.casefold() == dateiname.casefold()
            for vorhanden in dateien
        )

        if datei_vorhanden:
            bestaetigt = self.bestaetigung_abfragen(
                f"Eine Datei mit dem Namen '{dateiname}' existiert bereits "
                "(gegebenenfalls mit anderer Groß-/Kleinschreibung). "
                "Möchtest du sie überschreiben?"
            )
            if not bestaetigt:
                return

        if self.steuerung.einschreibung_speichern(dateiname):
            self.dateiname_text.set(dateiname)
            self._dateiliste_aktualisieren()

class Application:
    """Erstellt und verbindet die Bestandteile der Dashboard-Anwendung."""

    def __init__(self) -> None:
        self.fenster = tk.Tk()
        self.ansicht = TkDashboardAnsicht(self.fenster)

        speicherordner = Path(__file__).resolve().parent / "daten"
        self.speicher = JsonSpeicher(speicherordner)

        self.steuerung = DashboardSteuerung(
            self.ansicht,
            self.speicher,
        )
        self.ansicht.steuerung_verbinden(self.steuerung)

    def starten(self) -> None:
        """Startet die Ereignisschleife der Anwendung."""
        self.fenster.mainloop()


def main() -> None:
    """Erstellt und startet die Dashboard-Anwendung."""
    anwendung = Application()
    anwendung.starten()


if __name__ == "__main__":
    main()