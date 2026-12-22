"""Conferência das respostas de um caderno: diz o que falta e o que não bate, sem parar o caderno."""

from math import isclose


def conferir(nome: str, valor, esperado, tolerancia: float = 1e-6) -> bool:
    """Mostra `falta fazer`, `ok` ou `confira` e devolve True só quando a resposta bate."""
    if valor is None or valor is ...:
        print(f"falta fazer  {nome}")
        return False
    if isinstance(esperado, (bool, str)):
        certo = valor == esperado
    else:
        try:
            certo = isclose(float(valor), float(esperado), rel_tol=0, abs_tol=tolerancia)
        except (TypeError, ValueError):
            certo = False
    print(f"{'ok         ' if certo else 'confira    '}  {nome}" + ("" if certo else f": deu {valor!r}"))
    return certo


def mostrar(**valores) -> None:
    """Mostra cada resposta com o nome dela. A que ainda está com `...` aparece como `falta preencher`."""
    for nome, valor in valores.items():
        if valor is ... or (isinstance(valor, (dict, list)) and not valor):
            print(f"{nome}: falta preencher")
        else:
            texto = str(valor)
            print(f"{nome}:" + ("\n" if "\n" in texto else " ") + texto)
