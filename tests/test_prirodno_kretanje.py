"""Čitač prirodnog kretanja (citaci.prirodno_kretanje) na maloj tablici u obliku lista T3
DZS-ova priopćenja. Ne treba data/raw ni mrežu."""

import pandas as pd
import pytest

from pipeline import citaci

ZAGLAVLJE = [
    ["", "", "", "", "", "", "", "", "", ""],
    ["3. PRIRODNO KRETANJE STANOVNIŠTVA U 2025.", "", "", "", "", "", "", "", "", ""],
    ["", "", "", "", "", "", "", "", "", ""],
    [
        "Županija",
        " Živorođeni ",
        "Mrtvorođeni ",
        "Umrli   ",
        "Umrla dojenčad",
        "",
        "Prirodni prirast",
        "Brakovi",
        "",
        "Vitalni indeks (živorođeni na 100 umrlih)",
    ],
    ["", "", "", "", "ukupno   ", " 0 – 6 dana ", "", "sklopljeni", "razvedeni", ""],
]


def red(naziv, ziv="", umrli="", prirast=""):
    return [naziv, ziv, "-", umrli, "-", "-", prirast, "", "", ""]


def tablica(redovi):
    return pd.DataFrame(ZAGLAVLJE + redovi)


@pytest.fixture
def podmetni(monkeypatch):
    def _podmetni(t):
        monkeypatch.setattr(citaci, "nadji", lambda *a, **k: "T3.xlsx")
        monkeypatch.setattr(citaci, "excel", lambda *a, **k: t)

    return _podmetni


def _sve_zupanije():
    """Županije 01–20 s jednim gradom; Varaždinska ima grad Varaždin (zamka za nazive)."""
    nazivi = {
        "01": "Zagrebačka",
        "02": "Krapinsko-zagorska",
        "03": "Sisačko-moslavačka",
        "04": "Karlovačka",
        "05": "Varaždinska",
        "06": "Koprivničko-križevačka",
        "07": "Bjelovarsko-bilogorska",
        "08": "Primorsko-goranska",
        "09": "Ličko-senjska",
        "10": "Virovitičko-podravska",
        "11": "Požeško-slavonska",
        "12": "Brodsko-posavska",
        "13": "Zadarska",
        "14": "Osječko-baranjska",
        "15": "Šibensko-kninska",
        "16": "Vukovarsko-srijemska",
        "17": "Splitsko-dalmatinska",
        "18": "Istarska",
        "19": "Dubrovačko-neretvanska",
        "20": "Međimurska",
    }
    redovi = []
    for sifra, naziv in nazivi.items():
        grad = "Varaždin" if sifra == "05" else f"Grad {sifra}"
        redovi += [
            red(naziv, "12", "20", "-8"),
            red("Gradovi"),
            red(grad, "10", "15", "-5"),
            red("Općine"),
            red(f"Općina {sifra}", "2", "5", "-3"),
        ]
    return redovi


def test_cita_drzavu_zupanije_i_gradove(podmetni):
    podmetni(
        tablica(
            [red("Republika Hrvatska", "300", "500", "-200")]
            + _sve_zupanije()
            + [red("Grad Zagreb", "60", "100", "-40")]
        )
    )
    df, godina = citaci.prirodno_kretanje()
    assert godina == "2025"
    assert df.razina.value_counts().to_dict() == {"jls": 41, "zupanija": 21, "drzava": 1}
    vz = df[df.naziv == "Varaždin"].iloc[0]
    assert (vz.razina, vz.zupanija, vz.prirodni_prirast) == ("jls", "05", -5)
    zg = df[(df.zupanija == "21")]
    assert set(zg.razina) == {"zupanija", "jls"} and set(zg.kljuc) == {"ZAGREB"}
    assert df[df.naziv == "Općina 05"].iloc[0].zivorodeni == 2


def test_crtica_je_nula(podmetni):
    redovi = _sve_zupanije()
    redovi[2] = red("Grad 01", "-", "5", "-5")  # nitko rođen
    redovi[0] = red("Zagrebačka", "2", "10", "-8")
    podmetni(
        tablica(
            [red("Republika Hrvatska", "0", "0", "0")]
            + redovi
            + [red("Grad Zagreb", "1", "1", "-")]
        )
    )
    df, _ = citaci.prirodno_kretanje()
    assert df[df.naziv == "Grad 01"].iloc[0].zivorodeni == 0
    assert df[df.naziv == "Grad Zagreb"].iloc[0].prirodni_prirast == 0


def test_zbroj_gradova_mora_biti_zupanija(podmetni):
    redovi = _sve_zupanije()
    redovi[0] = red("Zagrebačka", "12", "21", "-9")  # županija ≠ grad + općina
    podmetni(tablica([red("Republika Hrvatska", "0", "0", "0")] + redovi))
    with pytest.raises(ValueError, match="zbroj gradova i općina"):
        citaci.prirodno_kretanje()


def test_promijenjeni_stupci(podmetni):
    t = tablica([red("Republika Hrvatska", "1", "1", "0")])
    t.iloc[3, 6] = "Brakovi"
    podmetni(t)
    with pytest.raises(ValueError, match="stupci"):
        citaci.prirodno_kretanje()
