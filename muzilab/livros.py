"""Grava o livro de duas corretoras ao mesmo tempo, sem chave, e inventa um livro em que a resposta é conhecida."""

import csv
import http.client
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

BINANCE, KRAKEN = "data-api.binance.vision", "api.kraken.com"
PARES = {
    "BTC": ("BTCUSDT", "XBTUSD"), "ETH": ("ETHUSDT", "ETHUSD"), "SOL": ("SOLUSDT", "SOLUSD"),
    "XRP": ("XRPUSDT", "XRPUSD"), "LTC": ("LTCUSDT", "LTCUSD"), "DOGE": ("DOGEUSDT", "XDGUSD"),
}
FAIXA = 0.001  # guarda só o que está a até 0,1% do preço do meio
COLUNAS = {
    "livro": ["foto", "praca", "lado", "preco", "quantidade"],
    "fotos": ["foto", "praca", "pedida", "chegou", "certo", "cobriu", "problema"],
    "negocios": ["praca", "numero", "hora", "lado", "preco", "quantidade"],
    "cambio": ["foto", "usdt_em_dolar"],
}


class _Linha:
    """Uma ligação que fica aberta. Abrir de novo a cada foto levaria mais tempo do que a foto."""

    def __init__(self, casa: str):
        self.casa, self.rede = casa, None

    def pede(self, caminho: str):
        try:
            self.rede = self.rede or http.client.HTTPSConnection(self.casa, timeout=8)
            self.rede.request("GET", caminho, headers={"User-Agent": "muzilab"})
            r = self.rede.getresponse()
            corpo = r.read()
            if r.status != 200:
                raise OSError(f"resposta {r.status}")
            dado = json.loads(corpo)
            if self.casa == KRAKEN:
                if dado["error"]:
                    raise OSError("; ".join(dado["error"])[:60])
                return dado["result"]
            return dado
        except Exception:
            if self.rede:
                self.rede.close()
            self.rede = None
            raise


def _perto(compras, vendas):
    """Fica com os preços perto do meio e diz se a resposta alcançou o fim da faixa."""
    lados = {"compra": [(float(x[0]), float(x[1])) for x in compras], "venda": [(float(x[0]), float(x[1])) for x in vendas]}
    meio = (lados["compra"][0][0] + lados["venda"][0][0]) / 2
    cobriu = lados["compra"][-1][0] <= meio * (1 - FAIXA) and lados["venda"][-1][0] >= meio * (1 + FAIXA)
    return [(lado, p, q) for lado, linhas in lados.items() for p, q in linhas if abs(p / meio - 1) <= FAIXA], cobriu


def _foto(linha, praca, par):
    pedida = time.time()
    try:
        if praca == "binance":
            d = linha.pede(f"/api/v3/depth?symbol={par}&limit=1000")
        else:
            d = next(iter(linha.pede(f"/0/public/Depth?pair={par}&count=500").values()))
        niveis, cobriu = _perto(d["bids"], d["asks"])
        return pedida, time.time(), niveis, cobriu, ""
    except Exception as e:  # rede, site ou resposta estranha: tudo vira linha no registro, nunca silêncio
        return pedida, time.time(), [], False, f"{type(e).__name__}: {e}"[:90]


