"""O programa que baixa dados, com a internet trocada por uma fonte de mentira."""

import importlib.util
import io
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

spec = importlib.util.spec_from_file_location("baixar", Path(__file__).resolve().parent.parent / "dados" / "baixar.py")
baixar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baixar)
DIA = 86_400_000


def fonte(pedidos):
    def ler(url, timeout):
        q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        pedidos.append(q)
        t, fim = int(q["startTime"]), int(q["endTime"])
        dias = range(t, min(fim, t + (int(q["limit"]) - 1) * DIA) + 1, DIA)
        return io.BytesIO(json.dumps([[d, "10", "12", "9", "11", "5", 0] for d in dias]).encode())

    return ler


def test_junta_as_paginas_sem_repetir(monkeypatch):
    monkeypatch.setattr(baixar.time, "sleep", lambda s: None)
    pedidos = []
    linhas = baixar.buscar("X", "2021-01-01", "2025-12-31", fonte(pedidos))
    assert len(pedidos) == 2
    assert linhas[0] == ["2021-01-01", 10, 12, 9, 11, 5] and linhas[-1][0] == "2025-12-31"
    baixar.conferir_dias(linhas, "2021-01-01", "2025-12-31")
    assert int(pedidos[0]["startTime"]) == datetime(2021, 1, 1, tzinfo=UTC).timestamp() * 1000


@pytest.mark.parametrize("estraga", [lambda x: x[:-1], lambda x: x + x[-1:], lambda x: x[::-1], lambda x: []])
def test_recusa_dia_que_falta_sobra_ou_troca(estraga):
    linhas = [["2021-01-01"], ["2021-01-02"], ["2021-01-03"]]
    baixar.conferir_dias(linhas, "2021-01-01", "2021-01-03")
    with pytest.raises(SystemExit):
        baixar.conferir_dias(estraga(linhas), "2021-01-01", "2021-01-03")
