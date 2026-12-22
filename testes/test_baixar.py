"""O programa que baixa dados, com a internet trocada por uma fonte de mentira."""

import importlib.util
import io
import json
import zipfile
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


def zipado(texto):
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w") as z:
        z.writestr("x.csv", texto)
    return io.BytesIO(saida.getvalue())


def fonte_perpetuo(url, timeout):
    ms = lambda d: int(datetime.fromisoformat(d).replace(tzinfo=UTC).timestamp() * 1000)
    dias = ["2023-01-01", "2023-01-02"]
    if "klines" in url:
        return zipado("open_time,open,high,low,close\n" + "".join(f"{ms(d)},10,12,9,11\n" for d in dias))
    if "fundingRate" in url:
        return zipado("calc_time,funding_interval_hours,last_funding_rate\n" + "".join(f"{ms(d) + h * 3_600_000 + 1},8,0.0001\n" for d in dias for h in (0, 8, 16)))
    dia = url[-14:-4]
    return zipado(f"create_time,symbol,sum_open_interest\n{dia} 23:55:00,X,0\n{dia} 23:50:00,X,700\n{dia} 00:00:00,X,500\n")


def test_perpetuo_soma_o_funding_e_usa_a_ultima_medida_do_dia():
    linhas, colunas, _ = baixar.perpetuo("2023-01-01", "2023-01-02", "X", fonte_perpetuo)
    assert linhas == [["2023-01-01", 10, 12, 9, 11, 0.0003, 700], ["2023-01-02", 10, 12, 9, 11, 0.0003, 700]]
    assert len(colunas) == len(linhas[0])
    with pytest.raises(SystemExit):
        baixar.perpetuo("2023-01-01", "2023-01-03", "X", fonte_perpetuo)


def test_profundidade_guarda_uma_foto_por_minuto():
    def ler(url, timeout):
        foto = lambda m, s: "".join(f"2025-10-09 {m // 60:02}:{m % 60:02}:{s:02},{k},1,{(abs(k) + s) * 1_000_000}\n" for k in (-5, -2, -1, 1, 2, 5))
        return zipado("timestamp,percentage,depth,notional\n" + "".join(foto(m, s) for m in range(1440) for s in (30, 0)))

    linhas, colunas, _ = baixar.profundidade(("2025-10-09",), "X", ler)
    assert len(linhas) == 1440 and linhas[0] == ["2025-10-09 00:00", 5, 2, 1, 1, 2, 5] and len(colunas) == 7


def fonte_ipca(url, timeout):
    if "bcb" in url:
        return io.BytesIO(json.dumps([{"data": "01/01/2021", "valor": "0.25"}, {"data": "01/02/2021", "valor": "0.86"}]).encode())
    item = lambda m, d: {"ano_referencia_inicio": 2021, "mes_referencia_inicio": m, "data_divulgacao": f"{d} 12:00:00"}
    return io.BytesIO(json.dumps({"items": [item(1, "09/02/2021"), item(2, "11/03/2021")]}).encode())


def test_ipca_junta_o_valor_com_o_dia_em_que_saiu():
    linhas, _, _ = baixar.ipca("2021-01-01", "2021-02-28", fonte_ipca)
    assert linhas == [["2021-01-01", 0.25, "2021-02-09"], ["2021-02-01", 0.86, "2021-03-11"]]
    with pytest.raises(SystemExit):
        baixar.ipca("2021-01-01", "2021-03-31", fonte_ipca)


def test_cesta_ajusta_os_papeis_e_tira_o_sufixo(monkeypatch):
    monkeypatch.setattr(baixar.time, "sleep", lambda s: None)
    monkeypatch.setattr(baixar, "buscar_acao", lambda s, i, f, ler: [["2021-01-04", 10, 12, 8, 10, 5, 100]])
    linhas, _, _ = baixar.cesta("2021-01-04", "2021-01-05", ["XUSDT", "ABCD4.SA"], fonte([]))
    assert [x[1] for x in linhas] == ["X", "X", "ABCD4"]
    assert linhas[-1] == ["2021-01-04", "ABCD4", 5, 6, 4, 5, 100]


def test_mercados_marca_o_grupo_e_comeca_na_estreia_da_moeda(monkeypatch):
    monkeypatch.setattr(baixar, "buscar", lambda s, i, f, ler: [["2021-01-05", 1, 3, 1, 2, 9]])
    monkeypatch.setattr(baixar, "buscar_acao", lambda s, i, f, ler: [["2021-01-04", 10, 12, 8, 10, 5, 100]])
    linhas, colunas, _ = baixar.mercados("2021-01-04", "2021-01-05", {"cripto": ["XUSDT"], "acao_br": ["ABCD4.SA"]})
    assert linhas == [["2021-01-05", "X", "cripto", 1, 3, 1, 2, 9], ["2021-01-04", "ABCD4", "acao_br", 5, 6, 4, 5, 100]]
    assert len(colunas) == len(linhas[0])


def test_volatilidade_implicita_junta_as_paginas_e_os_dois_indices(monkeypatch):
    monkeypatch.setattr(baixar, "buscar_acao", lambda s, i, f, ler: [["2021-04-01", 17, 19, 16, 18, 18, 0], ["2021-04-02", 18, 19, 17, 17, 17, 0]])
    ms = lambda d: int(datetime.fromisoformat(d).replace(tzinfo=UTC).timestamp() * 1000)
    paginas = {ms("2021-04-02"): ([[ms("2021-04-02"), 60, 62, 59, 61]], ms("2021-04-01")), ms("2021-04-01"): ([[ms("2021-04-01"), 58, 61, 57, 60]], None)}

    def ler(pedido, timeout):
        dado, seguinte = paginas[int(pedido.full_url.split("end_timestamp=")[1].split("&")[0])]
        return io.BytesIO(json.dumps({"result": {"data": dado, "continuation": seguinte}}).encode())

    linhas, colunas, _ = baixar.volatilidade_implicita("2021-04-01", "2021-04-02", ler)
    assert linhas == [["2021-04-01", "VIX", 17, 19, 16, 18], ["2021-04-02", "VIX", 18, 19, 17, 17], ["2021-04-01", "DVOL", 58, 61, 57, 60], ["2021-04-02", "DVOL", 60, 62, 59, 61]]
    assert len(colunas) == len(linhas[0])
    paginas[ms("2021-04-01")] = ([], ms("2021-04-01"))
    with pytest.raises(SystemExit):
        baixar.volatilidade_implicita("2021-04-01", "2021-04-02", ler)
