"""Zajedničko za sve testove: testovi ne idu na mrežu.

Svaki pokušaj HTTP zahtjeva preko requests baca grešku, pa test koji bi slučajno preuzimao
podatke odmah padne umjesto da ovisi o vanjskom poslužitelju. Testovi koji trebaju odgovor
poslužitelja koriste lažnu sesiju (vidi test_download.py).
"""

import pytest
import requests


@pytest.fixture(autouse=True)
def bez_mreze(monkeypatch):
    def zabranjeno(self, method, url, *args, **kwargs):
        raise RuntimeError(f"Testovi ne smiju ići na mrežu: {method} {url}")

    monkeypatch.setattr(requests.Session, "request", zabranjeno)
