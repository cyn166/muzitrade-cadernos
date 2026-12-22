"""Baixa um dado público para dados/baixados/ e escreve a ficha. O arquivo fica só neste computador.

    .venv/bin/python dados/baixar.py btc-1d-2021-2025
"""

import csv
import hashlib
import json
import sys
import time
import urllib.request
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

PASTA = Path(__file__).resolve().parent / "baixados"
ENDERECO = "https://data-api.binance.vision/api/v3/klines"
CATALOGO = {
    "btc-1d-2021-2025": ("BTCUSDT", "2021-01-01", "2025-12-31"),
    "eth-1d-2021-2025": ("ETHUSDT", "2021-01-01", "2025-12-31"),
    "ouro-1d-2021-2025": ("PAXGUSDT", "2021-01-01", "2025-12-31"),
}
COLUNAS = [
    ("data", "data", "UTC", "Dia do candle, que abre e fecha à meia-noite do horário mundial"),
    ("abertura", "numero", "USDT", "Primeiro preço do dia"),
    ("maxima", "numero", "USDT", "Maior preço do dia"),
    ("minima", "numero", "USDT", "Menor preço do dia"),
    ("fechamento", "numero", "USDT", "Último preço do dia"),
    ("volume", "numero", "moedas", "Quantidade negociada no par, só nesta exchange"),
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
    simbolo, inicio, fim = CATALOGO[nome]
    linhas = buscar(simbolo, inicio, fim)
    conferir_dias(linhas, inicio, fim)
    pasta = PASTA / nome
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "candles.csv"
    with arquivo.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows([[c[0] for c in COLUNAS], *linhas])
    ficha = {
        "nome": f"{simbolo}, candles de um dia, {inicio} a {fim}",
        "versao": "1.0",
        "criado_em": date.today().isoformat(),
        "origem": f"{ENDERECO}, par {simbolo}, coletado em {date.today().isoformat()}",
        "licenca": "CC BY-NC-SA 4.0, sem uso comercial. Termos: https://data.binance.vision/Binance_Vision-Terms_of_Use.pdf",
        "pode_distribuir": "nao",
        "arquivo": arquivo.name,
        "sha256": hashlib.sha256(arquivo.read_bytes()).hexdigest(),
        "linhas": len(linhas),
        "colunas": [dict(zip(("nome", "tipo", "unidade", "descricao"), c)) for c in COLUNAS],
        "limitacoes": "Uma exchange só, em USDT e não em dólar. O dia fecha às 21h de Brasília. O volume não é o do mercado inteiro",
        "vies_de_sobrevivencia": True,
    }
    (pasta / "ficha.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(linhas)} dias gravados em {pasta}")


if __name__ == "__main__":
    main()
