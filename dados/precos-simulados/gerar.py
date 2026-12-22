"""Refaz o arquivo e a ficha: python dados/precos-simulados/gerar.py (na pasta laboratorio)."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parents[1]))
from muzilab import sorteio  # noqa: E402

DIAS, SEMENTE, MEDIA, DESVIO = 500, 20261222, 0.0, 0.02


def tabela() -> pd.DataFrame:
    log_retornos = sorteio(SEMENTE).normal(MEDIA, DESVIO, DIAS - 1)
    preco = 100 * np.exp(np.concatenate([[0.0], np.cumsum(log_retornos)]))
    return pd.DataFrame({"dia": np.arange(DIAS), "preco": preco.round(4)})


if __name__ == "__main__":
    conteudo = tabela().to_csv(index=False, lineterminator="\n").encode()
    (AQUI / "precos.csv").write_bytes(conteudo)
    ficha = {
        "nome": "Preços simulados",
        "versao": "1.0",
        "criado_em": "2026-12-22",
        "origem": f"Gerado por gerar.py. Retorno logarítmico normal, média {MEDIA}, desvio {DESVIO} por dia, semente {SEMENTE}",
        "licenca": "Feito pela MuziTrade. Sem dado de terceiros",
        "pode_distribuir": "sim",
        "arquivo": "precos.csv",
        "sha256": hashlib.sha256(conteudo).hexdigest(),
        "linhas": DIAS,
        "colunas": [
            {"nome": "dia", "tipo": "inteiro", "unidade": "dias", "descricao": "Contagem a partir de zero"},
            {"nome": "preco", "tipo": "numero", "unidade": "unidades de moeda", "descricao": "Preço de fechamento sorteado, começa em 100"},
        ],
        "limitacoes": "Não é um ativo real. Não tem quedas extremas, períodos calmos e agitados nem custos",
        "vies_de_sobrevivencia": False,
    }
    (AQUI / "ficha.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
