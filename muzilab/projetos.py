"""Ferramentas dos projetos: elas conferem o seu método, e não a sua resposta, que só você tem."""

import ast
import hashlib
import inspect
import json
import linecache
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .sorteio import sorteio


def pronto(**valores) -> bool:
    """True quando nada ficou com `...`. Se falta algo, diz o quê."""
    faltam = [nome for nome, valor in valores.items() if valor is ...]
    if faltam:
        print("falta preencher:", ", ".join(faltam))
    return not faltam


def sem_vantagem(resultados, custo: float = 0.0) -> bool:
    """Confere se a simulação é justa: tirando o custo, a média das operações tem de ser quase zero."""
    x = np.asarray(resultados, dtype=float).ravel() + custo
    media, folga = x.mean(), 4 * x.std() / np.sqrt(x.size)
    certo = bool(abs(media) <= folga)
    print(f"{'ok' if certo else 'confira'}: média sem o custo {media:+.4f}, e o acaso explica até {folga:.4f} para cada lado")
    return certo


def contar_problemas(tabela: pd.DataFrame, chave: str = "data", passo: str | None = None) -> dict:
    """Conta repetidos, fora de ordem e vazios. Com `passo` ("1h", "1D"), conta também os horários que faltam no meio."""
    datas = pd.to_datetime(tabela[chave])
    contas = {
        "linhas": len(tabela),
        "repetidas": int(datas.duplicated().sum()),
        "fora_de_ordem": int((datas.diff().dropna() < pd.Timedelta(0)).sum()),
        "vazios": int(tabela.isna().sum().sum()),
    }
    if passo:
        contas["faltam"] = len(pd.date_range(datas.min(), datas.max(), freq=passo).difference(datas))
    return contas


