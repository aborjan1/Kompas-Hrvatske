"""Mjesečno osvježavanje (#144): download.py --osim i Rijeka bez preuzetih datoteka."""

import json
import sys

import pytest

from pipeline import download, gradovi

RIJEKA = ",".join(gradovi.RIJEKA_IZVORI)


def pokreni_download(monkeypatch, *argumenti):
    monkeypatch.setattr(sys, "argv", ["download.py", *argumenti])
    return download.main()


def test_osim_izostavlja_skupove(monkeypatch, capsys):
    assert pokreni_download(monkeypatch, "--popis") == 0
    svi = capsys.readouterr().out

    assert pokreni_download(monkeypatch, "--popis", "--osim", RIJEKA) == 0
    bez_rijeke = capsys.readouterr().out

    for sid in gradovi.RIJEKA_IZVORI:
        assert f" {sid} " in svi
        assert f" {sid} " not in bez_rijeke
    n_svi = int(svi.strip().splitlines()[-1].split()[0])
    n_bez = int(bez_rijeke.strip().splitlines()[-1].split()[0])
    assert n_bez == n_svi - len(gradovi.RIJEKA_IZVORI)


def test_osim_nepoznati_id(monkeypatch, capsys):
    assert pokreni_download(monkeypatch, "--popis", "--osim", "nema-ga") == 2
    assert "Nepoznati id u --osim: nema-ga" in capsys.readouterr().out


def test_rijeka_nedostaje(tmp_path, monkeypatch):
    monkeypatch.setattr(gradovi, "RAW", tmp_path)
    assert gradovi.rijeka_nedostaje() == list(gradovi.RIJEKA_IZVORI)

    # samo opis s Portala, bez ijedne datoteke: kao da preuzimanje nije uspjelo
    (tmp_path / "ri-proracun").mkdir()
    (tmp_path / "ri-proracun" / "_metadata.json").write_text("{}", encoding="utf-8")
    assert "ri-proracun" in gradovi.rijeka_nedostaje()

    for sid in gradovi.RIJEKA_IZVORI:
        (tmp_path / sid).mkdir(exist_ok=True)
        (tmp_path / sid / "podaci.csv").write_text("a\n1\n", encoding="utf-8")
    assert gradovi.rijeka_nedostaje() == []


def test_postojeca_rijeka_iz_repozitorija():
    rijeka = gradovi.postojeca_rijeka()
    assert rijeka["sifra"] == gradovi.RIJEKA
    assert rijeka["tablice"]


def test_postojeca_rijeka_bez_datoteka(tmp_path, monkeypatch):
    monkeypatch.setattr(gradovi, "CILJ", tmp_path)
    with pytest.raises(SystemExit):
        gradovi.postojeca_rijeka()  # nema ni meta.json

    meta = {"gradovi": {"rijeka": {"sifra": gradovi.RIJEKA, "tablice": ["proracun.json"]}}}
    (tmp_path / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(SystemExit, match="download.py --samo ri-proracun"):
        gradovi.postojeca_rijeka()

    (tmp_path / "rijeka").mkdir()
    (tmp_path / "rijeka" / "proracun.json").write_text("{}", encoding="utf-8")
    assert gradovi.postojeca_rijeka()["sifra"] == gradovi.RIJEKA


def test_gradi_rijeku_sve_ili_nista(tmp_path, monkeypatch):
    monkeypatch.setattr(gradovi, "RAW", tmp_path)
    assert gradovi.gradi_rijeku() is False  # nema nijednog izvora: zadrži staru Rijeku

    (tmp_path / "ri-proracun").mkdir()
    (tmp_path / "ri-proracun" / "proracun.xlsx").write_bytes(b"x")
    with pytest.raises(SystemExit, match="ri-prostori-zakup,ri-eu-projekti"):
        gradovi.gradi_rijeku()  # samo dio: stani, ne bacaj svježi proračun

    for sid in gradovi.RIJEKA_IZVORI:
        (tmp_path / sid).mkdir(exist_ok=True)
        (tmp_path / sid / "podaci.csv").write_text("a\n1\n", encoding="utf-8")
    assert gradovi.gradi_rijeku() is True


def test_sources_csv_s_lf_krajevima_redaka(tmp_path, monkeypatch):
    izvori = tmp_path / "sources.csv"
    monkeypatch.setattr(download, "SOURCES", izvori)
    assert download.spremi_izvore(["id", "naziv"], [{"id": "a", "naziv": "b"}])
    assert izvori.read_bytes() == b"id,naziv\na,b\n"
