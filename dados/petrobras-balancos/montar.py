"""Refaz o arquivo e a ficha: python dados/petrobras-balancos/montar.py. Baixa uns 300 MB da CVM."""

import csv
import hashlib
import io
import json
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

AQUI, CNPJ, ANOS = Path(__file__).resolve().parent, "33.000.167/0001-01", range(2021, 2026)
DATAS = ("fim_do_trimestre", "entregue_em", "ultima_versao_em")
FONTE = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC"
CONTAS = {"DRE_con": {"3.01": "receita", "3.11": "lucro"}, "BPP_con": {"2.03": "patrimonio"}, "BPA_con": {"1": "ativo"}}


def ler(tipo: str, ano: int) -> tuple[list[dict], list[dict]]:
    with urllib.request.urlopen(f"{FONTE}/{tipo.upper()}/DADOS/{tipo}_cia_aberta_{ano}.zip", timeout=300) as r:
        pacote = zipfile.ZipFile(io.BytesIO(r.read()))
    tabela = lambda nome: [x for x in csv.DictReader(io.TextIOWrapper(pacote.open(nome), encoding="latin1"), delimiter=";") if x["CNPJ_CIA"] == CNPJ]
    linhas = []
    for nome, contas in CONTAS.items():
        for x in tabela(f"{tipo}_cia_aberta_{nome}_{ano}.csv"):
            if x["CD_CONTA"] in contas and x["ORDEM_EXERC"] == "ÚLTIMO":
                linhas.append({**x, "campo": contas[x["CD_CONTA"]], "valor": float(x["VL_CONTA"]) / 1000})
    return tabela(f"{tipo}_cia_aberta_{ano}.csv"), linhas


if __name__ == "__main__":
    with ThreadPoolExecutor(5) as grupo:
        partes = list(grupo.map(lambda a: ler(*a), [(t, a) for t in ("itr", "dfp") for a in ANOS]))
    entregas = {(e["DT_REFER"], int(e["VERSAO"])): e["DT_RECEB"] for p in partes for e in p[0]}
    valor = {}
    for x in (x for p in partes for x in p[1]):
        meses = (int(x["DT_FIM_EXERC"][5:7]) - int(x["DT_INI_EXERC"][5:7]) + 1) if x.get("DT_INI_EXERC") else 0
        valor[x["DT_REFER"], int(x["VERSAO"]), x["campo"], meses] = x["valor"]
    saida = []
    for fim in sorted({f for f, _ in entregas}):
        versoes = sorted(v for f, v in entregas if f == fim)
        # A CVM só publica os números da última versão. As datas de todas ficam no índice.
        achar = lambda campo, meses, f=fim: next((valor[f, v, campo, meses] for v in range(9, 0, -1) if (f, v, campo, meses) in valor), None)
        linha = [fim, entregas[fim, versoes[0]], entregas[fim, versoes[-1]], len(versoes)]
        for campo in ("receita", "lucro"):
            if fim.endswith("12-31"):  # o último trimestre é o ano menos os nove meses
                linha.append(achar(campo, 12) - achar(campo, 9, f"{fim[:4]}-09-30"))
            else:
                linha.append(achar(campo, 3))
        linha += [achar("patrimonio", 0), achar("ativo", 0)]
        if None in linha:
            raise SystemExit(f"falta conta em {fim}: {linha}")
        saida.append([*linha[:4], *(round(z) for z in linha[4:])])
    arquivo = AQUI / "balancos.csv"
    nomes = ["fim_do_trimestre", "entregue_em", "ultima_versao_em", "versoes", "receita", "lucro", "patrimonio", "ativo"]
    with arquivo.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows([nomes, *saida])
    textos = ["Último dia do trimestre", "Dia em que a CVM recebeu a primeira versão", "Dia em que a CVM recebeu a última versão", "Quantas versões a empresa entregou", "Receita do trimestre", "Lucro líquido do trimestre, com a parte dos minoritários", "Patrimônio líquido no fim do trimestre", "Ativo total no fim do trimestre"]
    ficha = {
        "nome": "Petrobras, números de cada trimestre com a data de entrega, 2021 a 2025",
        "versao": "1.0",
        "criado_em": date.today().isoformat(),
        "origem": f"{FONTE}, ITR e DFP, demonstrações consolidadas, coletado em {date.today().isoformat()}",
        "licenca": "Open Data Commons Open Database License (ODbL). Fonte: CVM, dados abertos. https://opendatacommons.org/licenses/odbl/",
        "pode_distribuir": "sim",
        "arquivo": arquivo.name,
        "sha256": hashlib.sha256(arquivo.read_bytes()).hexdigest(),
        "linhas": len(saida),
        "colunas": [
            {"nome": n, "tipo": "data" if n in DATAS else "inteiro", "unidade": "dia" if n in DATAS else "número" if n == "versoes" else "milhões de R$", "descricao": d}
            for n, d in zip(nomes, textos)
        ],
        "limitacoes": "O quarto trimestre é uma conta nossa: o ano menos os nove meses. Quando há mais de uma versão, os números são os da última. A entrega tem o dia, e não a hora. Uma empresa só, escolhida hoje",
        "vies_de_sobrevivencia": True,
    }
    (AQUI / "ficha.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(len(saida), "linhas")
