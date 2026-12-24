import io
import json

import pytest

from muzilab.painel import CONTRATO, conferir_painel, ultimas_horas


class Vazio:
    def __init__(self, arquivo):
        self.arquivo = arquivo


class DizSim(Vazio):
    """Responde sempre a mesma coisa, sem guardar nada."""

    combinar = lambda self, plano: True
    receber = lambda self, mensagem, agora: "aceito"
    preco = lambda self, ativo, hora, valor: None
    placar = lambda self, estrategia, agora: {"aceitos": 1, "julgados": 0, "acertos": 0, "ganho_do_sinal": None, "ganho_da_operacao": None, "provisorio": True, "veredito": None, "situacao": "viva"}
    tela = lambda self, agora: "provisório"


def test_painel_vazio_falha_em_tudo_sem_parar(capsys):
    falhas = conferir_painel(Vazio)
    dito = capsys.readouterr().out
    assert len(falhas) == 20
    assert "0 de 20 provas" in dito
    assert "deu erro: AttributeError" in dito


def test_quem_diz_sim_para_tudo_so_passa_no_sinal_certo():
    falhas = conferir_painel(DizSim, mostrar=False)
    assert len(falhas) == 19
    assert "aceita um sinal certo" not in falhas


@pytest.mark.parametrize("palavra", ["combinar(plano)", "receber(mensagem, agora)", "placar(estrategia, agora)", "tela(agora)", "ganho_da_operacao"])
def test_o_contrato_diz_o_que_o_conferidor_cobra(palavra):
    assert palavra in CONTRATO


def test_ultimas_horas_usa_o_horario_mundial():
    corpo = json.dumps([[1751360400000, "107000.5", "0", "0", "0", "0"]]).encode()
    assert ultimas_horas("BTCUSDT", ler=lambda pedido, timeout: io.BytesIO(corpo)) == {"2025-07-01 09:00": 107000.5}
