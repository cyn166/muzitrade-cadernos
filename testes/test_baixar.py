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


def fonte_acao(url, timeout):
    dias = [int(datetime(2021, 1, d, 13, tzinfo=UTC).timestamp()) for d in (4, 5, 6)]
    q = {c: [10.0, None, 11.0] for c in ("open", "high", "low", "close", "volume")}
    corpo = {"timestamp": dias, "indicators": {"quote": [q], "adjclose": [{"adjclose": [9.0, None, 10.0]}]}}
    return io.BytesIO(json.dumps({"chart": {"result": [corpo]}}).encode())


def test_acao_deixa_de_fora_o_dia_sem_preco():
    linhas = baixar.buscar_acao("X.SA", "2021-01-01", "2021-01-06", fonte_acao)
    assert linhas == [["2021-01-04", 10, 10, 10, 10, 9, 10], ["2021-01-06", 11, 11, 11, 11, 10, 11]]
    baixar.conferir_pregoes(linhas, "2021-01-01", "2021-01-06")


@pytest.mark.parametrize("dias", [[], ["2021-01-04", "2021-01-04"], ["2021-01-05", "2021-01-04"], ["2021-01-04", "2021-01-09"], ["2021-01-04", "2021-01-20"]])
def test_recusa_pregao_repetido_fora_de_ordem_ou_com_buraco(dias):
    with pytest.raises(SystemExit):
        baixar.conferir_pregoes([[d] for d in dias], "2021-01-01", dias[-1] if dias else "2021-01-31")


def test_horas_juntam_as_paginas(monkeypatch):
    monkeypatch.setattr(baixar.time, "sleep", lambda s: None)

    def ler(url, timeout):
        q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        t, fim, hora = int(q["startTime"]), int(q["endTime"]), 3_600_000
        return io.BytesIO(json.dumps([[h, "10", "12", "9", "11", "5", 0] for h in range(t, min(fim, t + 999 * hora) + 1, hora)]).encode())

    linhas = baixar.buscar_horas("X", "2025-01-01", "2025-02-28", ler)
    assert len(linhas) == 59 * 24 and linhas[0][0] == "2025-01-01 00:00" and linhas[-1][0] == "2025-02-28 23:00"
    baixar.conferir_horas(linhas, "2025-01-01", "2025-02-28")
    with pytest.raises(SystemExit):
        baixar.conferir_horas(linhas[1:], "2025-01-01", "2025-02-28")