def gravar(moeda: str, minutos: float, pasta: str | Path, cada: float = 2.0, linhas=_Linha) -> Path:
    """Tira uma foto dos dois livros a cada `cada` segundos e guarda também os negócios e o câmbio do USDT.

    Rodar de novo na mesma pasta continua de onde parou. Foto que falha fica registrada como falha."""
    pasta, (par_b, par_k) = Path(pasta), PARES[moeda]
    pasta.mkdir(parents=True, exist_ok=True)
    feitas = pd.read_csv(pasta / "fotos.csv")["foto"].max() + 1 if (pasta / "fotos.csv").exists() else 0
    abertos = {}
    for nome, colunas in COLUNAS.items():
        novo = not (pasta / f"{nome}.csv").exists()
        abertos[nome] = (pasta / f"{nome}.csv").open("a", newline="", encoding="utf-8")
        if novo:
            csv.writer(abertos[nome]).writerow(colunas)
    escreve = {nome: csv.writer(f) for nome, f in abertos.items()}
    casas = {"binance": linhas(BINANCE), "kraken": linhas(KRAKEN)}
    outras = {"binance": linhas(BINANCE), "kraken": linhas(KRAKEN)}
    proximo = {"binance": None, "kraken": None}

    def negocios(praca):
        if praca == "binance":
            de = f"&fromId={proximo[praca]}&limit=1000" if proximo[praca] else "&limit=1"
            r = outras[praca].pede(f"/api/v3/aggTrades?symbol={par_b}{de}")
            proximo[praca] = r[-1]["a"] + 1 if r else proximo[praca]
            return [(praca, x["a"], x["T"] / 1000, "venda" if x["m"] else "compra", x["p"], x["q"]) for x in r]
        de = f"&since={proximo[praca]}" if proximo[praca] else "&count=1"
        r = outras[praca].pede(f"/0/public/Trades?pair={par_k}{de}")
        proximo[praca] = r.pop("last")
        return [(praca, x[6], x[2], {"b": "compra", "s": "venda"}[x[3]], x[0], x[1]) for x in next(iter(r.values()))]

    inicio, total = time.time(), int(minutos * 60 / cada)
    try:
        with ThreadPoolExecutor(4) as grupo:
            for i in range(total):
                time.sleep(max(0, inicio + i * cada - time.time()))
                foto = int(feitas + i)
                pedidos = {"binance": grupo.submit(_foto, casas["binance"], "binance", par_b), "kraken": grupo.submit(_foto, casas["kraken"], "kraken", par_k)}
                extras = [grupo.submit(negocios, p) for p in casas] if i % 5 == 0 else []
                for praca, pedido in pedidos.items():
                    pedida, chegou, niveis, cobriu, problema = pedido.result()
                    escreve["fotos"].writerow([foto, praca, round(pedida, 3), round(chegou, 3), int(not problema), int(cobriu), problema])
                    escreve["livro"].writerows([foto, praca, *n] for n in niveis)
                for extra in extras:
                    try:
                        escreve["negocios"].writerows(extra.result())
                    except Exception as e:
                        escreve["fotos"].writerow([foto, "negócios", round(time.time(), 3), round(time.time(), 3), 0, 0, f"{type(e).__name__}: {e}"[:90]])
                if i % 15 == 7:
                    try:
                        r = next(iter(outras["kraken"].pede("/0/public/Depth?pair=USDTUSD&count=1").values()))
                        escreve["cambio"].writerow([foto, (float(r["asks"][0][0]) + float(r["bids"][0][0])) / 2])
                    except Exception as e:
                        escreve["fotos"].writerow([foto, "câmbio", round(time.time(), 3), round(time.time(), 3), 0, 0, f"{type(e).__name__}: {e}"[:90]])
                if i % 30 == 0:
                    for f in abertos.values():
                        f.flush()
                    print(f"{datetime.now(UTC):%H:%M:%S} UTC  foto {i + 1} de {total}", flush=True)
    finally:
        for f in abertos.values():
            f.close()
    return pasta


def carregar(pasta: str | Path) -> dict:
    """Abre uma gravação: `fotos`, `negocios`, `cambio` (um por foto) e `livro[praca][foto] = {(lado, preço): quantidade}`."""
    pasta = Path(pasta)
    if not (pasta / "fotos.csv").exists():
        raise FileNotFoundError(f"não há gravação em {pasta}. Rode a célula que grava, ou confira o nome da pasta")
    t = {nome: pd.read_csv(pasta / f"{nome}.csv") for nome in COLUNAS}
    livro = {"binance": {}, "kraken": {}}
    for (praca, foto), linhas in t["livro"].groupby(["praca", "foto"], sort=False):
        livro[praca][int(foto)] = dict(zip(zip(linhas["lado"], linhas["preco"], strict=True), linhas["quantidade"], strict=True))
    todas = range(int(t["fotos"]["foto"].max()) + 1)
    cambio = t["cambio"].drop_duplicates("foto").set_index("foto")["usdt_em_dolar"].reindex(todas).ffill().bfill()
    return {"fotos": t["fotos"], "negocios": t["negocios"].drop_duplicates(["praca", "numero"]), "cambio": cambio, "livro": livro}
