"""Abre um dado junto com a ficha dele e recusa o que não bate."""

import hashlib
import json
import sys
import warnings
from pathlib import Path

import pandas as pd

PASTA = Path(__file__).resolve().parent.parent / "dados"
CAMPOS = ("nome", "versao", "criado_em", "origem", "licenca", "pode_distribuir", "arquivo", "sha256", "linhas", "colunas", "limitacoes")
TIPOS = {"data": "datetime64", "numero": "float64", "inteiro": "int64", "texto": "str"}


class DadoInvalido(ValueError):
    """A ficha está incompleta ou o arquivo não é o que a ficha descreve."""


def ler_ficha(pasta: Path) -> dict:
    ficha = json.loads((pasta / "ficha.json").read_text(encoding="utf-8"))
    faltam = [c for c in CAMPOS if ficha.get(c) in (None, "", [], {})]
    if faltam:
        raise DadoInvalido(f"{pasta.name}: a ficha não preenche {', '.join(faltam)}")
    for coluna in ficha["colunas"]:
        if not coluna.get("nome") or not coluna.get("descricao") or coluna.get("tipo") not in TIPOS:
            raise DadoInvalido(f"{pasta.name}: coluna sem nome, descrição ou tipo conhecido: {coluna}")
    return ficha


class Lembrete(UserWarning):
    """Um limite do dado que o aluno precisa saber. Não é erro."""


_mostrar_aviso = warnings.showwarning


def _mostrar(mensagem, categoria, *resto, **opcoes):
    if issubclass(categoria, Lembrete):
        print(f"Lembrete, não é erro: {mensagem}.")  # na saída comum: a de erro fica vermelha no caderno
    else:
        _mostrar_aviso(mensagem, categoria, *resto, **opcoes)


warnings.showwarning = _mostrar


def abrir(nome: str, base: Path = PASTA) -> pd.DataFrame:
    """Lê `dados/<nome>/`, confere arquivo, linhas e colunas com a ficha e devolve a tabela."""
    pasta = base / nome
    if not (pasta / "ficha.json").exists():
        como = f"{'Rode em uma célula: !python ' + str(PASTA) if 'google.colab' in sys.modules else 'Rode no terminal: python dados'}/baixar.py {Path(nome).name}" if nome.startswith("baixados/") else "Confira o nome da pasta"
        raise DadoInvalido(f"{nome} ainda não está neste computador. {como}")
    ficha = ler_ficha(pasta)
    arquivo = pasta / ficha["arquivo"]
    if hashlib.sha256(arquivo.read_bytes()).hexdigest() != ficha["sha256"]:
        raise DadoInvalido(f"{nome}: o arquivo mudou depois da ficha. Volte ao original ou crie uma versão nova")

    datas = [c["nome"] for c in ficha["colunas"] if c["tipo"] == "data"]
    tipos = {c["nome"]: TIPOS[c["tipo"]] for c in ficha["colunas"] if c["tipo"] != "data"}
    tabela = pd.read_csv(arquivo, dtype=tipos, parse_dates=datas)
    if list(tabela.columns) != [c["nome"] for c in ficha["colunas"]]:
        raise DadoInvalido(f"{nome}: as colunas do arquivo não são as da ficha")
    if len(tabela) != ficha["linhas"]:
        raise DadoInvalido(f"{nome}: {len(tabela)} linhas no arquivo e {ficha['linhas']} na ficha")
    for coluna in datas:
        if not pd.api.types.is_datetime64_any_dtype(tabela[coluna]):
            raise DadoInvalido(f"{nome}: a coluna {coluna} tem algo que não é data")

    if ficha.get("vies_de_sobrevivencia"):
        warnings.warn("estes ativos foram escolhidos hoje. Quem quebrou no caminho não está aqui", Lembrete, stacklevel=2)
    tabela.attrs["ficha"] = ficha
    return tabela
