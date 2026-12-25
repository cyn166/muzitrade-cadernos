"""Entradas e saídas do livro Stops e Alvos: a mesma entrada, seguida candle por candle.

`seguir` faz o caso simples, com stop e alvo parados. `conduzir` faz o mesmo e também move o stop e sai em partes.

O sinal nasce no fechamento de um candle, e a compra é na abertura do seguinte. Nada aqui olha para a frente.
Regra provisória: se o candle toca o stop e o alvo, vale o stop.
"""

import numpy as np
import pandas as pd

from .sorteio import sorteio

CUSTO = 0.0007  # por lado: 0,05% de taxa e 0,02% de slippage. É hipótese, e não tabela de corretora
PRAZO = 96  # candles


def atr(d: pd.DataFrame, n: int = 24) -> pd.Series:
    """Média simples da amplitude verdadeira dos últimos n candles, conhecida no fechamento."""
    ontem = d.fechamento.shift()
    amplitude = pd.concat([d.maxima - d.minima, (d.maxima - ontem).abs(), (d.minima - ontem).abs()], axis=1).max(axis=1)
    return amplitude.where(ontem.notna()).rolling(n).mean()


def pivos(d: pd.DataFrame, n: int = 12) -> pd.DataFrame:
    """O último topo e o último fundo já confirmados em cada fechamento. A confirmação chega n candles depois do extremo."""
    janela = 2 * n + 1
    topo = d.maxima.shift(n).where(d.maxima.shift(n) == d.maxima.rolling(janela).max())
    fundo = d.minima.shift(n).where(d.minima.shift(n) == d.minima.rolling(janela).min())
    return pd.DataFrame({"topo": topo.ffill(), "fundo": fundo.ffill()})


def entradas(d: pd.DataFrame, tipo: str, semente: int = 3801, prazo: int = PRAZO) -> pd.DataFrame:
    """Uma linha por entrada: `i`, o candle em que se entra na abertura, e `lado`, 1 na compra e -1 na venda."""
    c = d.fechamento
    if tipo == "sorteada":
        rng = sorteio(semente)
        lado = np.where(rng.random(len(d)) < 1 / 24, rng.choice([-1, 1], len(d)), 0)
    elif tipo == "rompimento":
        p = pivos(d)
        cima = (c > p.topo) & (c.shift() <= p.topo)
        baixo = (c < p.fundo) & (c.shift() >= p.fundo)
        # Cada topo e cada fundo valem uma vez só
        cima &= ~cima.groupby(p.topo.ne(p.topo.shift()).cumsum()).cumsum().gt(1)
        baixo &= ~baixo.groupby(p.fundo.ne(p.fundo.shift()).cumsum()).cumsum().gt(1)
        lado = np.where(cima, 1, np.where(baixo, -1, 0))
    elif tipo == "volta":
        media, a = c.rolling(48).mean(), atr(d)
        cara, barata = c > media + 3 * a, c < media - 3 * a
        lado = np.where(barata & ~barata.shift(fill_value=False), 1, np.where(cara & ~cara.shift(fill_value=False), -1, 0))
    else:
        raise ValueError("o tipo é sorteada, rompimento ou volta")
    i = np.flatnonzero(lado)
    i = i[(i >= 100) & (i + 1 + prazo <= len(d))]
    return pd.DataFrame({"i": i + 1, "lado": lado[i]}).reset_index(drop=True)


def seguir(d: pd.DataFrame, lista: pd.DataFrame, stop=None, alvo=None, prazo: int = PRAZO, custo: float = CUSTO) -> pd.DataFrame:
    """Segue cada entrada sozinha. `stop` e `alvo` são distâncias em preço: um número, uma por entrada, ou None.

    Devolve preço de entrada e de saída, motivo, candles dentro e o resultado de uma unidade, líquido, em preço e em %.
    """
    a, x, n, f = (d[k].to_numpy(float) for k in ("abertura", "maxima", "minima", "fechamento"))
    taxa = d.funding.to_numpy(float) if "funding" in d else np.zeros(len(d))
    distancia = [np.full(len(lista), np.inf) if v is None else np.broadcast_to(np.asarray(v, float), len(lista)) for v in (stop, alvo)]
    if any((v <= 0).any() or np.isnan(v).any() for v in distancia):
        raise ValueError("a distância do stop e a do alvo precisam ser maiores que zero")
    linhas = []
    for i, lado, ds, da in zip(lista.i.to_numpy(), lista.lado.to_numpy(), *distancia):
        fim = i + prazo
        if fim > len(d):
            raise ValueError("a entrada fica perto demais do fim dos dados")
        entrou = a[i]
        contra, favor = (n[i:fim], x[i:fim]) if lado > 0 else (x[i:fim], n[i:fim])
        nivel_s, nivel_a = entrou - lado * ds, entrou + lado * da
        bate_s, bate_a = lado * contra <= lado * nivel_s, lado * favor >= lado * nivel_a
        k_s = int(bate_s.argmax()) if bate_s.any() else prazo
        k_a = int(bate_a.argmax()) if bate_a.any() else prazo
        k = min(k_s, k_a, prazo - 1)
        if k_s == k_a == prazo:
            saiu, motivo = f[fim - 1], "prazo"
        elif k_s <= k_a:  # abriu além do stop: recebe a abertura, que é pior
            saiu, motivo = (min if lado > 0 else max)(nivel_s, a[i + k]), "stop"
        else:
            saiu, motivo = nivel_a, "alvo"
        pago = lado * (taxa[i + 1 : i + k + 1] * a[i + 1 : i + k + 1]).sum()
        ganho = lado * (saiu - entrou) - custo * (entrou + saiu) - pago
        linhas.append((entrou, saiu, motivo, k + 1, ganho, 100 * ganho / entrou))
    return pd.DataFrame(linhas, columns=["entrou", "saiu", "motivo", "candles", "ganho", "pct"])


