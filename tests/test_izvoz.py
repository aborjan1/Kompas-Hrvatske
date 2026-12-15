"""izvoz.py: zapis područja, rangovi, slična područja i spremanje JSON-a (u tmp_path)."""

import json
import math

from pipeline import izvoz


def test_zapis_podrucja_cisti_vrijednosti_i_racuna_po_stanovniku():
    z = izvoz.zapis_podrucja(
        "05",
        "Varaždinska",
        "zupanija",
        None,
        {"stanovnistvo": 160000.0, "neto_dohodak": 1_600_000_000.0, "prosjecna_starost": math.nan},
    )
    assert z["pokazatelji"] == {
        "stanovnistvo": 160000,
        "neto_dohodak": 1600000000,
        "prosjecna_starost": None,
    }
    assert z["po_stanovniku"]["neto_dohodak"] == 10000
    assert "stanovnistvo" not in z["po_stanovniku"]  # nema po_stanovniku
    assert (z["rang"], z["slicni"], z["nadredeno"]) == ({}, [], None)


def test_cisto():
    assert izvoz._cisto(None) is None
    assert izvoz._cisto(float("nan")) is None
    assert izvoz._cisto(3.0) == 3 and isinstance(izvoz._cisto(3.0), int)
    assert izvoz._cisto(2.3456) == 2.35
    assert izvoz._cisto("tekst") == "tekst"


def _podrucja():
    vr = {"A": (100, 5.0), "B": (300, None), "C": (200, 9.0)}
    return {
        s: izvoz.zapis_podrucja(
            s, s, "jls", "01", {"stanovnistvo": st, "neto_dohodak": d and d * st}
        )
        for s, (st, d) in vr.items()
    }


def test_dodaj_rang_preskace_podrucja_bez_podatka():
    p = _podrucja()
    izvoz.dodaj_rang(p)
    assert [p[s]["rang"]["stanovnistvo"] for s in "ABC"] == [3, 1, 2]
    assert [p[s]["rang"]["neto_dohodak"] for s in "ABC"] == [2, None, 1]
    assert p["C"]["rang"]["neto_dohodak_po_stanovniku"] == 1
    izvoz.dodaj_rang({})  # prazno ne pada


def test_dodaj_slicne_po_broju_stanovnika():
    p = _podrucja()
    izvoz.dodaj_slicne(p, koliko=1)
    assert p["A"]["slicni"] == ["C"] and p["B"]["slicni"] == ["C"]


def test_spremi_json(tmp_path, monkeypatch):
    monkeypatch.setattr(izvoz, "IZLAZ", tmp_path / "web" / "public" / "data")
    monkeypatch.setattr(izvoz, "KORIJEN", tmp_path)
    put = izvoz.spremi_json("pod/mapa.json", {"naziv": "Čakovec"}, uvlaka=None)
    assert json.loads(put.read_text("utf-8")) == {"naziv": "Čakovec"}
    assert "Čakovec" in put.read_text("utf-8")  # bez \\u escapea
