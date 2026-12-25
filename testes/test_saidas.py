"""Cada conta das saídas, conferida em casos feitos à mão."""

import numpy as np
import pandas as pd
import pytest

from muzilab.saidas import alvo_estrutural, apoio, atr, conduzir, dez_saidas, em_par, entradas, exame, faixa, pela_conta, pivos, regime, seguir, stop_estrutural, vizinhos


def tabela(linhas, funding=None):
    d = pd.DataFrame(linhas, columns=["abertura", "maxima", "minima", "fechamento"], dtype=float)
    d["funding"] = funding or 0.0
    return d


CALMO = [(100, 101, 99, 100)] * 3
UMA = pd.DataFrame({"i": [0], "lado": [1]})
VENDA = pd.DataFrame({"i": [0], "lado": [-1]})


def andar(n=3000, semente=7):
    passo = np.random.default_rng(semente).normal(0, 1, (n, 4))
    f = 1000 + passo[:, 0].cumsum()
    a = np.r_[1000, f[:-1]]
    return tabela(np.c_[a, np.maximum(a, f) + abs(passo[:, 1]), np.minimum(a, f) - abs(passo[:, 2]), f])


def test_prazo_stop_e_alvo():
    d = tabela([(100, 101, 99, 100), (100, 104, 100, 103), (103, 103, 95, 96)])
    r = lambda **k: seguir(d, UMA, prazo=3, custo=0, **k).iloc[0]
    assert (r().saiu, r().motivo, r().candles) == (96, "prazo", 3)
    assert (r(stop=4).saiu, r(stop=4).motivo, r(stop=4).candles) == (96, "stop", 3)
    assert (r(stop=4, alvo=3).saiu, r(alvo=3).motivo, r(alvo=3).candles) == (103, "alvo", 2)
    assert r(stop=1).candles == 1  # encostou no candle da entrada: já vale


def test_os_dois_no_mesmo_candle_valem_stop():
    d = tabela([(100, 110, 90, 100)] * 3)
    assert seguir(d, UMA, stop=5, alvo=5, prazo=3, custo=0).motivo[0] == "stop"


def test_abriu_alem_do_stop_recebe_a_abertura():
    d = tabela([*CALMO[:1], (90, 92, 89, 91), (91, 92, 90, 91)])
    assert seguir(d, UMA, stop=5, prazo=3, custo=0).saiu[0] == 90
    d = tabela([*CALMO[:1], (110, 112, 109, 111), (111, 112, 110, 111)])
    assert seguir(d, VENDA, stop=5, prazo=3, custo=0).saiu[0] == 110


def test_a_venda_e_o_espelho():
    d = tabela([(100, 101, 99, 100), (100, 101, 96, 97), (97, 98, 94, 95)])
    r = seguir(d, VENDA, stop=4, alvo=4, prazo=3, custo=0).iloc[0]
    assert (r.saiu, r.motivo, r.ganho) == (96, "alvo", 4)


def test_custo_e_funding():
    d = tabela([(100, 101, 99, 100), (100, 101, 99, 100), (100, 101, 99, 110)], [0.5, 0.001, 0])
    # O funding da hora da entrada não é cobrado; o da hora seguinte é: 0,001 x 100
    assert seguir(d, UMA, prazo=3, custo=0.001).ganho[0] == pytest.approx(10 - 0.21 - 0.1)
    assert seguir(d, VENDA, prazo=3, custo=0.001).ganho[0] == pytest.approx(-10 - 0.21 + 0.1)


def test_distancia_zero_ou_vazia_para():
    for ruim in (0, -1, np.nan):
        with pytest.raises(ValueError):
            seguir(tabela(CALMO), UMA, stop=ruim, prazo=3)


def test_pivo_so_aparece_depois_de_confirmado():
    m = [10, 11, 12, 20, 12, 11, 10, 10, 10]
    p = pivos(tabela([(5, x, 1, 5) for x in m]), n=2)
    assert p.topo[:5].isna().all() and (p.topo[5:] == 20).all()


