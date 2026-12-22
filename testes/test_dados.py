import importlib.util
import json
import shutil

import pytest

from muzilab import DadoInvalido, abrir
from muzilab.dados import PASTA, ler_ficha

PASTAS = sorted(p.parent for p in PASTA.glob("*/ficha.json") if p.parent.name != "baixados")


@pytest.mark.parametrize("pasta", PASTAS, ids=lambda p: p.name)
def test_dado_bate_com_a_ficha_e_pode_ser_distribuido(pasta):
    assert ler_ficha(pasta)["pode_distribuir"] == "sim"
    assert not abrir(pasta.name).empty


def test_toda_pasta_de_dados_tem_ficha():
    assert {p.name for p in PASTA.iterdir() if p.is_dir()} - {"baixados", "__pycache__"} == {p.name for p in PASTAS}


def test_o_gerador_refaz_o_mesmo_arquivo():
    pasta = PASTA / "precos-simulados"
    spec = importlib.util.spec_from_file_location("gerar", pasta / "gerar.py")
    gerar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gerar)
    assert gerar.tabela().to_csv(index=False, lineterminator="\n").encode() == (pasta / "precos.csv").read_bytes()


@pytest.fixture
def copia(tmp_path):
    shutil.copytree(PASTA / "precos-simulados", tmp_path / "x")
    return tmp_path


def mudar(base, **campos):
    ficha = base / "x" / "ficha.json"
    ficha.write_text(json.dumps(json.loads(ficha.read_text(encoding="utf-8")) | campos), encoding="utf-8")


def test_dado_que_falta_diz_como_baixar():
    with pytest.raises(DadoInvalido, match="baixar.py nao-existe"):
        abrir("baixados/nao-existe")


def test_recusa_arquivo_alterado(copia):
    with (copia / "x" / "precos.csv").open("a") as f:
        f.write("500,1.0\n")
    with pytest.raises(DadoInvalido, match="mudou depois da ficha"):
        abrir("x", copia)


@pytest.mark.parametrize(("campos", "motivo"), [
    ({"licenca": ""}, "licenca"),
    ({"linhas": 499}, "linhas"),
    ({"colunas": [{"nome": "dia", "tipo": "inteiro", "descricao": "Dia"}]}, "colunas"),
    ({"colunas": [{"nome": "dia", "tipo": "inteiro"}]}, "sem nome, descrição"),
])
def test_recusa_ficha_errada(copia, campos, motivo):
    mudar(copia, **campos)
    with pytest.raises(DadoInvalido, match=motivo):
        abrir("x", copia)


def test_avisa_sobre_sobrevivencia(copia):
    mudar(copia, vies_de_sobrevivencia=True)
    with pytest.warns(UserWarning, match="Quem quebrou"):
        abrir("x", copia)