def sem_futuro(regra, tabela: pd.DataFrame, dias: int = 30, semente: int = 1) -> bool:
    """Roda a regra só até um dia sorteado e compara com a série inteira. Se o sinal muda, ela usa o futuro."""
    inteira = pd.Series(np.asarray(regra(tabela), dtype=float))
    if len(inteira) != len(tabela):
        raise ValueError("a regra precisa devolver um valor para cada linha da tabela")
    escolhidos = np.sort(sorteio(semente).choice(np.arange(len(tabela) // 4, len(tabela)), min(dias, len(tabela) // 2), replace=False))
    ruins = []
    for i in escolhidos:
        curta = float(np.asarray(regra(tabela.iloc[: i + 1].copy()), dtype=float)[-1])
        if not np.isclose(curta, inteira[i], equal_nan=True):
            ruins.append(int(i))
    if ruins:
        print(f"confira: o sinal mudou em {len(ruins)} de {len(escolhidos)} dias sorteados. O primeiro é a linha {ruins[0]}")
    else:
        print(f"ok: o mesmo sinal nos {len(escolhidos)} dias sorteados, com e sem o que veio depois")
    return not ruins


def _marca(conteudo: dict) -> str:
    return hashlib.sha256(json.dumps(conteudo, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


def _agora() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def congelar(nome: str, conteudo: dict, pasta: str | Path = ".") -> bool:
    """Guarda o protocolo com data e hora em `<nome>.selo.json`. Depois disso, qualquer mudança aparece."""
    if not pronto(**conteudo):
        return False
    arquivo = Path(pasta) / f"{nome}.selo.json"
    if not arquivo.exists():
        selo = {"congelado_em": _agora(), "marca": _marca(conteudo), "conteudo": conteudo}
        arquivo.write_text(json.dumps(selo, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
        print(f"congelado em {selo['congelado_em']}, no arquivo {arquivo.name}. Guarde esse arquivo")
        return True
    selo = json.loads(arquivo.read_text(encoding="utf-8"))
    if selo["marca"] == _marca(conteudo):
        print(f"igual ao que foi congelado em {selo['congelado_em']}")
        return True
    novo = json.loads(json.dumps(conteudo, default=str))
    mudou = [c for c in {**selo["conteudo"], **novo} if selo["conteudo"].get(c) != novo.get(c)]
    print(f"mudou depois de {selo['congelado_em']}: {', '.join(mudou)}. Volte ao original, ou escreva a mudança no relatório")
    return False


def usar_teste_final(nome: str, resultado: dict, pasta: str | Path = ".") -> int:
    """Anota o resultado do teste final e diz quantas vezes ele foi usado. O mesmo resultado, rodado de novo, não conta."""
    if not (Path(pasta) / f"{nome}.selo.json").exists():
        raise ValueError("congele o protocolo antes: o teste final vem depois dele")
    arquivo = Path(pasta) / f"{nome}.teste-final.json"
    usos = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else []
    if _marca(resultado) not in [u["marca"] for u in usos]:
        usos.append({"quando": _agora(), "marca": _marca(resultado), "resultado": resultado})
        arquivo.write_text(json.dumps(usos, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    vezes = len(usos)
    print(f"teste final usado {vezes} {'vez' if vezes == 1 else 'vezes'}" + ("" if vezes == 1 else ". Escreva no relatório por que foi mais de uma"))
    return vezes


def anotar(arquivo: str | Path, linha: dict, quando: str | None = None) -> dict:
    """Escreve uma linha no fim do diário, com a hora. Cada linha leva a marca da anterior, e por isso mudar uma delas aparece.

    `quando` serve só para o ensaio com dias do passado: a linha guarda a hora inventada e diz que é ensaio."""
    if not pronto(**{str(k): v for k, v in linha.items()}):
        return {}
    destino = Path(arquivo)
    linhas = [json.loads(x) for x in destino.read_text(encoding="utf-8").splitlines()] if destino.exists() else []
    nova = {"n": len(linhas) + 1, "escrito_em": quando or _agora(), "ensaio": bool(quando), **json.loads(json.dumps(linha, default=str))}
    nova["marca"] = _marca({**nova, "anterior": linhas[-1]["marca"] if linhas else ""})
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("a", encoding="utf-8") as f:
        f.write(json.dumps(nova, ensure_ascii=False) + "\n")
    return nova


def ler_diario(arquivo: str | Path) -> pd.DataFrame:
    """Lê o diário e confere a corrente de marcas. Linha mudada, apagada ou enfiada no meio aparece aqui."""
    destino, anterior, ruim = Path(arquivo), "", None
    linhas = [json.loads(x) for x in destino.read_text(encoding="utf-8").splitlines()] if destino.exists() else []
    for i, x in enumerate(linhas, 1):
        if ruim is None and (x["n"] != i or x["marca"] != _marca({**{k: v for k, v in x.items() if k != "marca"}, "anterior": anterior})):
            ruim = i
        anterior = x["marca"]
    if not linhas:
        print("o diário ainda está vazio")
    elif ruim is None:
        print(f"ok: {len(linhas)} {'linha' if len(linhas) == 1 else 'linhas'}, e nenhuma mudou depois de escrita")
    else:
        print(f"confira: a linha {ruim} não é a que foi escrita. Ela mudou, ou alguma linha antes dela saiu")
    return pd.DataFrame(linhas).drop(columns="marca", errors="ignore")


def codigo(coisa) -> str:
    """O texto de uma função ou classe escrita no caderno. O Python sozinho não acha o das classes dentro do Jupyter."""
    funcao = coisa if inspect.isfunction(coisa) else next(x for x in vars(coisa).values() if inspect.isfunction(x))
    linhas = linecache.getlines(funcao.__code__.co_filename)
    achado = [n for n in ast.parse("".join(linhas)).body if getattr(n, "name", None) == coisa.__name__][-1]
    return "".join(linhas[achado.lineno - 1 : achado.end_lineno])


def guardar(arquivo: str | Path, comeco: str, *partes) -> None:
    """Copia funções e classes do caderno para um arquivo de código. `comeco` são as linhas de import."""
    destino = Path(arquivo)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\n\n\n".join(t for t in (comeco.strip(), *(codigo(p).strip() for p in partes)) if t) + "\n", encoding="utf-8")
    print("gravado:", destino)
