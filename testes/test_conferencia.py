import pytest

from muzilab import conferir


@pytest.mark.parametrize(
    ("valor", "esperado", "certo", "texto"),
    [
        (None, 1.0, False, "falta fazer"),
        (..., 1.0, False, "falta fazer"),
        (0.25, 0.25, True, "ok"),
        (0.2, 0.25, False, "confira"),
        (float("nan"), 0.25, False, "confira"),
        ("oito", 8, False, "confira"),
        (False, True, False, "confira"),
        (True, True, True, "ok"),
    ],
)
def test_conferir(valor, esperado, certo, texto, capsys):
    assert conferir("conta", valor, esperado) is certo
    assert capsys.readouterr().out.startswith(texto)
