import numpy as np
import pandas as pd
import pytest

torch = pytest.importorskip("torch", reason="falta instalar o requisitos-redes.txt")

from muzilab import aprender, redes  # noqa: E402


def falso(n=500):
    rng = np.random.default_rng(1)
    c = 100 * np.exp(rng.normal(0, 0.01, n).cumsum())
    dias = pd.date_range("2020-01-01", periods=n)
    return pd.DataFrame({"data": dias, "ativo": "X", "fechamento": c, "volume": rng.uniform(1, 2, n)})


def test_r2_tem_as_tres_marcas():
    y = np.array([1.0, 2.0, 3.0])
    assert redes.r2(y, y) == 1
    assert redes.r2(y, np.full(3, 2.0)) == 0
    assert redes.r2(y, y[::-1]) < 0


def test_treinar_acha_a_reta_e_se_repete():
    X = torch.linspace(-1, 1, 200).reshape(-1, 1)
    y = 3 * X[:, 0] + 1
    notas = []
    for _ in range(2):
        torch.manual_seed(0)
        m = redes.treinar(torch.nn.Linear(1, 1), X, y, epocas=100, passo=0.05)
        notas.append(redes.prever(m, X))
    assert redes.r2(y, notas[0]) > 0.999
    np.testing.assert_array_equal(notas[0], notas[1])


def test_o_treino_nao_muda_quando_o_teste_muda(monkeypatch):
    d, outro = falso(), falso()
    outro.loc[outro["data"] >= "2021", "fechamento"] *= 4
    outro.loc[outro["data"] >= "2021", "volume"] *= 9
    saidas = []
    for dado in (d, outro):
        monkeypatch.setattr(redes, "abrir", lambda nome, dado=dado: dado)
        monkeypatch.setattr(aprender, "abrir", lambda nome, dado=dado: dado)
        saidas.append((*redes.sequencias("X")["treino"], *redes.tabela_do_balanco("X")[:2]))
    for a, b in zip(*saidas):
        np.testing.assert_array_equal(np.asarray(a), np.asarray(b))


def test_a_fila_termina_no_dia_da_decisao(monkeypatch):
    d = falso()
    monkeypatch.setattr(redes, "abrir", lambda nome: d)
    fila, y, simples = redes.sequencias("X", dias=10)["treino"]
    assert fila.shape[1:] == (10, 2) and len(fila) == len(y) == len(simples)
    r = np.log(d["fechamento"]).diff().dropna().to_numpy()
    # a primeira fila acaba no 60º retorno; a escala não muda a ordem nem a correlação
    assert np.corrcoef(fila[0, :, 0], r[50:60])[0, 1] == pytest.approx(1)
    assert simples[0, 0] == pytest.approx(np.log(np.sqrt((r[55:60] ** 2).mean())))
