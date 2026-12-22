"""Baixa um dado público para dados/baixados/ e escreve a ficha. O arquivo fica só neste computador.

    .venv/bin/python dados/baixar.py btc-1d-2021-2025
"""

import csv
import hashlib
import json
import sys
import time
import urllib.request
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


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in CATALOGO:
        raise SystemExit("Diga qual dado baixar: " + ", ".join(CATALOGO))
    nome = sys.argv[1]
    simbolo, inicio, fim, *hora = CATALOGO[nome]
    acao = simbolo.endswith(".SA")
    colunas = COLUNAS_ACAO if acao else COLUNAS_HORA if hora else COLUNAS
    linhas = (buscar_acao if acao else buscar_horas if hora else buscar)(simbolo, inicio, fim)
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
    (pasta / "ficha.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(linhas)} {"pregões gravados" if acao else "horas gravadas" if hora else "dias gravados"} em {pasta}")


if __name__ == "__main__":
    main()