@pytest.mark.parametrize("tipo", ["sorteada", "rompimento", "volta"])
def test_o_futuro_nao_muda_a_entrada(tipo):
    d = andar()
    antes = entradas(d, tipo)
    corte = 2000
    outro = d.copy()
    outro.loc[corte:, ["abertura", "maxima", "minima", "fechamento"]] *= 1.5
    depois = entradas(outro, tipo)
    pd.testing.assert_frame_equal(antes[antes.i <= corte], depois[depois.i <= corte])
    assert len(antes) > 20 and set(antes.lado) == {-1, 1}


def test_atr_na_mao():
    d = tabela([(10, 12, 9, 11), (11, 13, 11, 12), (15, 16, 14, 15)])
    assert atr(d, 2)[2] == pytest.approx((2 + 4) / 2) and atr(d, 2)[:2].isna().all()


def test_conduzir_parado_e_igual_a_seguir():
    d = andar()
    d["funding"] = np.where(np.arange(len(d)) % 8 == 0, 0.0002, 0.0)
    e = entradas(d, "sorteada")
    for alvo in (None, 12.0):
        a, b = seguir(d, e, stop=8.0, alvo=alvo), conduzir(d, e, 8.0, alvo=alvo)
        assert (a.motivo == b.motivo).all() and (a.candles == b.candles).all()
        np.testing.assert_allclose(a.ganho, b.ganho, atol=1e-9)
        np.testing.assert_allclose(b.r, b.ganho / 8)


# ATR de 1 em todos os candles anteriores, para a conta do stop móvel caber na cabeça
def com_passado(candles):
    d = tabela([(100, 100.5, 99.5, 100)] * 60 + candles + [(100, 100.5, 99.5, 100)] * 40)
    return d, lambda lado=1: pd.DataFrame({"i": [60], "lado": [lado]})


def test_stop_movel_so_vale_no_candle_seguinte():
    # O candle 61 vai a 110 e volta a 104: o stop novo não pode ser usado nele mesmo
    d, e = com_passado([(100, 101, 99.5, 101), (101, 110, 104, 109), (109, 109, 90, 91)])
    certo = conduzir(d, e(), 5.0, movel=2, prazo=3, custo=0).iloc[0]
    assert certo.candles == 3 and certo.motivo == "stop" and 100 < certo.saiu < 109


def test_zero_a_zero_e_parcial_na_mao():
    d, e = com_passado([(100, 103, 99.5, 102), (102, 102, 97, 98), (98, 99, 90, 91)])
    assert conduzir(d, e(), 2.0, zero=1, prazo=3, custo=0).saiu[0] == 100
    assert conduzir(d, e(), 2.0, prazo=3, custo=0).saiu[0] == 98
    # Metade em 102, metade no stop em 98: 0,5 x 2 - 0,5 x 2 = 0
    r = conduzir(d, e(), 2.0, parcial=(0.5, 1), prazo=3, custo=0).iloc[0]
    assert r.ganho == pytest.approx(0) and r.motivo == "stop"


def test_motivo_sai_na_abertura_seguinte():
    d, e = com_passado([(100, 101, 99.5, 101), (101.5, 103, 101, 102), (102, 103, 101, 102)])
    motivo = np.zeros(len(d))
    motivo[60] = 1
    r = conduzir(d, e(), 5.0, motivo=motivo, prazo=3, custo=0).iloc[0]
    assert (r.saiu, r.motivo, r.candles) == (101.5, "motivo", 2)


def test_desempate_a_favor():
    d, e = com_passado([(100, 110, 90, 100)] * 3)
    assert conduzir(d, e(), 5.0, alvo=5.0, prazo=3).motivo[0] == "stop"
    assert conduzir(d, e(), 5.0, alvo=5.0, prazo=3, desempate="alvo").motivo[0] == "alvo"


