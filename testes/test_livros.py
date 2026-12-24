"""O gravador precisa registrar cada falha, e a gravação precisa abrir do jeito que foi escrita."""

import pytest

from muzilab.livros import BINANCE, KRAKEN, _perto, carregar, gravar


class Falsa:
    """Uma rede de mentira. A segunda foto da Kraken falha."""

    vezes = 0

    def __init__(self, casa):
        self.casa = casa

    def pede(self, caminho):
        if "depth" in caminho:
            return {"bids": [["99.95", "3"], ["98", "9"]], "asks": [["100.05", "2"], ["102", "9"]]}
        if "aggTrades" in caminho:
            return [{"a": 7, "p": "100.05", "q": "1", "T": 1000, "m": False}]
        if "Trades" in caminho:
            return {"X": [["100.0", "2", 1.5, "s", "l", "", 3]], "last": "9"}
        if "USDTUSD" in caminho:
            return {"USDTZUSD": {"asks": [["0.999", "1", 1]], "bids": [["0.997", "1", 1]]}}
        Falsa.vezes += 1
        if Falsa.vezes == 2:
            raise OSError("resposta 503")
        return {"X": {"asks": [["100.1", "4", 1], ["105", "1", 1]], "bids": [["99.9", "5", 1], ["90", "1", 1]]}}


def test_guarda_so_a_faixa_e_diz_se_alcancou():
    niveis, cobriu = _perto([["99.95", "3"], ["98", "9"]], [["100.05", "2"], ["102", "9"]])
    assert niveis == [("compra", 99.95, 3.0), ("venda", 100.05, 2.0)] and cobriu
    assert not _perto([["99.95", "3"]], [["100.05", "2"]])[1]


def test_gravacao_registra_a_falha_e_continua_de_onde_parou(tmp_path, capsys):
    Falsa.vezes = 0
    for _ in range(2):
        gravar("LTC", 0.1 / 60, tmp_path, cada=0.01, linhas=Falsa)  # dez fotos, uma a cada centésimo de segundo
    g = carregar(tmp_path)
    f = g["fotos"]
    assert f["foto"].max() == 19 and (f["certo"] == 0).sum() == 1 and "503" in f.loc[f["certo"] == 0, "problema"].iloc[0]
    assert 1 not in g["livro"]["kraken"] and g["livro"]["kraken"][0] == {("compra", 99.9): 5.0, ("venda", 100.1): 4.0}
    assert len(g["negocios"]) == 2 and g["cambio"].tolist() == [0.998] * 20


def test_sem_gravacao_explica(tmp_path):
    with pytest.raises(FileNotFoundError, match="não há gravação"):
        carregar(tmp_path)
    assert BINANCE != KRAKEN
