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


def test_pares_guarda_o_fechamento_ajustado(monkeypatch):
    monkeypatch.setattr(baixar, "buscar_acao", lambda s, i, f, ler: [["2021-01-04", 10, 12, 8, 10, 5, 100]])
    linhas, colunas, _ = baixar.pares("2021-01-04", "2021-01-05", {"bancos": ["AA", "BB"]})
    assert linhas == [["2021-01-04", "AA", "bancos", 5], ["2021-01-04", "BB", "bancos", 5]]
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


def fonte_french(pedido, timeout):
    """Três arquivos pequenos, com a tabela mensal, o título e a tabela do ano logo abaixo, como na fonte."""
    if "5_Factors" in pedido.full_url:
        return zipado("Texto\n\n,Mkt-RF,SMB,HML,RMW,CMA,RF\n202506,   1,  2, 3, 4, 5, 0.3\n202507, 6, 7, 8, 9, 10, 0.4\n\n Annual Factors: January-December\n,Mkt-RF,SMB,HML,RMW,CMA,RF\n  2025, 90, 90, 90, 90, 90, 90\n")
    if "49_Industry" in pedido.full_url:
        mes = lambda a, b: f",Agric,Softw\n202506, {a}, {b}\n202507, {a}, {b}\n\n"
        return zipado("  Average Value Weighted Returns -- Monthly\n" + mes(1.5, -99.99) + "  Number of Firms in Portfolios\n" + mes(10, 0) + "  Average Firm Size\n" + mes(200, -99.99) + "  Sum of BE / Sum of ME\n,Agric,Softw\n2024, 0.5, -99.99\n2025, 0.7, -99.99\n")
    return zipado("Texto\n\n,Mom\n202506, 11\n202507, 12\n")


def test_fatores_eua_junta_tres_arquivos_e_ignora_a_tabela_do_ano():
    linhas, colunas, _ = baixar.fatores_eua("2025-06", "2025-07", fonte_french)
    assert linhas == [["2025-06-01", 1, 2, 3, 4, 5, 11, 11, 0.3], ["2025-07-01", 6, 7, 8, 9, 10, 12, 12, 0.4]]
    assert len(colunas) == len(linhas[0])
    with pytest.raises(SystemExit):
        baixar.fatores_eua("2025-06", "2025-08", fonte_french)


def test_setores_so_troca_o_patrimonio_em_julho_e_pula_setor_vazio():
    linhas, colunas, _ = baixar.setores_eua("2025-06", "2025-07", fonte_french)
    assert linhas == [["2025-06-01", "Agric", 1.5, 10, 2000, 0.5], ["2025-07-01", "Agric", 1.5, 10, 2000, 0.7]]
    assert len(colunas) == len(linhas[0])


def test_fatores_brasil_viram_porcentagem():
    ler = lambda pedido, timeout: io.BytesIO(b"year,month,Rm_minus_Rf,SMB,HML,WML,IML,Risk_Free\n2025,1,0.01,0.02,-0.03,0.04,0.05,0.011\n")
    linhas, colunas, _ = baixar.fatores_brasil("2025-01", "2025-01", ler)
    assert linhas == [["2025-01-01", 1, 2, -3, 4, 5, 1.1]] and len(colunas) == 7
    with pytest.raises(SystemExit):
        baixar.fatores_brasil("2025-01", "2025-02", ler)


