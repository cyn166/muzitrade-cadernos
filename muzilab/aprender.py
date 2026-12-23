"""A tabela de entradas e respostas do livro Aprendizado de Máquina em Finanças, igual à do capítulo 1."""

import numpy as np
import pandas as pd

from .dados import abrir

RESPOSTAS = ("amanha", "retorno", "balanco")


def tabela(ativo: str, frente: int = 5) -> tuple[pd.DataFrame, list[str]]:
    """Uma linha por dia. As entradas só usam o passado. As respostas são o futuro."""
    d = abrir("baixados/mercados-1d-2016-2025")
    x = d[d["ativo"] == ativo].set_index("data")
    if x.empty:
        raise ValueError(f"Não achei o ativo {ativo!r}. Confira o nome, como em 'SPY'.")
    c = np.log(x["fechamento"])
    r = c.diff()
    t = pd.DataFrame({f"ret{k}": c.diff(k) for k in (1, 5, 20, 60, 120)})
    for k in (5, 20, 60):
        t[f"vol{k}"] = r.rolling(k).std()
    t["media"] = c - c.rolling(100).mean()
    volume = np.log(x["volume"].replace(0, np.nan))
    t["volume"] = volume - volume.rolling(20).mean()
    t["amanha"] = c.shift(-1) - c
    t["retorno"] = c.shift(-frente) - c
    t["balanco"] = np.sqrt((r**2).rolling(frente).mean().shift(-frente))
    return t.dropna(), [n for n in t if n not in RESPOSTAS]
