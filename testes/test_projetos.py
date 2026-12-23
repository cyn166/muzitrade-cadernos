"""As ferramentas dos projetos acham o defeito quando ele existe, e ficam quietas quando não existe."""

import json

import numpy as np
import pandas as pd
import pytest

from muzilab import sorteio
from muzilab.projetos import congelar, contar_problemas, pronto, sem_futuro, sem_vantagem, usar_teste_final

rg = sorteio(3)
PRECOS = pd.DataFrame({"data": pd.date_range("2024-01-01", periods=200), "fechamento": 100 * np.exp(np.cumsum(rg.normal(0, 0.02, 200)))})


def test_pronto_diz_o_que_falta(capsys):
    assert pronto(a=1, b=None)
    assert not pronto(a=1, b=..., c=...)
    assert "falta preencher: b, c" in capsys.readouterr().out


def test_sem_vantagem_acha_o_empurrao():
    x = sorteio(1).normal(0, 100, (1000, 250))
    assert sem_vantagem(x)
    assert sem_vantagem(x - 5, custo=5)
    assert not sem_vantagem(x - 5)
    assert not sem_vantagem(x + 2)


def test_conta_problemas():
    t = pd.DataFrame({"data": pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-02", "2024-01-05", "2024-01-04"]), "x": [1, None, 2, 3, 4]})
    assert contar_problemas(t, passo="1D") == {"linhas": 5, "repetidas": 1, "fora_de_ordem": 1, "vazios": 1, "faltam": 1}
    assert "faltam" not in contar_problemas(t)


def test_sem_futuro_aceita_regra_honesta():
    assert sem_futuro(lambda t: t["fechamento"] > t["fechamento"].rolling(20).mean(), PRECOS)
    assert sem_futuro(lambda t: t["fechamento"].rolling(20).max().shift(1), PRECOS)  # os vazios do começo não atrapalham


@pytest.mark.parametrize("regra", [
    lambda t: t["fechamento"].shift(-1) > t["fechamento"],
    lambda t: t["fechamento"] > t["fechamento"].mean(),
    lambda t: t["fechamento"] == t["fechamento"].rolling(5, center=True).max(),
])
def test_sem_futuro_pega_quem_espia(regra):
    assert not sem_futuro(regra, PRECOS)


def test_sem_futuro_pede_um_valor_por_linha():
    with pytest.raises(ValueError):
        sem_futuro(lambda t: t["fechamento"].tail(3), PRECOS)


def test_congelar_guarda_a_data_e_mostra_o_que_mudou(tmp_path, capsys):
    assert not congelar("p", {"pergunta": "x?", "limite": ...}, tmp_path)
    assert not (tmp_path / "p.selo.json").exists()
    assert congelar("p", {"pergunta": "x?", "limite": 5}, tmp_path)
    antes = (tmp_path / "p.selo.json").read_text()
    assert congelar("p", {"limite": 5, "pergunta": "x?"}, tmp_path)
    assert not congelar("p", {"pergunta": "x?", "limite": 7}, tmp_path)
    assert "limite" in capsys.readouterr().out.splitlines()[-1]
    assert (tmp_path / "p.selo.json").read_text() == antes


def test_teste_final_conta_as_vezes(tmp_path):
    with pytest.raises(ValueError):
        usar_teste_final("p", {"retorno": 1.0}, tmp_path)
    congelar("p", {"a": 1}, tmp_path)
    assert usar_teste_final("p", {"retorno": 1.0}, tmp_path) == 1
    assert usar_teste_final("p", {"retorno": 1.0}, tmp_path) == 1
    assert usar_teste_final("p", {"retorno": 1.1}, tmp_path) == 2
    assert len(json.loads((tmp_path / "p.teste-final.json").read_text())) == 2
