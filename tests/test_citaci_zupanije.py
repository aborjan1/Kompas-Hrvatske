"""Čitači DZS-a i Porezne uprave po županijama, na malim listovima u obliku izvora
(citaci.excel i citaci.nadji su podmetnuti, pa ne treba data/raw)."""

import pandas as pd
import pytest

from pipeline import citaci
from pipeline.zupanije import ZUPANIJE

NAZIVI = [n for n, _ in ZUPANIJE.values()]


@pytest.fixture
def list_(monkeypatch):
    """Podmetne list koji vraća citaci.excel (po imenu lista ili 0)."""

    def _podmetni(listovi: dict):
        monkeypatch.setattr(citaci, "nadji", lambda *a, **k: "izvor.xlsx")
        monkeypatch.setattr(citaci, "excel", lambda put, ime=0: pd.DataFrame(listovi[ime]))

    return _podmetni


def test_tablica_zupanija_preskace_naslov_i_staje_iza_zupanija():
    t = pd.DataFrame(
        [["Naslov", ""], ["Republika Hrvatska", "100"]]
        + [[n, str(i)] for i, n in enumerate(NAZIVI, 1)]
        + [["Izvor: DZS", ""], ["Zagrebačka", "999"]]
    )
    df = citaci._tablica_zupanija(t, 0, {"x": 1})
    assert len(df) == 22 and df.iloc[0].to_dict() == {"zupanija": "HR", "x": 100.0}
    assert df.set_index("zupanija").loc["21", "x"] == 21
    with pytest.raises(ValueError, match="Očekivano 22"):
        citaci._tablica_zupanija(t.iloc[:10], 0, {"x": 1})


def _dzs_list(zaglavlje: list[str], vrijednosti, ukupno_stupac=None):
    redovi = [["Tablica 9.4.x"] + [""] * (len(zaglavlje) - 1), zaglavlje]
    for i, naziv in enumerate(["Republika Hrvatska", *NAZIVI]):
        red = [naziv] + [str(v(i)) for v in vrijednosti]
        if ukupno_stupac is not None:
            red[ukupno_stupac] = "Ukupno"
        redovi.append(red)
    return redovi


def test_place_zaposleni_i_nezaposlenost(list_):
    list_(
        {
            "9.4.9. NKD 2025.": _dzs_list(
                ["Županija", "", "Spol", "Ø 2024.", "Ø 2025."],
                [lambda i: "", lambda i: "", lambda i: 1000 + i, lambda i: 1100 + i],
                ukupno_stupac=2,
            ),
            "9.4.8.": _dzs_list(
                ["Županija", "2023. 31.3.", "2024. 31.3.", "2025. 31.3."],
                [lambda i: 10 * i, lambda i: 20 * i, lambda i: 30 * i],
            ),
            "9.4.14.": _dzs_list(
                ["Županija", "Ø 2024. ukupno", "Ø 2025. ukupno", "IX. 2026. ukupno"],
                [lambda i: 5.0, lambda i: 4.5, lambda i: i / 10],
            ),
        }
    )
    place, god = citaci.place_zupanije()
    assert god == "2025" and place.iloc[0]["prosjecna_neto_placa"] == 1100
    zap, god = citaci.zaposleni_zupanije()
    assert god == "2024" and zap.set_index("zupanija").loc["01", "zaposleni"] == 20
    nez, razdoblje = citaci.nezaposlenost_zupanije()
    assert (
        razdoblje == "IX. 2026."
        and nez.set_index("zupanija").loc["21", "stopa_nezaposlenosti"] == 2.1
    )
    po_god = citaci.nezaposlenost_po_godinama()
    assert list(po_god.columns) == ["2024", "2025"] and po_god.loc["HR", "2025"] == 4.5


def test_place_bez_godisnjeg_prosjeka(list_):
    list_({"9.4.9. NKD 2025.": _dzs_list(["Županija", "X"], [lambda i: 1])})
    with pytest.raises(ValueError, match="Ø godina"):
        citaci.place_zupanije()


def test_kupoprodaje_zadnja_cijela_godina(list_):
    redovi = [
        ["Pregled kupoprodaja", "", "", ""],
        ["NAZIV ŽUPANIJE", "2024.", "2025.", "2026. stanje"],
    ]
    redovi += [[n.upper(), "10", str(100 + i), "5"] for i, n in enumerate(NAZIVI, 1)]
    redovi += [["UKUPNO", "210", "2331", "105"], ["Napomena", "", "", ""]]
    list_({0: redovi})
    df, god = citaci.kupoprodaje_zupanije()
    assert god == "2025" and len(df) == 22
    assert df.set_index("zupanija").loc["HR", "kupoprodaje_nekretnina"] == 2331
    list_({0: redovi[:-3]})
    with pytest.raises(ValueError, match="22 retka"):
        citaci.kupoprodaje_zupanije()


def test_popis_povrsina(list_):
    redovi = [["Tablica 1.", "", ""], ["Republika Hrvatska", "x", "56594"]]
    redovi += [[n, "x", "1000"] for n in NAZIVI]
    list_({"1.": redovi})
    df = citaci.popis_povrsina()
    assert df.iloc[0].to_dict() == {"zupanija": "HR", "povrsina_km2": 56594.0}
    assert len(df) == 22 and set(df.zupanija) == {"HR", *ZUPANIJE}
