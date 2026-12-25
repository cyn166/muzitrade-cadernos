"""Baixa um dado público para dados/baixados/ e escreve a ficha. O arquivo fica só neste computador.

    .venv/bin/python dados/baixar.py btc-1d-2021-2025
"""

import csv
import hashlib
import io
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

PASTA = Path(__file__).resolve().parent / "baixados"
ENDERECO = "https://data-api.binance.vision/api/v3/klines"
CATALOGO = {
    "btc-1d-2021-2025": ("BTCUSDT", "2021-01-01", "2025-12-31"),
    "eth-1d-2021-2025": ("ETHUSDT", "2021-01-01", "2025-12-31"),
    "ouro-1d-2021-2025": ("PAXGUSDT", "2021-01-01", "2025-12-31"),
    # Candles de uma hora: o nome do intervalo vem no fim
    "btc-1h-2025": ("BTCUSDT", "2025-01-01", "2025-12-31", "1h"),
    # Ações e fundos da B3, pelo Yahoo Finance (o nome termina em .SA)
    "petr4-1d-2021-2025": ("PETR4.SA", "2021-01-01", "2025-12-31"),
    "bova11-1d-2021-2025": ("BOVA11.SA", "2021-01-01", "2025-12-31"),
    # A lista de moedas começa no dia em que o par abriu
    "arb-1d-2023-2025": ("ARBUSDT", "2023-03-23", "2025-12-31"),
}
YAHOO = "https://query1.finance.yahoo.com/v8/finance/chart"
COLUNAS = [
    ("data", "data", "UTC", "Dia do candle, que abre e fecha à meia-noite do horário mundial"),
    ("abertura", "numero", "USDT", "Primeiro preço do dia"),
    ("maxima", "numero", "USDT", "Maior preço do dia"),
    ("minima", "numero", "USDT", "Menor preço do dia"),
    ("fechamento", "numero", "USDT", "Último preço do dia"),
    ("volume", "numero", "moedas", "Quantidade negociada no par, só nesta exchange"),
]

COLUNAS_HORA = [
    ("data", "data", "UTC", "Hora de abertura do candle, no horário mundial"),
    *((nome, tipo, unidade, texto.replace("dia", "hora").replace("do hora", "da hora")) for nome, tipo, unidade, texto in COLUNAS[1:]),
]
COLUNAS_ACAO = [
    ("data", "data", "Brasília", "Dia do pregão"),
    ("abertura", "numero", "R$", "Primeiro preço do dia"),
    ("maxima", "numero", "R$", "Maior preço do dia"),
    ("minima", "numero", "R$", "Menor preço do dia"),
    ("fechamento", "numero", "R$", "Último preço do dia, sem ajuste por dividendo"),
    ("ajustado", "numero", "R$", "Fechamento com os dividendos descontados do passado. Use este para calcular retorno"),
    ("volume", "numero", "ações", "Quantidade negociada no dia"),
]


def buscar(simbolo: str, inicio: str, fim: str, ler=urllib.request.urlopen) -> list[list]:
    """Pede de mil em mil candles diários até o fim e devolve [data, a, m, m, f, volume]."""
    ms = lambda d: int(datetime.fromisoformat(d).replace(tzinfo=UTC).timestamp() * 1000)
    desde, ate, linhas = ms(inicio), ms(fim), []
    while desde <= ate:
        with ler(f"{ENDERECO}?symbol={simbolo}&interval=1d&startTime={desde}&endTime={ate}&limit=1000", timeout=30) as r:
            lote = json.load(r)
        if not lote:
            break
        linhas += [[datetime.fromtimestamp(c[0] / 1000, UTC).date().isoformat(), *map(float, c[1:6])] for c in lote]
        desde = lote[-1][0] + 86_400_000
        time.sleep(0.2)
    return linhas


def buscar_horas(simbolo: str, inicio: str, fim: str, ler=urllib.request.urlopen) -> list[list]:
    """Candles de uma hora, do primeiro ao último minuto do período, com a hora de abertura no horário mundial."""
    ms = lambda d, mais=0: int((datetime.fromisoformat(d).replace(tzinfo=UTC) + timedelta(mais)).timestamp() * 1000)
    desde, ate, linhas = ms(inicio), ms(fim, 1) - 1, []
    while desde <= ate:
        with ler(f"{ENDERECO}?symbol={simbolo}&interval=1h&startTime={desde}&endTime={ate}&limit=1000", timeout=30) as r:
            lote = json.load(r)
        if not lote:
            break
        linhas += [[datetime.fromtimestamp(c[0] / 1000, UTC).strftime("%Y-%m-%d %H:%M"), *map(float, c[1:6])] for c in lote]
        desde = lote[-1][0] + 3_600_000
        time.sleep(0.2)
    return linhas


def conferir_horas(linhas: list[list], inicio: str, fim: str) -> None:
    """Para se falta, sobra ou repete alguma hora."""
    h0 = datetime.fromisoformat(inicio)
    total = ((date.fromisoformat(fim) - date.fromisoformat(inicio)).days + 1) * 24
    if [x[0] for x in linhas] != [(h0 + timedelta(hours=i)).strftime("%Y-%m-%d %H:%M") for i in range(total)]:
        raise SystemExit(f"A fonte devolveu {len(linhas)} horas, e o período tem {total}. Nada foi gravado.")


def buscar_acao(simbolo: str, inicio: str, fim: str, ler=urllib.request.urlopen) -> list[list]:
    """Pede os pregões do período de uma vez e devolve [data, a, m, m, f, ajustado, volume]. Dia sem preço fica de fora."""
    seg = lambda d, mais=0: int((datetime.fromisoformat(d).replace(tzinfo=UTC) + timedelta(mais)).timestamp())
    url = f"{YAHOO}/{simbolo}?period1={seg(inicio)}&period2={seg(fim, 1)}&interval=1d"
    with ler(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        dado = json.load(r)["chart"]["result"][0]
    q, ajustado = dado["indicators"]["quote"][0], dado["indicators"]["adjclose"][0]["adjclose"]
    brasilia = timezone(timedelta(hours=-3))
    linhas = []
    for i, t in enumerate(dado["timestamp"]):
        valores = [q["open"][i], q["high"][i], q["low"][i], q["close"][i], ajustado[i], q["volume"][i]]
        if None not in valores:
            linhas.append([datetime.fromtimestamp(t, brasilia).date().isoformat(), *(round(float(v), 6) for v in valores)])
    return linhas


def conferir_pregoes(linhas: list[list], inicio: str, fim: str) -> None:
    """Para se há dia repetido, fora de ordem, fora do período, em fim de semana ou um buraco de mais de 7 dias."""
    dias = [date.fromisoformat(x[0]) for x in linhas]
    saltos = [(b - a).days for a, b in zip(dias, dias[1:])]
    ok = dias and min(saltos, default=1) > 0 and max(saltos, default=1) <= 7 and all(d.weekday() < 5 for d in dias)
    if not ok or (dias[0] - date.fromisoformat(inicio)).days not in range(8) or (date.fromisoformat(fim) - dias[-1]).days not in range(8):
        raise SystemExit("A fonte devolveu pregões repetidos, fora de ordem ou com buraco. Nada foi gravado.")


def conferir_dias(linhas: list[list], inicio: str, fim: str) -> None:
    """Para se faltar, sobrar ou repetir algum dia."""
    d0, d1 = date.fromisoformat(inicio), date.fromisoformat(fim)
    esperados = [(d0 + timedelta(i)).isoformat() for i in range((d1 - d0).days + 1)]
    if [x[0] for x in linhas] != esperados:
        raise SystemExit(f"A fonte devolveu {len(linhas)} dias, e o período tem {len(esperados)}. Nada foi gravado.")


# Dados com formato próprio: cada função devolve (linhas, colunas, ficha).
ARQUIVOS = "https://data.binance.vision/data/futures/um"
DERIBIT = "https://www.deribit.com/api/v2/public/get_volatility_index_data"
DA_BINANCE = "CC BY-NC-SA 4.0, sem uso comercial. Termos: https://data.binance.vision/Binance_Vision-Terms_of_Use.pdf"
CESTA = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "PETR4.SA", "VALE3.SA", "ITUB4.SA", "BOVA11.SA"]


