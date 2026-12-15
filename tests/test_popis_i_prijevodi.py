"""popis_izvora.py i prijevodi.izracunaj na stvarnim datotekama iz repozitorija:
izlaz mora biti isti kao docs/izvori-podataka.md i web/public/data/en.json."""

import json
from pathlib import Path

import pytest

from pipeline import popis_izvora, prijevodi

KORIJEN = Path(__file__).resolve().parent.parent
PODACI = KORIJEN / "web" / "public" / "data"


def test_popis_izvora_isti_kao_u_docs(tmp_path, monkeypatch):
    izlaz = tmp_path / "docs" / "izvori.md"
    izlaz.parent.mkdir()
    monkeypatch.setattr(popis_izvora, "IZLAZ", izlaz)
    monkeypatch.setattr(popis_izvora, "KORIJEN", tmp_path)  # samo za ispis putanje
    popis_izvora.main()
    assert izlaz.read_text("utf-8") == (KORIJEN / "docs" / "izvori-podataka.md").read_text(
        "utf-8"
    ), "docs/izvori-podataka.md nije osvježen: python pipeline/popis_izvora.py"


def test_dozvola_i_stranica():
    assert popis_izvora.dozvola({"licenca": "Otvorena dozvola (OD)"}).startswith("[Otvorena")
    assert "CC BY 4.0" in popis_izvora.dozvola({"licenca": "Creative Commons Imenovanje 4.0"})
    assert popis_izvora.dozvola({}) == "nije navedena"
    assert popis_izvora.stranica({"slug": "skup"}).endswith("/dataset/skup")
    assert popis_izvora.stranica({"slug": "", "poveznica": "https://x.hr"}) == "https://x.hr"


def ucitaj(ime):
    return json.loads((PODACI / ime).read_text("utf-8"))


@pytest.mark.skipif(not (PODACI / "en.json").exists(), reason="nema web/public/data")
def test_prijevodi_izracunaj_daje_en_json():
    meta = ucitaj("meta.json")
    en = prijevodi.izracunaj(
        meta, ucitaj("nizovi.json"), ucitaj("proracuni.json"), ucitaj("eu-pozivi.json"),
        ucitaj("nabava.json"),
    )  # fmt: skip
    prijevodi.provjeri(en, meta)
    spremljeno = {k: v for k, v in ucitaj("en.json").items() if k != "generirano"}
    assert en == spremljeno, "en.json nije osvježen: python pipeline/build.py"


def test_prijevodi_zaustave_build_bez_prijevoda():
    meta = ucitaj("meta.json")
    meta["pokazatelji"]["novi_pokazatelj"] = {"naziv": "Novi", "tema": "ljudi"}
    with pytest.raises(SystemExit, match="novi_pokazatelj"):
        prijevodi.izracunaj(
            meta, ucitaj("nizovi.json"), ucitaj("proracuni.json"), ucitaj("eu-pozivi.json"),
            ucitaj("nabava.json"),
        )  # fmt: skip