def test_compra_e_venda_sao_espelhos():
    d = andar()
    e = entradas(d, "sorteada")
    m = d.copy()
    m["abertura"], m["fechamento"], m["maxima"], m["minima"] = 5000 - d.abertura, 5000 - d.fechamento, 5000 - d.minima, 5000 - d.maxima
    f = e.assign(lado=-e.lado)
    for o in (dict(movel=2), dict(movel="estrutura"), dict(alvo=9.0, zero=1), dict(alvo=9.0, parcial=(0.5, 1))):
        np.testing.assert_allclose(conduzir(d, e, 6.0, custo=0, **o).ganho, conduzir(m, f, 6.0, custo=0, **o).ganho, atol=1e-8)
    np.testing.assert_allclose(stop_estrutural(d, e), stop_estrutural(m, f), atol=1e-8)


def test_nenhuma_saida_muda_com_o_futuro():
    d = andar()
    e = entradas(d, "volta")
    e = e[e.i < 1800].reset_index(drop=True)
    outro = d.copy()
    outro.loc[1900:, ["abertura", "maxima", "minima", "fechamento"]] *= 2
    antes, depois = dez_saidas(d, e, pct=0.01), dez_saidas(outro, e, pct=0.01)
    assert len(antes) == 10
    for nome in antes:
        np.testing.assert_allclose(antes[nome].r, depois[nome].r)


def test_apoio_fica_do_lado_certo():
    d = andar()
    e = entradas(d, "rompimento")
    a = d.abertura.to_numpy()[e.i]
    assert (e.lado * apoio(d, e) < e.lado * a).mean() > 0.95
    s = stop_estrutural(d, e)
    v = atr(d).to_numpy()[e.i - 1]
    assert (s >= v - 1e-9).all() and (s <= 10 * v + 1e-9).all() and (alvo_estrutural(d, e, s) >= s).all()


def test_faixa_de_valor_constante():
    assert faixa([2.0] * 30, [k // 3 for k in range(30)]) == (2.0, 2.0, 2.0)


def test_conta_pula_entrada_com_posicao_aberta():
    lista = pd.DataFrame({"i": [10, 12, 20], "lado": [1, 1, 1]})
    c = pela_conta(lista, [-1, 100, 2], [5, 1, 1])
    assert (c["feitas"], c["perdidas"]) == (2, 1)
    assert c["final"] == pytest.approx(0.99 * 1.02) and c["queda"] == pytest.approx(0.01)


def test_regime_so_usa_o_passado():
    d = andar(4000)
    outro = d.copy()
    outro.loc[3000:, ["abertura", "maxima", "minima", "fechamento"]] *= 3
    pd.testing.assert_frame_equal(regime(d)[:3000], regime(outro)[:3000])
    assert regime(d)[:719].direcao.isna().all() and set(regime(d).direcao.dropna()) <= {"alta", "baixa", "lateral"}


def test_desempate_fica_contra_a_frase():
    d, e = com_passado([(100, 130, 70, 100)])  # o candle da entrada toca o stop e o alvo
    e = e()
    # "O alvo ajuda" fica com o stop. "O alvo piora" fica com o alvo batido
    assert em_par(d, e, ("S6", None), contra=1, custo=0)[0] == pytest.approx(-1)
    assert em_par(d, e, ("S6", None), contra=-1, custo=0)[0] == pytest.approx(2)


def test_exame_segue_o_sinal_de_explorar():
    a, b = andar(3000), andar(3000)
    b["data"] = pd.date_range("2024-01-01", periods=3000, freq="h")
    assert len(vizinhos(("S6", "S2"))) == len(vizinhos(("S3", "S2"))) == len(vizinhos(("S2", None))) == 9
    r = exame(a, b, [b], "volta", ("S6", "S2"), cofre=b)
    m = em_par(b, entradas(b, "volta"), ("S6", "S2")).mean()
    assert r["media"] == pytest.approx(m) == r["media_cofre"]
    assert r["cofre"] == (r["sinal"] * m > 0) == bool(r["ativos"])