def tabela_zip(url: str, ler=urllib.request.urlopen, nomes=None) -> list[dict]:
    """O CSV de dentro de um zip, com o nome das colunas. Arquivo antigo pode vir sem cabeçalho: aí valem os `nomes`."""
    for tentativa in range(4):
        try:
            with ler(url, timeout=30) as r:
                pacote = zipfile.ZipFile(io.BytesIO(r.read()))
            texto = pacote.read(pacote.namelist()[0]).decode("utf-8")
            return list(csv.DictReader(io.StringIO(texto), fieldnames=nomes if nomes and texto[:1].isdigit() else None))
        except Exception:
            if tentativa == 3:
                raise SystemExit(f"A fonte não respondeu: {url}. Nada foi gravado. Tente de novo em alguns minutos.") from None
            time.sleep(1 + tentativa)
    return []


def todos_os_dias(inicio: str, fim: str) -> list[str]:
    d0 = date.fromisoformat(inicio)
    return [(d0 + timedelta(i)).isoformat() for i in range((date.fromisoformat(fim) - d0).days + 1)]


def perpetuo(inicio="2023-01-01", fim="2025-12-31", simbolo="BTCUSDT", ler=urllib.request.urlopen):
    """Um dia por linha: preço do perpétuo, funding do dia e contratos em aberto no fim do dia."""
    dias = todos_os_dias(inicio, fim)
    meses = sorted({d[:7] for d in dias})
    dia_de = lambda ms: datetime.fromtimestamp(int(ms) / 1000, UTC).date().isoformat()
    pedir = lambda url: tabela_zip(url, ler)
    with ThreadPoolExecutor(24) as grupo:
        mensal = lambda tipo, fim_nome: [x for lote in grupo.map(pedir, [f"{ARQUIVOS}/monthly/{tipo}/{simbolo}/{fim_nome.format(m)}.zip" for m in meses]) for x in lote]
        preco = {dia_de(x["open_time"]): x for x in mensal("klines", f"1d/{simbolo}-1d-{{}}")}
        funding = {}
        for x in mensal("fundingRate", f"{simbolo}-fundingRate-{{}}"):
            funding.setdefault(dia_de(x["calc_time"]), []).append(float(x["last_funding_rate"]))
        medidas = grupo.map(pedir, [f"{ARQUIVOS}/daily/metrics/{simbolo}/{simbolo}-metrics-{d}.zip" for d in dias])
        # A fonte às vezes grava zero no lugar da medida: vale a última que for maior que zero
        validas = {d: [(x["create_time"], float(x["sum_open_interest"])) for x in m if float(x["sum_open_interest"]) > 0] for d, m in zip(dias, medidas)}
    if any(d not in preco or len(funding.get(d, [])) < 3 or not validas[d] for d in dias):
        raise SystemExit("Falta preço, funding ou contratos em aberto em algum dia. Nada foi gravado.")
    linhas = [
        [d, *(float(preco[d][c]) for c in ("open", "high", "low", "close")), round(sum(funding[d]), 10), max(validas[d])[1]]
        for d in dias
    ]
    colunas = [
        *COLUNAS[:5],
        ("funding", "numero", "fração", "Soma das taxas de funding do dia, em geral três. Positiva: o comprado paga ao vendido"),
        ("em_aberto", "numero", "BTC", "Contratos em aberto na última medida válida do dia"),
    ]
    return linhas, colunas, {
        "nome": f"{simbolo} perpétuo, um dia por linha, {inicio} a {fim}",
        "origem": f"{ARQUIVOS}: klines, fundingRate e metrics",
        "licenca": DA_BINANCE,
        "limitacoes": "Uma exchange só. Traz o preço negociado, e a exchange liquida pelo preço de marcação. O funding é a soma do dia, e a cobrança usa o preço de cada horário. Os contratos em aberto não dizem quem está comprado",
    }


def perpetuo_horas(inicio: str, fim: str, simbolo="BTCUSDT", ler=urllib.request.urlopen):
    """Uma hora por linha: o candle do perpétuo e a taxa de funding cobrada na abertura daquela hora."""
    meses = sorted({d[:7] for d in todos_os_dias(inicio, fim)})
    hora_de = lambda ms: datetime.fromtimestamp(int(ms) / 1000, UTC).strftime("%Y-%m-%d %H:00")
    with ThreadPoolExecutor(12) as grupo:
        candles = grupo.map(lambda m: tabela_zip(f"{ARQUIVOS}/monthly/klines/{simbolo}/1h/{simbolo}-1h-{m}.zip", ler, ["open_time", "open", "high", "low", "close", "volume"]), meses)
        taxas = grupo.map(lambda m: tabela_zip(f"{ARQUIVOS}/monthly/fundingRate/{simbolo}/{simbolo}-fundingRate-{m}.zip", ler, ["calc_time", "funding_interval_hours", "last_funding_rate"]), meses)
        candles, taxas = [x for lote in candles for x in lote], [x for lote in taxas for x in lote]
    funding = {hora_de(x["calc_time"]): float(x["last_funding_rate"]) for x in taxas}
    linhas = [[hora_de(x["open_time"]), *(float(x[c]) for c in ("open", "high", "low", "close", "volume")), funding.pop(hora_de(x["open_time"]), 0.0)] for x in candles]
    conferir_horas(linhas, inicio, fim)
    if funding or len(taxas) < len(linhas) / 8:
        raise SystemExit("Falta funding, ou ele caiu fora das horas do período. Nada foi gravado.")
    colunas = [*COLUNAS_HORA, ("funding", "numero", "fração", "Taxa cobrada na abertura desta hora, e zero nas outras. Positiva: o comprado paga ao vendido")]
    return linhas, colunas, {
        "nome": f"{simbolo} perpétuo, uma hora por linha, {inicio} a {fim}",
        "origem": f"{ARQUIVOS}: klines e fundingRate",
        "licenca": DA_BINANCE,
        "limitacoes": "Uma exchange só. Traz o preço negociado, e não o de marcação. O candle não diz em que ordem a máxima e a mínima aconteceram",
    }