def apoio(d: pd.DataFrame, lista: pd.DataFrame, n: int = 12) -> np.ndarray:
    """Na compra, o último fundo confirmado que esteja abaixo da entrada. Na venda, o último topo acima dela."""
    p, a, saida = pivos(d, n), d.abertura.to_numpy(float), []
    vistos = {}
    for lado, coluna in ((1, p.fundo), (-1, p.topo)):
        novo = coluna.notna() & (coluna != coluna.shift())
        vistos[lado] = (np.flatnonzero(novo), coluna[novo].to_numpy())
    for i, lado in zip(lista.i, lista.lado):
        onde, nivel = vistos[lado]
        antes = nivel[: np.searchsorted(onde, i)]  # confirmado até o candle i - 1
        serve = antes[lado * antes < lado * a[i]]
        saida.append(serve[-1] if len(serve) else np.nan)
    return np.array(saida)


def stop_estrutural(d: pd.DataFrame, lista: pd.DataFrame, folga: float = 0.25, minimo: float = 1, maximo: float = 10, n: int = 12) -> np.ndarray:
    """Distância até o apoio mais a folga, em ATR, presa entre o mínimo e o máximo. Sem apoio, vale o máximo."""
    a = atr(d).to_numpy()[lista.i - 1]
    crua = np.abs(d.abertura.to_numpy(float)[lista.i] - apoio(d, lista, n)) + folga * a
    return np.clip(np.where(np.isnan(crua), np.inf, crua), minimo * a, maximo * a)


def alvo_estrutural(d: pd.DataFrame, lista: pd.DataFrame, stop: np.ndarray, n: int = 12) -> np.ndarray:
    """Distância até o último topo confirmado, se ele estiver à frente. Se não, a altura da última faixa. Nunca menos de 1R."""
    p, a, lado = pivos(d, n), d.abertura.to_numpy(float)[lista.i], lista.lado.to_numpy()
    topo, fundo = p.topo.to_numpy()[lista.i - 1], p.fundo.to_numpy()[lista.i - 1]
    frente = np.where(lado > 0, topo - a, a - fundo)
    return np.maximum(np.where(frente > 0, frente, np.abs(topo - fundo)), stop)


