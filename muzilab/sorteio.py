"""Sorteio que dá sempre o mesmo resultado."""

import numpy as np


def sorteio(semente: int) -> np.random.Generator:
    """Gerador do NumPy com semente obrigatória: sem ela, ninguém consegue refazer o resultado."""
    if isinstance(semente, bool) or not isinstance(semente, int) or semente < 0:
        raise ValueError("a semente precisa ser um número inteiro, zero ou maior")
    return np.random.default_rng(semente)