def perpetuo_minutos(inicio: str, fim: str, simbolo="BTCUSDT", ler=urllib.request.urlopen):
    """Um minuto por linha: o candle do último preço e, ao lado, o candle do preço de marcação."""
    meses = sorted({d[:7] for d in todos_os_dias(inicio, fim)})
    minuto_de = lambda ms: datetime.fromtimestamp(int(ms) / 1000, UTC).strftime("%Y-%m-%d %H:%M")
    nomes = ["open_time", "open", "high", "low", "close", "volume"]
    with ThreadPoolExecutor(12) as grupo:
        pedir = lambda tipo: [x for lote in grupo.map(lambda m: tabela_zip(f"{ARQUIVOS}/monthly/{tipo}/{simbolo}/1m/{simbolo}-1m-{m}.zip", ler, nomes), meses) for x in lote]
        candles, marcas = pedir("klines"), {x["open_time"]: x for x in pedir("markPriceKlines")}
    precos = ("open", "high", "low", "close")
    dentro = [x for x in candles if inicio <= minuto_de(x["open_time"])[:10] <= fim]
    linhas = [[minuto_de(x["open_time"]), *(float(x[c]) for c in precos), *(float(marcas[x["open_time"]][c]) if x["open_time"] in marcas else "" for c in precos[1:])] for x in dentro]
    m0 = datetime.fromisoformat(inicio)
    if [x[0] for x in linhas] != [(m0 + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M") for i in range(len(todos_os_dias(inicio, fim)) * 1440)]:
        raise SystemExit("Falta, sobra ou repete algum minuto. Nada foi gravado.")
    faltam = sum(x[-1] == "" for x in linhas)
    if faltam > len(linhas) / 100:
        raise SystemExit("Falta preço de marcação em mais de 1% dos minutos. Nada foi gravado.")
    colunas = [
        ("data", "data", "UTC", "Minuto de abertura do candle, no horário mundial"),
        *((n, "numero", "USDT", t.replace("dia", "minuto")) for n, _, _, t in COLUNAS[1:5]),
        ("marca_maxima", "numero", "USDT", "Maior preço de marcação do minuto"),
        ("marca_minima", "numero", "USDT", "Menor preço de marcação do minuto"),
        ("marca_fechamento", "numero", "USDT", "Último preço de marcação do minuto"),
    ]
    return linhas, colunas, {
        "nome": f"{simbolo} perpétuo, um minuto por linha, com o preço de marcação, {inicio} a {fim}",
        "origem": f"{ARQUIVOS}: klines e markPriceKlines",
        "licenca": DA_BINANCE,
        "limitacoes": f"Uma exchange só. Dentro do minuto, a ordem da máxima e da mínima também não aparece. Minutos sem preço de marcação: {faltam}",
    }


def profundidade(dias=("2025-10-09", "2025-10-10"), simbolo="BTCUSDT", ler=urllib.request.urlopen):
    """A primeira foto de cada minuto: quanto havia no livro até 1%, 2%... de distância do preço."""
    linhas = []
    for d in dias:
        fotos = {}
        for x in tabela_zip(f"{ARQUIVOS}/daily/bookDepth/{simbolo}/{simbolo}-bookDepth-{d}.zip", ler):
            fotos.setdefault(x["timestamp"], {})[int(float(x["percentage"]))] = (float(x["depth"]), float(x["notional"]))
        vistos = set()
        for hora in sorted(fotos):
            if hora[:16] in vistos or not {-1, 1} <= set(fotos[hora]):
                continue
            vistos.add(hora[:16])
            f = fotos[hora]
            linhas.append([hora[:16], *(round(f[k][1] / 1e6, 4) if k in f else "" for k in (-5, -2, -1, 1, 2, 5))])
        if len(vistos) < 1300:
            raise SystemExit(f"Só há {len(vistos)} minutos em {d}. Nada foi gravado.")
    colunas = [
        ("minuto", "data", "UTC", "Minuto da foto"),
        *((f"{'compra' if k < 0 else 'venda'}_{abs(k)}", "numero", "milhões de USDT", f"{'Compras' if k < 0 else 'Vendas'} no livro até {abs(k)}% de distância do preço") for k in (-5, -2, -1, 1, 2, 5)),
    ]
    return linhas, colunas, {
        "nome": f"Profundidade do livro do {simbolo} perpétuo, {' e '.join(dias)}",
        "origem": f"{ARQUIVOS}/daily/bookDepth",
        "licenca": DA_BINANCE,
        "limitacoes": "Uma foto por minuto, de uma exchange. Na tarde de 10/10, o lado das compras ficou travado em um valor que não combina com o preço: não use esse trecho. Não mostra ordens escondidas nem o que saiu do livro entre duas fotos",
    }


def cesta(inicio="2021-01-01", fim="2025-12-31", simbolos=None, ler=urllib.request.urlopen):
    """Quatro moedas e quatro papéis da B3 na mesma tabela. Os papéis vêm com abertura, máxima e mínima ajustadas por dividendo."""
    linhas = []
    for s in simbolos or CESTA:
        if s.endswith(".SA"):
            lote = buscar_acao(s, inicio, fim, ler)
            conferir_pregoes(lote, inicio, fim)
            lote = [[d, s[:-3], *(round(v * aj / f, 6) for v in (a, mx, mn, f)), vol] for d, a, mx, mn, f, aj, vol in lote]
        else:
            lote = buscar(s, inicio, fim, ler)
            conferir_dias(lote, inicio, fim)
            lote = [[x[0], s[:-4], *x[1:]] for x in lote]
        linhas += lote
    colunas = [
        ("data", "data", "UTC ou Brasília", "Dia do candle: horário mundial nas moedas, pregão da B3 nos papéis"),
        ("ativo", "texto", "nome", "BTC, ETH, SOL e BNB em USDT. PETR4, VALE3, ITUB4 e BOVA11 em R$"),
        *((n, "numero", "USDT ou R$", d + ". Nos papéis, ajustado por dividendo") for n, _, _, d in COLUNAS[1:5]),
        ("volume", "numero", "unidades", "Quantidade negociada no dia"),
    ]
    return linhas, colunas, {
        "nome": f"Cesta de quatro moedas e quatro papéis da B3, {inicio} a {fim}",
        "origem": f"{ENDERECO} e {YAHOO}",
        "licenca": "Moedas: " + DA_BINANCE + ". Papéis: do Yahoo Finance, sem licença para distribuir",
        "limitacoes": "Oito ativos grandes, escolhidos hoje, que continuam existindo. O preço ajustado muda quando sai dividendo novo",
    }


MERCADOS = {
    "cripto": ["BTCUSDT", "ETHUSDT", "BNBUSDT", "LTCUSDT", "XRPUSDT", "ADAUSDT"],
    "acao_br": ["PETR4.SA", "VALE3.SA", "ITUB4.SA", "BBAS3.SA", "ABEV3.SA", "WEGE3.SA"],
    "etf_br": ["BOVA11.SA", "SMAL11.SA", "IVVB11.SA"],
    "acao_eua": ["AAPL", "MSFT", "JPM", "XOM", "KO", "WMT"],
    "etf_eua": ["SPY", "QQQ", "EEM", "GLD", "TLT"],
}


def mercados(inicio="2016-01-01", fim="2025-12-31", grupos=None, ler=urllib.request.urlopen):
    """Cripto, Brasil e Estados Unidos na mesma tabela, em dez anos. Cada moeda começa quando o par abriu na exchange."""
    linhas, pedidos = [], [(g, s) for g, lista in (grupos or MERCADOS).items() for s in lista]

    def um(pedido):
        grupo, s = pedido
        if s.endswith("USDT"):
            lote = buscar(s, inicio, fim, ler)
            conferir_dias(lote, lote[0][0] if lote else inicio, fim)
            return [[x[0], s[:-4], grupo, *x[1:]] for x in lote]
        lote = buscar_acao(s, inicio, fim, ler)
        conferir_pregoes(lote, inicio, fim)
        return [[d, s.removesuffix(".SA"), grupo, *(round(v * aj / f, 6) for v in (a, mx, mn, f)), vol] for d, a, mx, mn, f, aj, vol in lote]

    with ThreadPoolExecutor(4) as fila:
        for lote in fila.map(um, pedidos):
            linhas += lote
    colunas = [
        ("data", "data", "dia do mercado", "Dia do candle: horário mundial nas moedas, pregão da bolsa nos papéis"),
        ("ativo", "texto", "nome", "Código do ativo, sem o sufixo da fonte"),
        ("grupo", "texto", "nome", "cripto, acao_br, etf_br, acao_eua ou etf_eua"),
        *((n, "numero", "USDT, R$ ou US$", d + ". Nos papéis, ajustado por dividendo") for n, _, _, d in COLUNAS[1:5]),
        ("volume", "numero", "unidades", "Quantidade negociada no dia"),
    ]
    return linhas, colunas, {
        "nome": f"Cripto, Brasil e Estados Unidos, {inicio} a {fim}",
        "origem": f"{ENDERECO} e {YAHOO}",
        "licenca": "Moedas: " + DA_BINANCE + ". Papéis: do Yahoo Finance, sem licença para distribuir",
        "limitacoes": "Ativos grandes, escolhidos hoje, que continuam existindo. Cada grupo está na sua moeda e no seu calendário. O preço ajustado muda quando sai dividendo novo",
    }


def mercados_recentes(ler=urllib.request.urlopen, hoje=None):
    """A mesma lista de `mercados`, nos últimos três anos, até ontem. É para quem acompanha um plano: baixe de novo a cada semana."""
    ontem = (hoje or datetime.now(UTC).date()) - timedelta(days=1)
    return mercados((ontem - timedelta(days=3 * 365)).isoformat(), ontem.isoformat(), ler=ler)


def ipca(inicio="2021-01-01", fim="2025-12-31", ler=urllib.request.urlopen):
    """O IPCA de cada mês, com o dia em que o IBGE publicou."""
    br = lambda d: "/".join(reversed(d.split("-")))
    us = lambda d: f"{d[5:7]}/{d[8:]}/{d[:4]}"
    ate = (date.fromisoformat(fim) + timedelta(45)).isoformat()
    with ler(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados?formato=json&dataInicial={br(inicio)}&dataFinal={br(fim)}", timeout=30) as r:
        valores = {f"{x['data'][6:]}-{x['data'][3:5]}": float(x["valor"]) for x in json.load(r)}
    with ler(f"https://servicodados.ibge.gov.br/api/v3/calendario/9256?qtd=200&de={us(inicio)}&ate={us(ate)}", timeout=30) as r:
        saiu = {}
        for x in json.load(r)["items"]:
            mes = f"{x['ano_referencia_inicio']}-{x['mes_referencia_inicio']:02d}"
            saiu[mes] = "-".join(reversed(x["data_divulgacao"][:10].split("/")))
    meses = sorted({d[:7] for d in todos_os_dias(inicio, fim)})
    faltam = [m for m in meses if m not in valores or m not in saiu]
    if faltam or any(not f"{m}-28" < saiu[m] for m in meses):
        raise SystemExit(f"Falta valor ou data de publicação: {faltam}. Nada foi gravado.")
    colunas = [
        ("mes", "data", "mês", "Primeiro dia do mês a que a inflação se refere"),
        ("ipca", "numero", "%", "Variação do IPCA no mês"),
        ("publicado_em", "data", "Brasília", "Dia em que o IBGE publicou o número, às 9h"),
    ]
    return [[f"{m}-01", valores[m], saiu[m]] for m in meses], colunas, {
        "nome": f"IPCA mensal com a data de publicação, {inicio} a {fim}",
        "origem": "Banco Central, série 433, e calendário de divulgações do IBGE",
        "licenca": "Dado público oficial. Os termos de distribuição não foram confirmados, por isso ele não vem pronto",
        "limitacoes": "A data é a do calendário do IBGE. O número do IPCA não costuma ser revisado, o que não vale para outros índices",
    }


def volatilidade_implicita(inicio="2016-01-01", fim="2025-12-31", ler=urllib.request.urlopen):
    """A volatilidade que as opções cobram: VIX (bolsa americana) e DVOL (Bitcoin), em % ao ano. O DVOL começa quando a Deribit passou a publicar."""
    vix = [x[:5] for x in buscar_acao("%5EVIX", inicio, fim, ler)]
    conferir_pregoes(vix, inicio, fim)
    ms = lambda d: int(datetime.fromisoformat(d).replace(tzinfo=UTC).timestamp() * 1000)
    dias, ate = {}, ms(fim)
    while ate is not None:
        url = f"{DERIBIT}?currency=BTC&start_timestamp={ms(inicio)}&end_timestamp={ate}&resolution=1D"
        with ler(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
            lote = json.load(r)["result"]
        for t, *valores in lote["data"]:
            dias[datetime.fromtimestamp(t / 1000, UTC).date().isoformat()] = valores
        seguinte = lote.get("continuation")
        if seguinte is not None and seguinte >= ate:
            raise SystemExit("A Deribit devolveu a mesma página duas vezes. Nada foi gravado.")
        ate = seguinte
    dvol = [[d, *dias[d]] for d in sorted(dias)]
    conferir_dias(dvol, dvol[0][0] if dvol else inicio, fim)
    colunas = [
        ("data", "data", "dia do mercado", "Pregão americano no VIX. Dia no horário mundial no DVOL"),
        ("indice", "texto", "nome", "VIX, das opções do S&P 500, ou DVOL, das opções de Bitcoin"),
        *((n, "numero", "% ao ano", d.replace("preço", "valor")) for n, _, _, d in COLUNAS[1:5]),
    ]
    return [[x[0], n, *x[1:]] for n, lote in (("VIX", vix), ("DVOL", dvol)) for x in lote], colunas, {
        "nome": f"Volatilidade implícita da bolsa americana e do Bitcoin, {inicio} a {fim}",
        "origem": f"{YAHOO}/%5EVIX e {DERIBIT}",
        "licenca": "VIX: índice da Cboe, mostrado pelo Yahoo Finance, sem licença para distribuir. DVOL: índice da Deribit. Só para uso próprio",
        "limitacoes": "Os dois olham os 30 dias seguintes. O VIX é do S&P 500, e não do fundo SPY. O DVOL só existe a partir de 2021 e vem de uma exchange",
    }


FRENCH = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp"
NEFIN = "https://nefin.com.br/nefindata/risk-factors/nefin_factors_monthly.csv"
ARQUIVO_PRONTO = "https://data.binance.vision/data/spot"
FORA = {"USDC", "TUSD", "BUSD", "USDSOLD", "USDSB", "SUSD", "USDP", "PAX", "FDUSD", "UST", "DAI", "XUSD", "USD1", "BFUSD", "USDE", "RLUSD", "USDS", "USDEB", "RWUSD", "AEUR", "EURI", "EUR", "GBP", "AUD", "BKRW", "PAXG", "XAUT", "BETH"}

# Semanas em que a moeda trocou de unidade: mil viraram uma, ou uma virou mil. O preço da semana mistura as duas contas
TROCA = {("QUICK", "2023-07-17"), ("SUN", "2021-06-14"), ("COCOS", "2021-01-18"), ("DREP", "2021-03-29")}


def tabelas_french(nome: str, ler=urllib.request.urlopen) -> dict[str, tuple[list[str], dict[str, list[float]]]]:
    """Cada tabela do arquivo, com o título: os nomes das colunas e uma linha por mês (AAAAMM) ou por ano (AAAA)."""
    with ler(urllib.request.Request(f"{FRENCH}/{nome}_CSV.zip", headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        pacote = zipfile.ZipFile(io.BytesIO(r.read()))
    tabelas, titulo, atual = {}, "", None
    for linha in pacote.read(pacote.namelist()[0]).decode("latin-1").splitlines():
        partes = [x.strip() for x in linha.split(",")]
        if linha.startswith(",") and len(partes) > 1:
            atual = tabelas.setdefault(titulo, (partes[1:], {}))
        elif atual and partes[0].isdigit() and len(partes) == len(atual[0]) + 1:
            atual[1][partes[0]] = [float(x) for x in partes[1:]]
        elif linha.strip():
            titulo, atual = linha.strip(), None
    return tabelas


def meses_entre(inicio: str, fim: str) -> list[str]:
    return sorted({d[:7] for d in todos_os_dias(f"{inicio}-01", f"{fim}-28")})


DE_FRENCH = "Biblioteca de dados de Kenneth French, aberta para consulta, com direitos de Fama e French. Só para uso próprio"


def fatores_eua(inicio="1963-07", fim="2025-12", ler=urllib.request.urlopen):
    """Os fatores publicados para as ações dos Estados Unidos, um mês por linha, em %."""
    cinco = next(iter(tabelas_french("F-F_Research_Data_5_Factors_2x3", ler).values()))[1]
    momento = next(iter(tabelas_french("F-F_Momentum_Factor", ler).values()))[1]
    volta = next(iter(tabelas_french("F-F_ST_Reversal_Factor", ler).values()))[1]
    linhas = []
    for m in meses_entre(inicio, fim):
        k = m.replace("-", "")
        if any(k not in t for t in (cinco, momento, volta)):
            raise SystemExit(f"Falta o mês {m} em um dos fatores. Nada foi gravado.")
        linhas.append([f"{m}-01", *cinco[k][:5], momento[k][0], volta[k][0], cinco[k][5]])
    colunas = [
        ("mes", "data", "mês", "Primeiro dia do mês"),
        ("mercado", "numero", "%", "Bolsa inteira menos a renda fixa de um mês (Mkt-RF)"),
        ("tamanho", "numero", "%", "Empresas pequenas menos grandes (SMB)"),
        ("valor", "numero", "%", "Empresas baratas menos caras, pelo patrimônio sobre o preço (HML)"),
        ("lucro", "numero", "%", "Empresas de lucro alto menos as de lucro baixo (RMW)"),
        ("investimento", "numero", "%", "Empresas que investem pouco menos as que investem muito (CMA)"),
        ("momentum", "numero", "%", "Quem subiu mais menos quem subiu menos, do mês 12 ao mês 2 antes (Mom)"),
        ("reversao", "numero", "%", "Quem caiu mais no último mês menos quem subiu mais (ST_Rev)"),
        ("renda_fixa", "numero", "%", "Título de um mês do governo dos Estados Unidos (RF)"),
    ]
    return linhas, colunas, {
        "nome": f"Fatores das ações dos Estados Unidos, por mês, {inicio} a {fim}",
        "origem": f"{FRENCH}: F-F_Research_Data_5_Factors_2x3, F-F_Momentum_Factor e F-F_ST_Reversal_Factor",
        "licenca": DE_FRENCH,
        "limitacoes": "Carteiras de papel, compradas e vendidas, sem custo e sem o aluguel das ações vendidas. O arquivo é refeito todo mês, e números antigos podem mudar um pouco",
    }


def setores_eua(inicio="1963-07", fim="2025-12", ler=urllib.request.urlopen):
    """As ações dos Estados Unidos em 49 setores, um mês e um setor por linha. Quem saiu da bolsa está na conta."""
    t = tabelas_french("49_Industry_Portfolios", ler)
    achar = lambda parte: next(v for k, v in t.items() if parte in k)
    (nomes, retorno), (_, empresas), (_, tamanho), (_, preco) = achar("Average Value Weighted Returns -- Monthly"), achar("Number of Firms"), achar("Average Firm Size"), achar("Sum of BE / Sum of ME")
    linhas = []
    for m in meses_entre(inicio, fim):
        k, ano = m.replace("-", ""), int(m[:4]) - (m[5:] < "07")
        if any(k not in x for x in (retorno, empresas, tamanho)) or str(ano) not in preco:
            raise SystemExit(f"Falta o mês {m}. Nada foi gravado.")
        for i, nome in enumerate(nomes):
            if retorno[k][i] > -99 and empresas[k][i] > 0:
                barato = preco[str(ano)][i]
                linhas.append([f"{m}-01", nome, retorno[k][i], int(empresas[k][i]), round(empresas[k][i] * tamanho[k][i], 2), barato if barato > -99 else ""])
    colunas = [
        ("mes", "data", "mês", "Primeiro dia do mês"),
        ("setor", "texto", "nome", "Nome curto do setor, em inglês, como na fonte"),
        ("retorno", "numero", "%", "Retorno do mês, com dividendos, com peso pelo valor de mercado"),
        ("empresas", "inteiro", "empresas", "Quantas empresas o setor tinha no mês"),
        ("tamanho", "numero", "milhões de US$", "Valor de mercado do setor, como a fonte dá para o mês"),
        ("patrimonio_preco", "numero", "razão", "Patrimônio dividido pelo valor de mercado, do fim do ano anterior. Só muda em julho, quando já era conhecido"),
    ]
    return linhas, colunas, {
        "nome": f"Os 49 setores das ações dos Estados Unidos, por mês, {inicio} a {fim}",
        "origem": f"{FRENCH}: 49_Industry_Portfolios",
        "licenca": DE_FRENCH,
        "limitacoes": "São setores, e não ações. Não dá para comprar um setor destes direto. O arquivo é refeito todo mês, e números antigos podem mudar um pouco",
    }


def fatores_brasil(inicio="2001-01", fim="2025-12", ler=urllib.request.urlopen):
    """Os fatores das ações brasileiras, calculados pelo NEFIN, da USP, um mês por linha, em %."""
    with ler(urllib.request.Request(NEFIN, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        dado = {f"{x['year']}-{int(x['month']):02d}": x for x in csv.DictReader(io.TextIOWrapper(io.BytesIO(r.read()), encoding="utf-8-sig"))}
    meses = meses_entre(inicio, fim)
    if faltam := [m for m in meses if m not in dado]:
        raise SystemExit(f"Faltam meses na fonte: {faltam[:5]}. Nada foi gravado.")
    nomes = ("Rm_minus_Rf", "SMB", "HML", "WML", "IML", "Risk_Free")
    colunas = [
        ("mes", "data", "mês", "Primeiro dia do mês"),
        ("mercado", "numero", "%", "Bolsa brasileira menos a renda fixa"),
        ("tamanho", "numero", "%", "Empresas pequenas menos grandes (SMB)"),
        ("valor", "numero", "%", "Empresas baratas menos caras (HML)"),
        ("momentum", "numero", "%", "Quem subiu mais menos quem subiu menos (WML)"),
        ("iliquidez", "numero", "%", "Difíceis de negociar menos fáceis de negociar (IML)"),
        ("renda_fixa", "numero", "%", "Taxa sem risco do mês"),
    ]
    return [[f"{m}-01", *(round(100 * float(dado[m][n]), 6) for n in nomes)] for m in meses], colunas, {
        "nome": f"Fatores das ações brasileiras, por mês, {inicio} a {fim}",
        "origem": f"{NEFIN}, versão com peso pelo valor de mercado",
        "licenca": "NEFIN, da Universidade de São Paulo, aberto para consulta. Os termos de distribuição não foram confirmados",
        "limitacoes": "Carteiras de papel, compradas e vendidas, sem custo e sem o aluguel das ações vendidas. A bolsa brasileira tem poucas empresas, e a versão com pesos iguais dá números bem diferentes",
    }


def moedas_semana(inicio="2018-01-01", fim="2025-12-28", ler=urllib.request.urlopen):
    """Todas as moedas que já tiveram par com USDT na Binance, uma semana por linha, com as que saíram."""
    ms = lambda d, mais=0: int((datetime.fromisoformat(d).replace(tzinfo=UTC) + timedelta(mais)).timestamp() * 1000)
    with ler(f"{ENDERECO.removesuffix('klines')}exchangeInfo", timeout=60) as r:
        pares = {x["baseAsset"]: x["status"] for x in json.load(r)["symbols"] if x["quoteAsset"] == "USDT"}
    alavancado = lambda b: any(b.endswith(f) and (b[: -len(f)] in pares or not b[: -len(f)]) for f in ("UP", "DOWN", "BULL", "BEAR"))
    moedas = sorted(b for b in pares if b not in FORA and not alavancado(b))

    def uma(moeda):
        for tentativa in range(4):
            try:
                with ler(f"{ENDERECO}?symbol={urllib.parse.quote(moeda)}USDT&interval=1w&startTime={ms(inicio)}&endTime={ms(fim, 1) - 1}&limit=1000", timeout=30) as r:
                    lote = json.load(r)
                break
            except Exception:
                if tentativa == 3:
                    raise SystemExit(f"A fonte não respondeu para {moeda}. Nada foi gravado. Tente de novo em alguns minutos.") from None
                time.sleep(2 + 3 * tentativa)
        linhas, nome, vez, antes = [], moeda, 1, None
        for c in lote:
            t, abre, fecha = c[0], float(c[1]), float(c[4])
            semana = datetime.fromtimestamp(t / 1000, UTC).date().isoformat()
            if (moeda, semana) in TROCA or float(c[7]) < 1000:
                continue
            # O mesmo código com outro preço de uma semana para a outra é outra moeda, ou a mesma com outra conta de unidades
            if antes and (t - antes[0] > 7 * 86_400_000 or not 1 / 3 < abre / antes[1] < 3):
                vez += 1
                nome = f"{moeda}-{vez}"
            linhas.append([semana, nome, abre, fecha, round(float(c[7]), 2)])
            antes = (t, fecha)
        return linhas

    with ThreadPoolExecutor(24) as fila:
        linhas = [x for lote in fila.map(uma, moedas) for x in lote]
    colunas = [
        ("semana", "data", "UTC", "Segunda-feira em que a semana começa"),
        ("moeda", "texto", "nome", "Código da moeda. O final -2 ou -3 marca um código que voltou com outro preço"),
        ("abertura", "numero", "USDT", "Primeiro preço da semana"),
        ("fechamento", "numero", "USDT", "Último preço da semana. Na última linha de uma moeda, é o preço no dia em que ela saiu"),
        ("volume", "numero", "USDT", "Valor negociado na semana"),
    ]
    return linhas, colunas, {
        "nome": f"Todas as moedas com par em USDT na Binance, por semana, {inicio} a {fim}",
        "origem": f"{ENDERECO} e exchangeInfo, com os pares que já saíram",
        "licenca": DA_BINANCE,
        "limitacoes": "Só as moedas que esta exchange aceitou: as que morreram sem chegar nela não estão. Ficaram de fora moedas presas ao dólar, a outras moedas e ao ouro, e os produtos alavancados. A semana em que uma moeda trocou de unidade foi retirada. Sair da exchange não é valer zero: a moeda pode seguir em outro lugar",
    }


def btc_minuto(mes="2025-10", simbolo="BTCUSDT", ler=urllib.request.urlopen):
    """Um mês do Bitcoin, minuto a minuto, com a parte comprada por quem teve pressa."""
    nomes = ("t", "a", "mx", "mn", "f", "v", "fim", "vq", "n", "compra", "compraq", "x")
    with ler(f"{ARQUIVO_PRONTO}/monthly/klines/{simbolo}/1m/{simbolo}-1m-{mes}.zip", timeout=60) as r:
        pacote = zipfile.ZipFile(io.BytesIO(r.read()))
    linhas = []
    for x in csv.DictReader(io.TextIOWrapper(pacote.open(pacote.namelist()[0]), encoding="utf-8"), nomes):
        if x["t"].isdigit():
            s = int(x["t"]) / (1e6 if len(x["t"]) > 14 else 1e3)
            linhas.append([datetime.fromtimestamp(s, UTC).strftime("%Y-%m-%d %H:%M"), *(float(x[k]) for k in ("a", "mx", "mn", "f", "v", "compra")), int(x["n"])])
    m0 = datetime.fromisoformat(f"{mes}-01")
    if len(linhas) < 28 * 1440 or [x[0] for x in linhas] != [(m0 + timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M") for i in range(len(linhas))]:
        raise SystemExit("Falta, sobra ou repete algum minuto. Nada foi gravado.")
    colunas = [
        ("data", "data", "UTC", "Minuto, no horário mundial"),
        *((n, "numero", "USDT", d.replace("dia", "minuto")) for n, _, _, d in COLUNAS[1:5]),
        ("volume", "numero", "BTC", "Quantidade negociada no minuto"),
        ("compras", "numero", "BTC", "Parte do volume em que quem comprou teve pressa"),
        ("negocios", "inteiro", "negócios", "Quantos negócios saíram no minuto"),
    ]
    return linhas, colunas, {
        "nome": f"{simbolo}, um candle por minuto, {mes}",
        "origem": f"{ARQUIVO_PRONTO}/monthly/klines",
        "licenca": DA_BINANCE,
        "limitacoes": "Uma exchange só e um mês só, com a queda de 10/10/2025 dentro. O candle não mostra o livro: não diz quanto havia em cada preço, nem o lugar na fila",
    }


def dash_topo(dia="2024-03-04", simbolo="DASHUSDT", ler=urllib.request.urlopen):
    """O topo do livro no fim de cada segundo, com o fluxo de ordens e os negócios daquele segundo."""
    fotos = tabela_zip(f"{ARQUIVOS}/daily/bookTicker/{simbolo}/{simbolo}-bookTicker-{dia}.zip", ler)
    negocios = tabela_zip(f"{ARQUIVOS}/daily/aggTrades/{simbolo}/{simbolo}-aggTrades-{dia}.zip", ler)
    zero = int(datetime.fromisoformat(dia).replace(tzinfo=UTC).timestamp()) * 1000
    segundo = lambda ms: (int(ms) - zero) // 1000
    topo, fluxo, compras, vendas = {}, {}, {}, {}
    antes = None
    for x in fotos:
        s = segundo(x["transaction_time"])
        agora = tuple(float(x[k]) for k in ("best_bid_price", "best_bid_qty", "best_ask_price", "best_ask_qty"))
        if antes:
            (pb, qb, pa, qa), (b, v, a, w) = antes, agora
            soma = v * (b >= pb) - qb * (b <= pb) - w * (a <= pa) + qa * (a >= pa)
            fluxo[s] = fluxo.get(s, 0.0) + soma
        topo[s], antes = agora, agora
    for x in negocios:
        lado = vendas if x["is_buyer_maker"] == "true" else compras
        s = segundo(x["transact_time"])
        lado[s] = lado.get(s, 0.0) + float(x["quantity"])
    linhas, ultimo = [], None
    for s in range(86400):
        ultimo = topo.get(s, ultimo)
        if ultimo:
            linhas.append([s, *ultimo, *(round(d.get(s, 0.0), 3) for d in (fluxo, compras, vendas))])
    if len(linhas) < 86000 or any(x[1] >= x[3] for x in linhas):
        raise SystemExit("Falta parte do dia, ou a compra passou da venda. Nada foi gravado.")
    colunas = [
        ("segundo", "inteiro", "segundos", "Segundos desde a meia-noite, no horário mundial"),
        ("compra", "numero", "USDT", "Melhor preço de compra no fim do segundo"),
        ("qtd_compra", "numero", "DASH", "Quantidade nesse preço"),
        ("venda", "numero", "USDT", "Melhor preço de venda no fim do segundo"),
        ("qtd_venda", "numero", "DASH", "Quantidade nesse preço"),
        ("fluxo", "numero", "DASH", "Fluxo de ordens do segundo no topo do livro: o que entrou para comprar menos o que entrou para vender"),
        ("compras", "numero", "DASH", "Negócios do segundo em que quem comprou teve pressa"),
        ("vendas", "numero", "DASH", "Negócios do segundo em que quem vendeu teve pressa"),
    ]
    return linhas, colunas, {
        "nome": f"Topo do livro do perpétuo {simbolo}, segundo a segundo, {dia}",
        "origem": f"{ARQUIVOS}/daily, pastas bookTicker e aggTrades",
        "licenca": DA_BINANCE,
        "limitacoes": "Um dia só, de um contrato pequeno. Só o melhor preço de cada lado. O arquivo não diz quem mandou cada ordem",
    }


def ltc_negocios(dia="2025-10-08", simbolo="LTCUSDT", ler=urllib.request.urlopen):
    """Cada negócio de um dia, com a hora em segundos e o lado de quem teve pressa."""
    with ler(f"{ARQUIVO_PRONTO}/daily/aggTrades/{simbolo}/{simbolo}-aggTrades-{dia}.zip", timeout=60) as r:
        pacote = zipfile.ZipFile(io.BytesIO(r.read()))
    zero = datetime.fromisoformat(dia).replace(tzinfo=UTC).timestamp()
    linhas = []
    for x in csv.reader(io.TextIOWrapper(pacote.open(pacote.namelist()[0]), encoding="utf-8")):
        if x[0].isdigit():
            hora = int(x[5]) / (1e6 if len(x[5]) > 14 else 1e3) - zero
            linhas.append([round(hora, 6), float(x[1]), float(x[2]), "venda" if x[6].lower() == "true" else "compra"])
    if len(linhas) < 1000 or any(a[0] > b[0] for a, b in zip(linhas, linhas[1:])) or linhas[-1][0] >= 86400:
        raise SystemExit("Os negócios vieram fora de ordem ou de outro dia. Nada foi gravado.")
    colunas = [
        ("segundo", "numero", "segundos", "Segundos desde a meia-noite, no horário mundial"),
        ("preco", "numero", "USDT", "Preço do negócio"),
        ("quantidade", "numero", "LTC", "Quantidade negociada"),
        ("agressor", "texto", "compra ou venda", "Lado de quem teve pressa"),
    ]
    return linhas, colunas, {
        "nome": f"Negócios de {simbolo}, um por linha, {dia}",
        "origem": f"{ARQUIVO_PRONTO}/daily/aggTrades",
        "licenca": DA_BINANCE,
        "limitacoes": "Um dia só. A fonte junta em uma linha os negócios da mesma ordem com pressa, no mesmo preço",
    }


COINBASE = "https://api.exchange.coinbase.com/products"


def coinbase_minuto(inicio="2025-10-08", fim="2025-10-12", ler=urllib.request.urlopen):
    """Bitcoin e USDT em dólar na Coinbase, minuto a minuto. Minuto sem negócio fica de fora."""

    def pedaco(pedido):
        produto, t0 = pedido
        t1 = t0 + timedelta(minutes=299)
        url = f"{COINBASE}/{produto}/candles?granularity=60&start={t0:%Y-%m-%dT%H:%M:%SZ}&end={t1:%Y-%m-%dT%H:%M:%SZ}"
        for tentativa in range(5):
            try:
                with ler(urllib.request.Request(url, headers={"User-Agent": "muzilab"}), timeout=30) as r:
                    return {datetime.fromtimestamp(x[0], UTC): x for x in json.load(r)}
            except Exception:
                time.sleep(1 + tentativa)
        raise SystemExit("A fonte não respondeu. Nada foi gravado. Tente de novo em alguns minutos.")

    a, b = (datetime.fromisoformat(d).replace(tzinfo=UTC) for d in (inicio, fim))
    partes = [a + timedelta(minutes=300 * i) for i in range(((b - a).days + 1) * 1440 // 300 + 1)]
    fim_do_dia = b + timedelta(days=1)
    velas = {}
    with ThreadPoolExecutor(3) as fila:
        for produto in ("BTC-USD", "USDT-USD"):
            velas[produto] = {}
            for lote in fila.map(pedaco, [(produto, t) for t in partes if t < fim_do_dia]):
                velas[produto].update(lote)
    btc, usdt = velas["BTC-USD"], velas["USDT-USD"]
    linhas = [[f"{t:%Y-%m-%d %H:%M}", btc[t][3], btc[t][4], btc[t][5], usdt[t][4]] for t in sorted(btc) if t in usdt and t < fim_do_dia]
    if len(linhas) < 0.9 * (fim_do_dia - a).total_seconds() / 60:
        raise SystemExit("Faltam minutos demais na fonte. Nada foi gravado.")
    colunas = [
        ("data", "data", "UTC", "Minuto, no horário mundial"),
        ("abertura", "numero", "US$", "Primeiro preço do Bitcoin em dólar no minuto"),
        ("fechamento", "numero", "US$", "Último preço do Bitcoin em dólar no minuto"),
        ("volume", "numero", "BTC", "Quantidade negociada no minuto"),
        ("usdt", "numero", "US$", "Último preço de 1 USDT em dólar no minuto"),
    ]
    return linhas, colunas, {
        "nome": f"Bitcoin e USDT na Coinbase, um candle por minuto, {inicio} a {fim}",
        "origem": COINBASE,
        "licenca": "Da Coinbase, sem licença para distribuir. Só para uso próprio",
        "limitacoes": "Cinco dias, com a queda de 10/10/2025 dentro. Minuto sem negócio em um dos dois pares fica de fora. O último preço do minuto pode ter alguns segundos de atraso",
    }


PARES = {
    "petroleo": ["XOM", "CVX", "COP", "OXY", "SLB", "HAL"],
    "bancos": ["JPM", "BAC", "WFC", "C", "GS", "MS"],
    "consumo": ["KO", "PEP", "PG", "CL", "KMB", "GIS"],
    "eletricas": ["DUK", "SO", "AEP", "XEL", "D", "ED"],
    "varejo": ["WMT", "TGT", "COST", "HD", "LOW", "KR"],
    "fundos": ["EWA", "EWC", "GLD", "GDX", "SPY", "IVV"],
}


def pares(inicio="2010-01-01", fim="2025-12-31", grupos=None, ler=urllib.request.urlopen):
    """Trinta ações de cinco setores e seis fundos dos Estados Unidos. Só o fechamento, ajustado por dividendo."""
    pedidos = [(g, s) for g, lista in (grupos or PARES).items() for s in lista]

    def um(pedido):
        grupo, s = pedido
        lote = buscar_acao(s, inicio, fim, ler)
        conferir_pregoes(lote, inicio, fim)
        return [[x[0], s, grupo, x[5]] for x in lote]

    with ThreadPoolExecutor(4) as fila:
        linhas = [linha for lote in fila.map(um, pedidos) for linha in lote]
    colunas = [
        ("data", "data", "pregão", "Dia de negócio na bolsa americana"),
        ("ativo", "texto", "nome", "Código do papel"),
        ("grupo", "texto", "nome", "petroleo, bancos, consumo, eletricas, varejo ou fundos"),
        ("fechamento", "numero", "US$", "Último preço do dia, ajustado por dividendo e desdobramento"),
    ]
    return linhas, colunas, {
        "nome": f"Ações de cinco setores e seis fundos dos Estados Unidos, {inicio} a {fim}",
        "origem": YAHOO,
        "licenca": "Do Yahoo Finance, sem licença para distribuir. Só para uso próprio",
        "limitacoes": "Empresas grandes, escolhidas hoje, que continuam existindo. O preço ajustado muda quando sai dividendo novo",
    }


ESPECIAIS = {
    "btc-1m-2025-10": (btc_minuto, True),
    "btc-coinbase-1m-2025-10": (coinbase_minuto, True),
    "btc-perpetuo-1d-2023-2025": (perpetuo, True),
    # O livro Stops e Alvos separa os anos: estes são os de explorar
    "btc-perpetuo-1h-2020-2023": (lambda: perpetuo_horas("2020-01-01", "2023-12-31"), True),
    "btc-perpetuo-1h-2024-2025": (lambda: perpetuo_horas("2024-01-01", "2025-12-31"), True),
    "eth-perpetuo-1h-2024-2025": (lambda: perpetuo_horas("2024-01-01", "2025-12-31", "ETHUSDT"), True),
    "sol-perpetuo-1h-2024-2025": (lambda: perpetuo_horas("2024-01-01", "2025-12-31", "SOLUSDT"), True),
    # O cofre: só no capítulo 16, e uma vez
    "btc-cofre-1h-2026": (lambda: perpetuo_horas("2026-01-01", "2026-11-30"), True),
    "btc-perpetuo-1m-2023": (lambda: perpetuo_minutos("2023-01-01", "2023-12-31"), True),
    "btc-perpetuo-1m-2025-10": (lambda: perpetuo_minutos("2025-10-01", "2025-10-31"), True),
    "btc-profundidade-2025-10": (profundidade, True),
    "cesta-1d-2021-2025": (cesta, True),
    "dash-topo-1s-2024-03-04": (dash_topo, True),
    "fatores-brasil-2001-2025": (fatores_brasil, False),
    "fatores-eua-1963-2025": (fatores_eua, False),
    "ipca-2021-2025": (ipca, False),
    "ltc-negocios-2025-10-08": (ltc_negocios, True),
    "mercados-1d-2016-2025": (mercados, True),
    "mercados-recentes": (mercados_recentes, True),
    "moedas-semana-2018-2025": (moedas_semana, False),
    "pares-1d-2010-2025": (pares, True),
    "setores-eua-1963-2025": (setores_eua, False),
    "volatilidade-implicita-1d-2016-2025": (volatilidade_implicita, False),
}


def baixar_especial(nome: str) -> None:
    funcao, vies = ESPECIAIS[nome]
    linhas, colunas, extra = funcao()
    pasta = PASTA / nome
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "tabela.csv"
    with arquivo.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows([[c[0] for c in colunas], *linhas])
    ficha = {
        "versao": "1.0",
        "criado_em": date.today().isoformat(),
        **extra,
        "origem": f"{extra['origem']}, coletado em {date.today().isoformat()}",
        "pode_distribuir": "nao",
        "arquivo": arquivo.name,
        "sha256": hashlib.sha256(arquivo.read_bytes()).hexdigest(),
        "linhas": len(linhas),
        "colunas": [dict(zip(("nome", "tipo", "unidade", "descricao"), c)) for c in colunas],
        "vies_de_sobrevivencia": vies,
    }
    (pasta / "ficha.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(linhas)} linhas gravadas em {pasta}")


def do_aluno(nome: str) -> tuple | None:
    """Um dado escolhido por você: `meu-ethusdt-1h-2021-2025` ou `meu-mglu3.sa-1d-2018-2025`. Quem não termina em USDT vem do Yahoo."""
    achou = re.fullmatch(r"meu-([a-z0-9.^=]{2,20})-(1d|1h)-(\d{4})-(\d{4})", nome)
    if not achou:
        return None
    simbolo, prazo, a, b = achou[1].upper(), achou[2], achou[3], achou[4]
    if a > b or date(int(b), 12, 31) >= date.today():
        raise SystemExit("Use anos já terminados, do mais antigo para o mais novo.")
    if prazo == "1h" and not simbolo.endswith("USDT"):
        raise SystemExit("Candles de uma hora, só para par da Binance que termina em USDT.")
    return simbolo, f"{a}-01-01", f"{b}-12-31", *(["1h"] if prazo == "1h" else [])


def com_paciencia(fazer, esperas=(5, 20, 40)) -> None:
    """Site que recusa ou não responde quase sempre volta logo. Espera, tenta de novo e, se não der, explica."""
    for espera in (*esperas, None):
        try:
            return fazer()
        except urllib.error.HTTPError as erro:
            motivo, definitivo = f"recusou o pedido (código {erro.code})", erro.code in (401, 403, 404, 451)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            motivo, definitivo = "não respondeu", False
        if definitivo or espera is None:
            raise SystemExit(f"O site de onde vem este dado {motivo}. Nada foi gravado. Confira o nome do dado e a sua internet, espere alguns minutos e rode de novo.")
        print(f"O site {motivo}. Nova tentativa em {espera} segundos.", flush=True)
        time.sleep(espera)


def main() -> None:
    """Um dado ou vários, um depois do outro: `python dados/baixar.py btc-1d-2021-2025 petr4-1d-2021-2025`."""
    for nome in sys.argv[1:] or [""]:
        com_paciencia(lambda nome=nome: baixar(nome))


def baixar(nome: str) -> None:
    if nome in ESPECIAIS:
        return baixar_especial(nome)
    pedido = CATALOGO.get(nome) or do_aluno(nome)
    if not pedido:
        raise SystemExit("Diga qual dado baixar: " + ", ".join([*CATALOGO, *ESPECIAIS]) + ". Para outro ativo, use meu-ATIVO-PRAZO-ANO-ANO, como meu-ethusdt-1h-2021-2025")
    simbolo, inicio, fim, *hora = pedido
    acao = not simbolo.endswith("USDT")
    meu = nome not in CATALOGO
    colunas = COLUNAS_ACAO if acao else COLUNAS_HORA if hora else COLUNAS
    linhas = (buscar_acao if acao else buscar_horas if hora else buscar)(simbolo, inicio, fim)
    if not linhas:
        raise SystemExit("A fonte não devolveu nada. Confira o código do ativo e os anos.")
    # No dado do catálogo, qualquer buraco para tudo. No seu, o buraco fica, e contar o que falta é parte do trabalho.
    if not meu:
        (conferir_pregoes if acao else conferir_horas if hora else conferir_dias)(linhas, inicio, fim)
    pasta = PASTA / nome
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "candles.csv"
    with arquivo.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows([[c[0] for c in colunas], *linhas])
    ficha = {
        "nome": f"{simbolo}, candles de {"uma hora" if hora else "um dia"}, {inicio} a {fim}",
        "versao": "1.0",
        "criado_em": date.today().isoformat(),
        "origem": f"{YAHOO if acao else ENDERECO}, {simbolo}, coletado em {date.today().isoformat()}",
        "licenca": "Dado de terceiros, mostrado pelo Yahoo Finance, sem licença para distribuir. Só para uso próprio"
        if acao
        else "CC BY-NC-SA 4.0, sem uso comercial. Termos: https://data.binance.vision/Binance_Vision-Terms_of_Use.pdf",
        "pode_distribuir": "nao",
        "arquivo": arquivo.name,
        "sha256": hashlib.sha256(arquivo.read_bytes()).hexdigest(),
        "linhas": len(linhas),
        "colunas": [dict(zip(("nome", "tipo", "unidade", "descricao"), c)) for c in colunas],
        "limitacoes": "Não é a fonte oficial, que é a B3. O preço ajustado muda quando sai dividendo novo. Dia sem preço na fonte fica de fora"
        if acao
        else "Uma exchange só, em USDT e não em dólar. O dia fecha às 21h de Brasília. O volume não é o do mercado inteiro",
        "vies_de_sobrevivencia": True,
    }
    if meu:
        ficha["limitacoes"] += ". Ninguém conferiu faltas e repetições: conte você"
        if acao and not simbolo.endswith(".SA"):
            ficha["limitacoes"] = "Não é a fonte oficial. O preço ajustado muda quando sai dividendo novo. Ninguém conferiu faltas e repetições: conte você"
            for coluna in ficha["colunas"]:
                coluna["unidade"] = {"R$": "moeda da bolsa", "Brasília": "dia do pregão"}.get(coluna["unidade"], coluna["unidade"])
    (pasta / "ficha.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(linhas)} {"pregões gravados" if acao else "horas gravadas" if hora else "dias gravados"} em {pasta}")


if __name__ == "__main__":
    main()