def test_moedas_separa_o_codigo_que_voltou_e_tira_o_que_nao_e_moeda():
    semana = lambda d, a, f, v=5000: [int(datetime.fromisoformat(d).replace(tzinfo=UTC).timestamp() * 1000), str(a), "0", "0", str(f), "0", 0, str(v)]
    dado = {
        "LUNA": [semana("2022-05-02", 80, 64), semana("2022-05-09", 64, 0.01), semana("2022-05-30", 1, 5)],
        "SUN": [semana("2021-06-07", 20, 26), semana("2021-06-14", 26, 0.03), semana("2021-06-21", 0.03, 0.04)],
        "BNX": [semana("2023-02-13", 147, 175), semana("2023-02-20", 1.7, 1.3), semana("2023-02-27", 1.3, 1.4, 3)],
        "UP": [semana("2025-01-06", 1, 2)],
        "JUP": [semana("2025-01-06", 1, 2)],
    }

    def ler(url, timeout):
        if "exchangeInfo" in url:
            nomes = [*dado, "SUNUP", "SUNDOWN", "USDC"]
            return io.BytesIO(json.dumps({"symbols": [{"baseAsset": b, "quoteAsset": "USDT", "status": "BREAK"} for b in nomes] + [{"baseAsset": "ETH", "quoteAsset": "BTC", "status": "TRADING"}]}).encode())
        return io.BytesIO(json.dumps(dado[url.split("symbol=")[1].split("USDT")[0]]).encode())

    linhas, colunas, _ = baixar.moedas_semana("2021-01-01", "2025-12-28", ler)
    assert [(x[0], x[1], x[3]) for x in linhas] == [
        ("2023-02-13", "BNX", 175), ("2023-02-20", "BNX-2", 1.3), ("2025-01-06", "JUP", 2),
        ("2022-05-02", "LUNA", 64), ("2022-05-09", "LUNA", 0.01), ("2022-05-30", "LUNA-2", 5),
        ("2021-06-07", "SUN", 26), ("2021-06-21", "SUN-2", 0.04),
    ]  # fmt: skip
    assert len(colunas) == len(linhas[0])


def test_minuto_le_o_relogio_em_microssegundos_e_recusa_buraco():
    t0 = int(datetime(2025, 2, 1, tzinfo=UTC).timestamp() * 1_000_000)
    linha = lambda i: f"{t0 + i * 60_000_000},10,12,9,11,5,0,55,7,3,33,0\n"
    ler = lambda url, timeout: zipado("".join(linha(i) for i in range(28 * 1440)))
    linhas, colunas, _ = baixar.btc_minuto("2025-02", "X", ler)
    assert linhas[1] == ["2025-02-01 00:01", 10, 12, 9, 11, 5, 3, 7] and len(linhas) == 28 * 1440 and len(colunas) == 8
    with pytest.raises(SystemExit):
        baixar.btc_minuto("2025-02", "X", lambda url, timeout: zipado("".join(linha(i) for i in range(28 * 1440 + 9) if i != 50)))


def test_topo_do_dash_calcula_o_fluxo_e_repete_a_ultima_foto():
    t0 = int(datetime(2024, 3, 4, tzinfo=UTC).timestamp() * 1000)
    fotos = "best_bid_price,best_bid_qty,best_ask_price,best_ask_qty,transaction_time\n" + "".join(
        f"{pb},{qb},{pa},{qa},{t0 + ms}\n" for ms, pb, qb, pa, qa in [(100, 30.0, 5, 30.1, 4), (900, 30.0, 8, 30.1, 4), (2500, 30.1, 2, 30.2, 6)]
    )
    negocios = f"quantity,transact_time,is_buyer_maker\n1.5,{t0 + 200},false\n2,{t0 + 300},true\n"
    ler = lambda url, timeout=60: zipado(fotos if "bookTicker" in str(getattr(url, "full_url", url)) else negocios)
    linhas, colunas, _ = baixar.dash_topo("2024-03-04", "X", ler)
    assert linhas[0] == [0, 30, 8, 30.1, 4, 3, 1.5, 2]  # entraram 3 na compra
    assert linhas[1] == [1, 30, 8, 30.1, 4, 0, 0, 0]  # sem foto nova: repete a última
    assert linhas[2][5] == 6  # o preço subiu: 2 novos na compra e 4 que saíram da venda
    assert len(linhas) == 86400 and len(colunas) == len(linhas[0])