def conduzir(d, lista, stop, alvo=None, prazo=PRAZO, custo=CUSTO, movel=None, depois=0, zero=None, parcial=None, motivo=None, desempate="stop", janela=24, n=12, folga=0.25):
    """Anda candle por candle com um stop que pode subir. Devolve o resultado de uma unidade em preço, em % e em R.

    `movel`: um número (quantos ATR abaixo do maior fechamento), "estrutura" ou uma coluna de níveis, como uma média.
    `depois`: só começa a mover quando o ganho já tocou tantos R. `zero`: em quantos R o stop vai para a entrada. `parcial`: (parte, em quantos R). `motivo`: 1, 0 ou -1 por candle;
    na compra, 1 manda sair na próxima abertura. O stop novo só vale no candle seguinte.
    """
    A, X, N, F = (d[k].to_numpy(float).tolist() for k in ("abertura", "maxima", "minima", "fechamento"))
    T = d.funding.to_numpy(float).tolist() if "funding" in d else [0.0] * len(d)
    vol = atr(d, janela).to_numpy().tolist()
    p = pivos(d, n)
    niveis = {1: p.fundo.to_numpy(), -1: p.topo.to_numpy()}
    linha = np.asarray(movel, float) if movel is not None and not isinstance(movel, (int, float, str)) else None
    sai = None if motivo is None else np.asarray(motivo)
    q = len(lista)
    ds = np.broadcast_to(np.asarray(stop, float), q)
    da = np.full(q, np.inf) if alvo is None else np.broadcast_to(np.asarray(alvo, float), q)
    if (ds <= 0).any() or np.isnan(ds).any() or (da <= 0).any() or np.isnan(da).any():
        raise ValueError("a distância do stop e a do alvo precisam ser maiores que zero")
    linhas = []
    for i, lado, r, longe in zip(lista.i.tolist(), lista.lado.tolist(), ds.tolist(), da.tolist()):
        e, nivel, meta, resto, ganho = A[i], A[i] - lado * r, A[i] + lado * longe, 1.0, -custo * A[i]
        contra, favor, melhor, k, por = 0.0, 0.0, e, i, "prazo"
        perto = e + lado * parcial[1] * r if parcial else None
        while True:
            alto, baixo = (X[k], N[k]) if lado > 0 else (N[k], X[k])
            if k > i:
                ganho -= resto * lado * T[k] * A[k]
                if sai is not None and sai[k - 1] == lado:  # o motivo acabou no fechamento anterior
                    fora, por = A[k], "motivo"
                    break
            bate = lado * baixo <= lado * nivel
            pega = lado * alto >= lado * meta
            if bate and (desempate == "stop" or not pega):
                fora, por = lado * min(lado * nivel, lado * A[k]), "stop"
                break
            if perto is not None and lado * alto >= lado * perto:
                ganho += parcial[0] * (lado * (perto - e) - custo * perto)
                resto, perto = resto - parcial[0], None
            if pega:
                fora, por = meta, "alvo"
                break
            contra, favor = max(contra, lado * (e - baixo)), max(favor, lado * (alto - e))
            if k == i + prazo - 1:
                fora = F[k]
                break
            # Daqui para baixo, tudo usa o candle que fechou e só vale no próximo
            melhor = lado * max(lado * melhor, lado * F[k])
            novo = nivel
            if linha is not None:
                novo = linha[k] if not np.isnan(linha[k]) else nivel
            elif movel == "estrutura":
                novo = niveis[lado][k] - lado * folga * vol[k]
            elif movel is not None:
                novo = melhor - lado * movel * vol[k]
            if novo == novo and lado * novo < lado * F[k] and favor >= depois * r:
                nivel = lado * max(lado * nivel, lado * novo)
            if zero is not None and favor >= zero * r:
                nivel = lado * max(lado * nivel, lado * e) if lado * F[k] > lado * e else nivel
            k += 1
        ganho += resto * (lado * (fora - e) - custo * fora)
        contra, favor = max(contra, lado * (e - fora)), max(favor, lado * (fora - e))
        linhas.append((e, fora, por, k - i + 1, ganho, 100 * ganho / e, ganho / r, contra / r, favor / r))
    return pd.DataFrame(linhas, columns=["entrou", "saiu", "motivo", "candles", "ganho", "pct", "r", "mae", "mfe"])


def dez_saidas(d, lista, pct=None, k=2.0, alvo=2.0, custo=CUSTO, desempate="stop", quais=None, janela=24, n=12, folga=0.25):
    """As dez saídas da ficha, com o resultado em R de cada uma. `pct` é a distância da S1, medida nos dados de explorar."""
    s2 = k * atr(d, janela).to_numpy()[lista.i - 1]
    preco = d.abertura.to_numpy(float)[lista.i]
    pct = np.median(s2 / preco) if pct is None else pct
    faz = lambda stop, **o: conduzir(d, lista, stop, custo=custo, desempate=desempate, janela=janela, n=n, folga=folga, **o)
    s3 = stop_estrutural(d, lista, folga=folga, n=n)
    def so_prazo():
        t = seguir(d, lista, custo=custo)
        t["r"] = t.ganho / s2
        return t
    receitas = {
        "S0": so_prazo,
        "S1": lambda: faz(pct * preco),
        "S2": lambda: faz(s2),
        "S3": lambda: faz(s3),
        "S4": lambda: faz(s2, movel=k),
        "S5": lambda: faz(s3, movel="estrutura"),
        "S6": lambda: faz(s2, alvo=alvo * s2),
        "S7": lambda: faz(s2, alvo=alvo_estrutural(d, lista, s2)),
        "S8": lambda: faz(s2, alvo=alvo * s2, parcial=(0.5, 1)),
        "S9": lambda: faz(s2, alvo=alvo * s2, zero=1),
    }
    return {nome: receitas[nome]() for nome in (quais or receitas)}


PARES = [("S2", "S0"), ("S2", "S1"), ("S3", "S2"), ("S4", "S2"), ("S5", "S3"), ("S6", "S2"), ("S7", "S6"), ("S8", "S6"), ("S9", "S6")]


