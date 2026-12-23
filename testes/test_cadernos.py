"""Roda cada caderno do começo ao fim, em uma pasta vazia, e confere as regras do README."""

import re
from pathlib import Path

import nbformat
import pytest
from nbclient import NotebookClient

PASTA = Path(__file__).resolve().parent.parent
CADERNOS = sorted((PASTA / "cadernos").glob("*.ipynb"))
PROIBIDO = re.compile(r"/home/|/Users/|[A-Z]:\\|api[_-]?key\s*=|secret\s*=|senha\s*=", re.I)


@pytest.mark.parametrize("arquivo", CADERNOS, ids=lambda p: p.stem)
def test_caderno(arquivo, tmp_path):
    caderno = nbformat.read(arquivo, as_version=4)
    codigo = [c for c in caderno.cells if c.cell_type == "code"]
    assert arquivo.stem == "_modelo" or re.fullmatch(r"(AP\d{2}|livro|projeto)-[a-z0-9-]+", arquivo.stem), "nome fora do padrão"
    assert not any(c.outputs or c.execution_count for c in codigo), "salve o caderno sem resultados"
    assert not any(PROIBIDO.search(c.source) for c in caderno.cells), "caminho pessoal, chave ou senha"
    assert not any("np.random." in c.source for c in codigo), "use sorteio(semente)"
    precisa = {d for c in codigo for d in re.findall(r'abrir\("(baixados/[^"]+)"\)', c.source)}
    if any(re.search(r"muzilab\.aprender|tabela_do_balanco|sequencias\(", c.source) for c in codigo):
        precisa.add("baixados/mercados-1d-2016-2025")  # estas funções abrem o arquivo por dentro
    faltam = [d for d in precisa if not (PASTA / "dados" / d / "ficha.json").exists()]
    if faltam:
        pytest.skip(f"falta baixar {', '.join(faltam)} com dados/baixar.py")
    if any("muzilab.redes" in c.source for c in codigo):
        pytest.importorskip("torch", reason="falta instalar o requisitos-redes.txt")
    NotebookClient(caderno, timeout=120, resources={"metadata": {"path": str(tmp_path)}}).execute()
    # Célula calada parece defeito. Os exemplos tirados do livro ficam como estão lá.
    mudas = [c.id for c in codigo if not c.outputs and "-codigo-" not in c.id]
    assert not mudas, f"células que não mostram nada: {mudas}"


@pytest.mark.parametrize("arquivo", CADERNOS, ids=lambda p: p.stem)
def test_dinheiro_nao_vira_formula(arquivo):
    """No Jupyter, o texto entre dois R$ do mesmo parágrafo ou tabela vira fórmula. Escreva "100 reais". Fórmula de propósito não tem R$ perto."""
    for c in nbformat.read(arquivo, as_version=4).cells:
        for bloco in re.split(r"\n\s*\n", c.source if c.cell_type == "markdown" else ""):
            assert "R$" not in bloco or bloco.count("$") < 2, bloco
