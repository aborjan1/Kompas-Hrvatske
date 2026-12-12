"""proracuni.py na maloj tablici u obliku citaci.lokalni_proracuni (bez data/raw)."""

import pandas as pd
import pytest

from pipeline import citaci, proracuni
from pipeline.zupanije import ZUPANIJE

GODINE = ["2023", "2024", "2025"]
STAVKE = ["6", "7", "3", "4", "63", "6134", "642", *proracuni.FUNKCIJE]


def _iznosi(osnova: float, godina: str) -> dict:
    g = int(godina) - 2022  # 1, 2, 3
    return {
        "6": 100 * osnova * g,
        "7": 10 * osnova,
        "3": 80 * osnova * g,
        "4": 20 * osnova * g,
        "63": 30 * osnova,
        "6134": 5 * osnova,
        "642": 2 * osnova,
        **{f: osnova for f in proracuni.FUNKCIJE},
    }


def _redovi(razina, zupanija, naziv, kljuc, osnova):
    return [
        {
            "razina": razina,
            "zupanija": zupanija,
            "naziv": naziv,
            "kljuc": kljuc,
            "godina": godina,
            "stavka": stavka,
            "iznos": iznos,
        }
        for godina in GODINE
        for stavka, iznos in _iznosi(osnova, godina).items()
    ]


def _tablica():
    """Svaka županija ima vlastiti proračun (osnova 1); Varaždinska i 01 imaju i dva grada."""
    redovi = []
    for z in ZUPANIJE:
        redovi += _redovi("zupanija", z, f"ŽUPANIJA {z}", f"ZUPANIJA {z}", 1.0)
    redovi += _redovi("jls", "05", "GRAD VARAŽDIN", "VARAŽDIN", 2.0)
    redovi += _redovi("jls", "05", "OPĆINA SRAČINEC", "SRAČINEC", 0.5)
    redovi += _redovi("jls", "01", "GRAD SAMOBOR", "SAMOBOR", 1.5)
    # zbirni listovi Ministarstva: točni za 05 i državu, krivi za 01 (stavka 6)
    redovi += _redovi("zupanija_ukupno", "05", "SVEUKUPNO", "", 3.5)
    zbirni_01 = _redovi("zupanija_ukupno", "01", "SVEUKUPNO", "", 2.5)
    for r in zbirni_01:
        if r["stavka"] == "6" and r["godina"] == "2025":
            r["iznos"] *= 2
    redovi += zbirni_01
    redovi += _redovi("drzava", "HR", "SVEUKUPNO", "", 21 + 4.0)
    return pd.DataFrame(redovi)


JLS = pd.DataFrame(
    {
        "sifra": ["05000", "05001", "01000"],
        "zupanija": ["05", "05", "01"],
        "kljuc": ["VARAŽDIN", "SRAČINEC", "SAMOBOR"],
    }
)


@pytest.fixture
def rezultat(monkeypatch):
    monkeypatch.setattr(citaci, "lokalni_proracuni", lambda: (_tablica(), "2025"))
    return proracuni.ucitaj(JLS)


def test_pokazatelji_zadnje_godine_i_prosjek_ulaganja(rezultat):
    assert rezultat["godina"] == "2025" and rezultat["broj_jls"] == 3
    assert rezultat["ulaganja_godine"] == (2023, 2025)
    vz = rezultat["jls"].loc["05000"]
    assert vz["lokalni_prihodi"] == 100 * 2 * 3 + 10 * 2
    assert vz["lokalni_rashodi"] == 80 * 2 * 3 + 20 * 2 * 3
    assert vz["lokalna_ulaganja"] == pytest.approx(20 * 2 * (1 + 2 + 3) / 3)
    assert vz["udio_pomoci_u_prihodima"] == pytest.approx(30 * 2 / (620) * 100)
    # Varaždinska = vlastiti proračun (1) + Varaždin (2) + Sračinec (0,5)
    assert rezultat["zupanije"].loc["05", "porez_na_promet_nekretnina"] == 5 * 3.5
    assert rezultat["drzava"]["prihodi_od_imovine"] == 2 * 25


def test_provjeri_javlja_samo_odstupanja(rezultat):
    upozorenja = proracuni.provjeri(rezultat)
    assert len(upozorenja) == 1 and upozorenja[0].startswith("01 6:")


def test_json_nizovi(rezultat):
    j = proracuni.json_nizovi(rezultat)
    assert j["godine"] == [2023, 2024, 2025]
    assert set(j["podrucja"]) == {"HR", *ZUPANIJE, "05000", "05001", "01000"}
    vz = j["podrucja"]["05000"]
    assert vz["ulaganja"] == [40, 80, 120] and vz["funkcije"]["01"] == 2
    assert len(j["funkcije"]) == 10


def test_nespojeni_grad_zaustavlja(monkeypatch):
    monkeypatch.setattr(citaci, "lokalni_proracuni", lambda: (_tablica(), "2025"))
    with pytest.raises(ValueError, match="nespojeni"):
        proracuni.ucitaj(JLS[JLS.sifra != "01000"])


def test_grad_bez_svih_godina_ulaganja(monkeypatch):
    t = _tablica()
    t = t[~((t.kljuc == "SAMOBOR") & (t.godina == "2023"))]
    monkeypatch.setattr(citaci, "lokalni_proracuni", lambda: (t, "2025"))
    with pytest.raises(ValueError, match="bez svih godina"):
        proracuni.ucitaj(JLS)