def faixa(valores, grupos, certeza=0.95, vezes=4000, semente=3812):
    """Média e faixa de dúvida, sorteando grupos inteiros, como meses."""
    t = pd.DataFrame({"v": np.asarray(valores, float), "g": np.asarray(grupos)}).groupby("g").v.agg(["sum", "count"]).to_numpy()
    s = t[sorteio(semente).integers(0, len(t), (vezes, len(t)))].sum(axis=1)
    baixo, alto = np.quantile(s[:, 0] / s[:, 1], [(1 - certeza) / 2, (1 + certeza) / 2])
    return float(np.mean(valores)), float(baixo), float(alto)


def regime(d: pd.DataFrame) -> pd.DataFrame:
    """O estado do mercado em cada fechamento, só com o passado: direção de 30 dias e volatilidade contra 90 dias."""
    volta = d.fechamento / d.fechamento.shift(720) - 1
    direcao = pd.Series(np.select([volta > 0.10, volta < -0.10], ["alta", "baixa"], "lateral"), index=d.index).where(volta.notna())
    v = atr(d) / d.fechamento
    meio = v.rolling(2160).median()
    return pd.DataFrame({"direcao": direcao, "agitado": (v > meio).astype(object).where(meio.notna())})


def pela_conta(lista: pd.DataFrame, r, candles, risco: float = 0.01) -> dict:
    """Uma conta só, uma posição por vez. Entrada que chega com posição aberta é perdida."""
    conta, topo, queda, livre, feitas, curva = 1.0, 1.0, 0.0, -1, 0, []
    for i, ganho, tempo in zip(lista.i, np.asarray(r, float), candles):
        if i < livre:
            continue
        conta *= 1 + risco * ganho
        topo, livre, feitas = max(topo, conta), i + tempo, feitas + 1
        queda = max(queda, 1 - conta / topo)
        curva.append(conta)
    return {"final": conta, "queda": queda, "feitas": feitas, "perdidas": len(lista) - feitas, "curva": curva}


def vizinhos(par: tuple) -> list:
    """Os nove ajustes que a ficha manda testar em volta do parâmetro de cada comparação."""
    if par[0] in ("S3", "S5"):
        return [{"n": n, "folga": f} for n in (8, 12, 16) for f in (0, 0.25, 0.5)]
    if par[0] in ("S6", "S7", "S8", "S9"):
        return [{"k": k, "alvo": a} for k in (1.5, 2, 2.5) for a in (1.5, 2, 3)]
    return [{"k": k, "janela": j} for k in (1.5, 2, 2.5) for j in (12, 24, 48)]


def em_par(d, lista, par, contra=0, **o):
    """Diferença em R, operação por operação. Com base None, é o próprio resultado.

    `contra` é o sinal da frase testada: nos empates do candle, a saída que ela elogia fica com o pior caso.
    """
    um = lambda nome, lado: dez_saidas(d, lista, quais=[nome], desempate="alvo" if lado < 0 else "stop", **o)[nome].r.to_numpy()
    return um(par[0], contra) - (um(par[1], -contra) if par[1] else 0)


def distancia_pct(d, tipo) -> float:
    """A distância da S1: a do meio da S2, medida nos dados de explorar."""
    i = entradas(d, tipo).i
    return float(np.median(2 * atr(d).to_numpy()[i - 1] / d.abertura.to_numpy(float)[i]))


def exame(antes, depois, outros, tipo, par, cofre=None) -> dict:
    """As condições da ficha para uma comparação. A frase testada tem o sinal visto em `antes`."""
    pct = distancia_pct(antes, tipo)
    e = entradas(depois, tipo)
    sinal = int(np.sign(em_par(antes, entradas(antes, tipo), par, pct=pct).mean()))
    dif = em_par(depois, e, par, pct=pct)
    mes = depois.data.dt.strftime("%Y-%m").to_numpy()[e.i]
    media, baixo, alto = faixa(dif, mes, 1 - 0.05 / len(PARES))
    vale = lambda x: bool(sinal * x.mean() > 0)
    r = {
        "sinal": sinal, "media": media, "baixo": baixo, "alto": alto,
        "faixa": min(sinal * baixo, sinal * alto) > 0,
        "vizinhos": sum(vale(em_par(depois, e, par, pct=pct * o.get("k", 2) / 2, **o)) for o in vizinhos(par)),
        "ativos": sum(vale(em_par(x, entradas(x, tipo), par)) for x in outros),
        "custo": vale(em_par(depois, e, par, pct=pct, custo=2 * CUSTO)) and vale(em_par(depois, e, par, pct=pct, contra=sinal)),
        "sem5": vale(sinal * np.sort(sinal * dif)[:-5]),
    }
    if cofre is not None:
        x = em_par(cofre, entradas(cofre, tipo), par, pct=pct)
        r |= {"cofre": vale(x), "media_cofre": float(x.mean())}
    return r
