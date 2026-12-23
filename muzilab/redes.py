"""O treino e os dados do livro de redes neurais. O código é o mesmo que o livro mostra. Pede o PyTorch."""

import numpy as np
import torch

from .aprender import tabela
from .dados import abrir

torch.set_num_threads(1)  # redes pequenas: um processador basta, e o resultado se repete


def r2(y, previsto) -> float:
    """Quanto a previsão explica. 1 é perfeito, 0 é igual a chutar a média, e negativo é pior que ela."""
    y, previsto = np.asarray(y), np.asarray(previsto)
    return float(1 - ((y - previsto) ** 2).sum() / ((y - y.mean()) ** 2).sum())


def treinar(modelo, X, y, epocas=20, passo=0.01, lote=64, freio=0.0):
    """Mostra os exemplos em lotes sorteados e ajusta os pesos, como no capítulo 3."""
    ajuste = torch.optim.Adam(modelo.parameters(), lr=passo, weight_decay=freio)
    modelo.train()
    for _ in range(epocas):
        for i in torch.randperm(len(X)).split(lote):
            ajuste.zero_grad()
            erro = ((modelo(X[i]).squeeze(-1) - y[i]) ** 2).mean()
            erro.backward()
            ajuste.step()
    return modelo.eval()


def prever(modelo, X) -> np.ndarray:
    with torch.no_grad():
        return modelo(X).squeeze(-1).numpy()


def _numero(x):
    return torch.tensor(np.asarray(x), dtype=torch.float32)


def tabela_do_balanco(ativo: str, corte: str = "2021"):
    """X e y do treino e do teste. A resposta é o log do balanço dos próximos 5 dias. A escala vem só do treino."""
    t, nomes = tabela(ativo)
    treino, teste = t[t.index < corte].iloc[:-5], t[t.index >= corte]
    m, s = treino[nomes].mean(), treino[nomes].std()
    a, b = np.log(treino["balanco"]).mean(), np.log(treino["balanco"]).std()
    partes = []
    for p in (treino, teste):
        partes += [_numero((p[nomes] - m) / s), _numero((np.log(p["balanco"]) - a) / b)]
    return partes


def sequencias(ativo: str, dias: int = 60, corte: str = "2021"):
    """Para cada dia, a fila dos últimos `dias`: o retorno e o log do tamanho dele. Mais três balanços, para a conta simples."""
    d = abrir("baixados/mercados-1d-2016-2025")
    r = np.log(d[d["ativo"] == ativo].set_index("data")["fechamento"]).diff().dropna()
    balanco = lambda k: np.log(np.sqrt((r**2).rolling(k).mean()))  # noqa: E731
    alvo = balanco(5).shift(-5)
    simples = np.stack([balanco(k) for k in (5, 20, 60)], axis=1)
    colunas = np.stack([r, np.log(r.abs() + 0.001)], axis=1)
    onde = np.arange(dias - 1, len(r) - 5)
    onde = onde[onde >= 59]
    fila = np.stack([colunas[i - dias + 1 : i + 1] for i in onde])
    y, no_treino = alvo.to_numpy()[onde], r.index[onde] < corte
    treino, teste = np.flatnonzero(no_treino)[:-5], np.flatnonzero(~no_treino)
    m, s = fila[treino].mean(axis=(0, 1)), fila[treino].std(axis=(0, 1))
    a, b = y[treino].mean(), y[treino].std()
    fila, y = _numero((fila - m) / s), _numero((y - a) / b)
    simples = simples[onde]
    return {"treino": (fila[treino], y[treino], simples[treino]), "teste": (fila[teste], y[teste], simples[teste])}
