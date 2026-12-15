"""uskladi_po_zupanijama bez upozorenja pandasa kad se u županiji ništa ne spoji."""

import warnings

import pandas as pd

from pipeline import build


def test_uskladi_po_zupanijama_bez_spojenih_u_zupaniji():
    izvor = pd.DataFrame({"kljuc": ["nepoznato", "zagreb"], "zupanija": ["01", "21"]})
    cilj = pd.DataFrame({"kljuc": ["samobor", "zagreb"], "zupanija": ["01", "21"]})
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # Pandas4Warning bi ovdje bio greška
        novi = build.uskladi_po_zupanijama(izvor, cilj)
    assert list(novi) == ["nepoznato", "zagreb"]
