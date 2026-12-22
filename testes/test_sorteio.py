import pytest

from muzilab import sorteio


def test_mesma_semente_mesmo_resultado():
    assert sorteio(7).normal(size=5).tolist() == sorteio(7).normal(size=5).tolist()
    assert sorteio(7).normal() != sorteio(8).normal()


@pytest.mark.parametrize("semente", [None, -1, 1.5, True])
def test_recusa_semente_que_nao_serve(semente):
    with pytest.raises(ValueError, match="semente"):
        sorteio(semente)
