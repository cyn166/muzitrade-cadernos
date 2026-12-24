"""A corretora de mentira precisa falhar do jeito que promete, ou o projeto ensina errado."""

import pytest

from muzilab.corretora import FALHAS, Corretora, ProgramaCaiu


def aberta(*falhas, minutos=1, tamanho=400):
    c = Corretora([100 + i for i in range(tamanho)], falhas=list(falhas))
    for _ in range(minutos):
        c.avancar()
    return c


def test_ordem_grande_sai_em_duas_partes():
    c = aberta()
    assert c.enviar("a", 15) == "aceita" and c.enviar("b", 31) == "aceita" and c.enviar("z", 0) == "recusada"
    assert [(e["nome"], e["quantidade"]) for e in c.avisos()] == [("a", 15), ("b", 15)]
    for _ in range(3):
        c.avancar()
    assert [(e["quantidade"], e["preco"]) for e in c.avisos()] == [(16, 103.0)] and c.avisos() == []


def test_ida_e_volta_perdidas_parecem_iguais_e_nao_sao():
    for tipo, visto in (("ida perdida", None), ("volta perdida", 10)):
        c = aberta((0, tipo))
        with pytest.raises(TimeoutError):
            c.enviar("a", 10)
        assert c.consultar("a") == visto and c.revelar() == [(0, tipo)]


def test_nome_repetido_compra_de_novo():
    c = aberta()
    c.enviar("a", 10), c.enviar("a", 10)
    assert c.consultar("a") == 20 and sum(e["quantidade"] for e in c.execucoes()) == 20


def test_queda_acontece_depois_da_ordem_e_nao_cai_em_except_comum():
    c = aberta((0, "queda do programa"))
    try:
        with pytest.raises(ProgramaCaiu):
            try:
                c.enviar("a", 10)
            except Exception:
                pytest.fail("a queda não pode ser tratada como erro comum")
    finally:
        assert c.consultar("a") == 10


def test_avisos_repetido_e_perdido():
    c = aberta((0, "aviso repetido"), (1, "aviso perdido"))
    c.enviar("a", 10)
    assert [e["numero"] for e in c.avisos()] == [1, 1]
    c.avancar(), c.enviar("b", 5)
    assert c.avisos() == [] and len(c.execucoes()) == 2


def test_fora_do_ar_por_doze_minutos_e_preco_parado_por_vinte():
    c = aberta((5, "fora do ar"), (30, "preço parado"))
    calados, velhos = [], []
    for _ in range(80):
        c.avancar()
        try:
            nasceu, _ = c.preco()
            velhos.append(c.minuto - nasceu)
        except TimeoutError:
            calados.append(c.minuto)
    assert calados == list(range(5, 17)) and max(velhos) == 20 and velhos[-1] == 0


def test_ordem_estranha_nao_avisa():
    c = aberta((0, "ordem estranha"))
    assert c.avisos() == [] and c.execucoes()[0]["nome"] == "de-outra-pessoa"


def test_semente_sorteia_as_oito_falhas_e_repete_igual():
    a, b, outra = (Corretora([1.0] * 1000, semente=s) for s in (3, 3, 4))
    assert a._espera == b._espera != outra._espera and {t for _, t in a._espera} == set(FALHAS)
    with pytest.raises(ValueError, match="não conheço"):
        Corretora([1.0], falhas=[(0, "azar")])
