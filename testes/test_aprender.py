import numpy as np
import pandas as pd
import pytest

from muzilab import aprender


def falso(n=400):
    rng = np.random.default_rng(1)
    c = 100 * np.exp(rng.normal(0, 0.01, n).cumsum())
    dias = pd.date_range("2020-01-01", periods=n)
    return pd.DataFrame({"data": dias, "ativo": "X", "fechamento": c, "volume": rng.uniform(1, 2, n)})


def test_entradas_nao_mudam_quando_o_futuro_muda(monkeypatch):
    d = falso()
    monkeypatch.setattr(aprender, "abrir", lambda nome: d)
    antes, entradas = aprender.tabela("X")
    outro = d.copy()
    outro.loc[300:, "fechamento"] *= 3
    outro.loc[300:, "volume"] *= 5
    monkeypatch.setattr(aprender, "abrir", lambda nome: outro)
    depois, _ = aprender.tabela("X")
    ate = d["data"][299]
    pd.testing.assert_frame_equal(antes.loc[:ate, entradas], depois.loc[:ate, entradas])


def test_respostas_sao_o_futuro(monkeypatch):
    d = falso()
    monkeypatch.setattr(aprender, "abrir", lambda nome: d)
    t, entradas = aprender.tabela("X", frente=3)
    c = np.log(d.set_index("data")["fechamento"])
    dia = t.index[50]
    i = c.index.get_loc(dia)
    assert t.loc[dia, "retorno"] == pytest.approx(c.iloc[i + 3] - c.iloc[i])
    assert t.loc[dia, "amanha"] == pytest.approx(c.iloc[i + 1] - c.iloc[i])
    assert t.loc[dia, "balanco"] == pytest.approx(np.sqrt((c.diff().iloc[i + 1 : i + 4] ** 2).mean()))
    assert not set(aprender.RESPOSTAS) & set(entradas)


def test_ativo_que_nao_existe(monkeypatch):
    monkeypatch.setattr(aprender, "abrir", lambda nome: falso())
    with pytest.raises(ValueError, match="Não achei o ativo"):
        aprender.tabela("SPX")
