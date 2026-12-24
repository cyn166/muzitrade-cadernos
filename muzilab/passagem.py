"""Passar trabalho de uma função para outra: cada documento tem versão, e diz qual versão do anterior ele usou."""

import json
from pathlib import Path

from .projetos import _agora, _marca, pronto


def _versoes(nome: str, pasta: str | Path) -> list[dict]:
    arquivo = Path(pasta) / f"{nome}.passagem.json"
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else []


def passar(nome: str, conteudo: dict, recebeu: str | None = None, pasta: str | Path = ".") -> bool:
    """Guarda o documento. Se ele mudou, vira uma versão nova, e as antigas continuam no arquivo.

    `recebeu` é o nome do documento de quem passou o trabalho: fica anotada a versão dele que estava valendo."""
    if not pronto(**{str(k): v for k, v in conteudo.items()}):
        return False
    de = None
    if recebeu:
        anteriores = _versoes(recebeu, pasta)
        if not anteriores:
            print(f"falta o documento '{recebeu}'. Quem vem antes escreve primeiro")
            return False
        de = {"nome": recebeu, "versao": anteriores[-1]["versao"]}
    versoes, marca = _versoes(nome, pasta), _marca(conteudo)
    if versoes and (versoes[-1]["marca"], versoes[-1]["recebeu"]) == (marca, de):
        print(f"{nome}: igual à versão {versoes[-1]['versao']}, de {versoes[-1]['escrita_em']}")
        return True
    versoes.append({"versao": len(versoes) + 1, "escrita_em": _agora(), "marca": marca, "recebeu": de, "conteudo": conteudo})
    Path(pasta).mkdir(parents=True, exist_ok=True)
    (Path(pasta) / f"{nome}.passagem.json").write_text(json.dumps(versoes, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    print(f"{nome}: versão {len(versoes)} guardada" + (f", feita com a versão {de['versao']} de '{recebeu}'" if de else ""))
    return True


def corrente(*nomes: str, pasta: str | Path = ".") -> bool:
    """Confere se cada documento foi feito com a última versão do anterior. Diz quem precisa refazer."""
    certo = True
    for nome in nomes:
        versoes = _versoes(nome, pasta)
        if not versoes:
            print(f"{nome}: ainda não foi escrito")
            certo = False
            continue
        ultima, de = versoes[-1], versoes[-1]["recebeu"]
        if not de:
            print(f"{nome}: versão {ultima['versao']}")
            continue
        vale = _versoes(de["nome"], pasta)[-1]["versao"]
        em_dia = de["versao"] == vale and certo
        certo = certo and em_dia
        if em_dia:
            print(f"{nome}: versão {ultima['versao']}, em dia com '{de['nome']}'")
        elif de["versao"] != vale:
            print(f"{nome}: VELHO. Usou a versão {de['versao']} de '{de['nome']}', e já existe a {vale}")
        else:
            print(f"{nome}: espere. Um documento antes dele está velho")
    return certo