def test_negocios_do_ltc_leem_microssegundos_e_recusam_fora_de_ordem():
    t0 = int(datetime(2025, 10, 8, tzinfo=UTC).timestamp() * 1_000_000)
    linha = lambda i, us: f"{i},100.5,2,1,1,{t0 + us},{'True' if i % 2 else 'False'},True\n"
    certo = "".join(linha(i, 1_500_000 * i) for i in range(1000))
    linhas, colunas, _ = baixar.ltc_negocios("2025-10-08", "X", lambda url, timeout: zipado(certo))
    assert linhas[:2] == [[0, 100.5, 2, "compra"], [1.5, 100.5, 2, "venda"]] and len(colunas) == 4
    with pytest.raises(SystemExit):
        baixar.ltc_negocios("2025-10-08", "X", lambda url, timeout: zipado(certo + linha(1000, 3)))


def test_coinbase_junta_os_dois_pares_e_pula_minuto_sem_usdt():
    t0 = int(datetime(2025, 10, 8, tzinfo=UTC).timestamp())

    def fonte(buraco):
        def ler(pedido, timeout):
            de = datetime.fromisoformat(pedido.full_url.split("start=")[1].split("&")[0]).timestamp()
            usdt = "USDT-USD" in pedido.full_url
            velas = [[int(de) + 60 * i, 9, 12, 10, 11, 5] for i in range(300)]
            return io.BytesIO(json.dumps([v for v in reversed(velas) if not (usdt and (v[0] - t0) // 60 in buraco)]).encode())

        return ler

    linhas, colunas, _ = baixar.coinbase_minuto("2025-10-08", "2025-10-08", fonte({1}))
    assert linhas[:2] == [["2025-10-08 00:00", 10, 11, 5, 11], ["2025-10-08 00:02", 10, 11, 5, 11]]
    assert len(linhas) == 1439 and len(colunas) == 5
    with pytest.raises(SystemExit):
        baixar.coinbase_minuto("2025-10-08", "2025-10-08", fonte(set(range(400))))


def test_dado_escolhido_pelo_aluno():
    assert baixar.do_aluno("meu-ethusdt-1h-2021-2025") == ("ETHUSDT", "2021-01-01", "2025-12-31", "1h")
    assert baixar.do_aluno("meu-mglu3.sa-1d-2018-2024") == ("MGLU3.SA", "2018-01-01", "2024-12-31")
    assert baixar.do_aluno("btc-1d-2021-2025") is None and baixar.do_aluno("meu-../x-1d-2021-2025") is None


@pytest.mark.parametrize("nome", ["meu-ethusdt-1d-2025-2021", "meu-ethusdt-1d-2021-2099", "meu-petr4.sa-1h-2021-2025"])
def test_dado_do_aluno_com_pedido_impossivel(nome):
    with pytest.raises(SystemExit):
        baixar.do_aluno(nome)


def _recusa(codigo):
    return baixar.urllib.error.HTTPError("https://exemplo", codigo, "recusado", None, None)


def test_site_que_recusa_e_volta_nao_derruba_o_aluno(capsys):
    respostas = [_recusa(400), TimeoutError(), None]

    def fazer():
        if erro := respostas.pop(0):
            raise erro

    baixar.com_paciencia(fazer, esperas=(0, 0))
    assert not respostas and "recusou o pedido (código 400)" in capsys.readouterr().out


@pytest.mark.parametrize(("codigo", "vezes"), [(404, 1), (400, 3)])
def test_site_que_nao_volta_explica_em_portugues(codigo, vezes):
    feitas = []

    def fazer():
        feitas.append(1)
        raise _recusa(codigo)

    with pytest.raises(SystemExit, match="espere alguns minutos e rode de novo"):
        baixar.com_paciencia(fazer, esperas=(0, 0))
    assert len(feitas) == vezes


def test_mercados_recentes_vao_ate_ontem(monkeypatch):
    pedido = []
    monkeypatch.setattr(baixar, "mercados", lambda inicio, fim, ler=None: pedido.append((inicio, fim)))
    baixar.mercados_recentes(hoje=datetime(2026, 3, 9, tzinfo=UTC).date())
    assert pedido == [("2023-03-09", "2026-03-08")]


def test_varios_dados_em_um_comando_so(monkeypatch):
    feitos = []
    monkeypatch.setattr(baixar, "baixar", feitos.append)
    monkeypatch.setattr(baixar.sys, "argv", ["baixar.py", "btc-1d-2021-2025", "mercados-1d-2016-2025"])
    baixar.main()
    assert feitos == ["btc-1d-2021-2025", "mercados-1d-2016-2025"]


def test_sem_nome_explica_o_que_pedir(monkeypatch):
    monkeypatch.setattr(baixar.sys, "argv", ["baixar.py"])
    with pytest.raises(SystemExit, match="Diga qual dado baixar"):
        baixar.main()


def test_perpetuo_por_hora_com_arquivo_sem_cabecalho():
    import io, zipfile
    from datetime import UTC, datetime
    h0 = int(datetime(2020, 1, 1, tzinfo=UTC).timestamp() * 1000)

    def ler(url, timeout=0):
        if "klines" in url:
            texto = "".join(f"{h0 + i * 3_600_000},10,12,9,11,5,0,0,0,0,0,0\n" for i in range(31 * 24))
        else:
            texto = "calc_time,funding_interval_hours,last_funding_rate\n" + "".join(f"{h0 + i * 28_800_000 + 3},8,0.0001\n" for i in range(93))
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("x.csv", texto)
        b.seek(0)
        return b

    linhas, colunas, _ = baixar.perpetuo_horas("2020-01-01", "2020-01-31", ler=ler)
    assert len(linhas) == 744 and linhas[0][0] == "2020-01-01 00:00"  # a primeira hora não vira cabeçalho
    assert [x[-1] for x in linhas[:9]] == [0.0001, 0, 0, 0, 0, 0, 0, 0, 0.0001] and colunas[-1][0] == "funding"


def ler_minutos(sem_marca=0, sem_candle=0):
    """Um mês inventado de 1 minuto. Dá para tirar minutos da marcação ou do candle."""
    import io, zipfile
    from datetime import UTC, datetime
    m0 = int(datetime(2023, 2, 1, tzinfo=UTC).timestamp() * 1000)

    def ler(url, timeout=0):
        marca = "markPriceKlines" in url
        fora, preco = (sem_marca, "20,22,19,21") if marca else (sem_candle, "10,12,9,11")
        texto = "".join(f"{m0 + i * 60_000},{preco},5,0,0,0,0,0,0\n" for i in range(fora, 28 * 1440))
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("x.csv", texto)
        b.seek(0)
        return b

    return ler


def test_perpetuo_por_minuto_traz_o_preco_de_marcacao_ao_lado():
    linhas, colunas, ficha = baixar.perpetuo_minutos("2023-02-01", "2023-02-28", ler=ler_minutos(sem_marca=3))
    assert len(linhas) == 28 * 1440 and linhas[-1][0] == "2023-02-28 23:59"
    assert linhas[0] == ["2023-02-01 00:00", 10, 12, 9, 11, "", "", ""]  # sem marcação fica vazio, e não zero
    assert linhas[3][1:] == [10, 12, 9, 11, 22, 19, 21] and len(colunas) == len(linhas[0])
    assert ficha["limitacoes"].endswith("Minutos sem preço de marcação: 3")


@pytest.mark.parametrize("falha, aviso", [({"sem_candle": 1}, "algum minuto"), ({"sem_marca": 1000}, "mais de 1%")])
def test_perpetuo_por_minuto_nao_grava_dado_com_buraco(falha, aviso):
    with pytest.raises(SystemExit, match=aviso):
        baixar.perpetuo_minutos("2023-02-01", "2023-02-28", ler=ler_minutos(**falha))
