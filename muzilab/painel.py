"""O conferidor do Painel de estratégias. Ele não olha o código: manda mensagens, dá preços e confere as respostas."""

import json
import tempfile
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

CONTRATO = """O CONTRATO DO PAINEL

Todas as horas são textos no horário mundial, neste formato: "2025-07-01 09:30".
O painel guarda tudo em um arquivo. Fechar e abrir de novo não muda nada.

Painel(arquivo)              abre o painel que está no arquivo, ou começa um novo.

combinar(plano)              guarda o combinado da estratégia. Devolve True.
                             Se já existe outro para ela, não troca e devolve False.
  plano = {"estrategia": "nome", "versao": "1", "ativo": "BTCUSDT",
           "horas": 24,            quanto tempo depois o sinal é julgado
           "sinais": 100,          quantos sinais valem para o veredito
           "acerto_minimo": 58.2,  em %, para aprovar
           "atraso": 10,           em minutos: mais velho do que isso não vale
           "silencio": 3,          em horas: calada por mais do que isso gera aviso
           "custo": 0.001}         por lado, na compra e na venda

receber(mensagem, agora)     devolve "aceito", "repetido", "atrasado" ou "recusado".
  mensagem = {"tipo": "sinal", "id": "a1", "estrategia": "nome", "versao": "1",
              "ativo": "BTCUSDT", "feito_em": "2025-07-01 09:30"}
  ou         {"tipo": "vivo", "estrategia": "nome"}      a estratégia avisa que está ligada
  - falta campo, estratégia sem combinado, versão ou ativo diferente, feito no futuro: recusado.
  - mesmo id com o mesmo conteúdo: repetido, e não conta de novo.
  - mesmo id com outro conteúdo: recusado, e vale o primeiro.
  - feito há mais minutos do que "atraso": atrasado, e não conta.

preco(ativo, hora, valor)    guarda um preço público.

placar(estrategia, agora)    devolve um dicionário. Só usa preço com hora até "agora".
  entrada: o primeiro preço na hora em que o sinal CHEGOU, ou depois dela.
  saída: o primeiro preço "horas" depois da entrada, ou mais tarde.
  "aceitos"            quantos sinais foram aceitos
  "julgados"           quantos já têm entrada e saída, no máximo "sinais", por ordem de chegada
  "acertos"            em quantos deles o preço subiu
  "ganho_do_sinal"     ganho médio, em %, sem custo. None se nenhum foi julgado
  "ganho_da_operacao"  ganho médio, em %, com o custo na compra e na venda. None se nenhum
  "provisorio"         True enquanto faltam sinais julgados
  "veredito"           None enquanto é provisório. Depois:
                       "reprovado" com acerto abaixo de 50%;
                       "aprovado" com acerto igual ou acima do mínimo e ganho da operação positivo;
                       "inconclusivo" no resto
  "situacao"           "esperando" se nunca falou, "calada" se passou do silêncio, "viva" no resto

tela(agora)                  devolve a página em HTML, com o nome e a situação de cada estratégia, e a palavra
                             "provisório" enquanto não há veredito. Texto que vem de fora não vira código da página.
"""

PLANO = {"estrategia": "teste", "versao": "1", "ativo": "BTCUSDT", "horas": 2, "sinais": 2, "acerto_minimo": 60.0, "atraso": 10, "silencio": 3, "custo": 0.01}


def _sinal(numero="a1", feito="2025-07-01 09:30", **mais):
    return {"tipo": "sinal", "id": numero, "estrategia": "teste", "versao": "1", "ativo": "BTCUSDT", "feito_em": feito, **mais}


def _dois_julgados(p):
    """Dois sinais: um sobe de 100 para 110, e o outro cai de 120 para 90."""
    p.combinar(PLANO)
    for hora, valor in (("10:00", 100), ("11:00", 104), ("12:00", 110), ("13:00", 120), ("14:00", 118), ("15:00", 90)):
        p.preco("BTCUSDT", f"2025-07-01 {hora}", valor)
    p.receber(_sinal("a1", "2025-07-01 09:30"), "2025-07-01 09:31")
    p.receber(_sinal("a2", "2025-07-01 12:30"), "2025-07-01 12:31")


def _perto(valor, esperado):
    return isinstance(valor, int | float) and abs(valor - esperado) < 1e-6


def _provas():
    """Cada prova é uma frase e uma função que devolve (o que veio, o que devia vir)."""

    def aceita(p):
        p.combinar(PLANO)
        return p.receber(_sinal(), "2025-07-01 09:31"), "aceito"

    def repetida(p):
        p.combinar(PLANO)
        p.receber(_sinal(), "2025-07-01 09:31")
        de_novo = p.receber(_sinal(), "2025-07-01 09:33")
        return (de_novo, p.placar("teste", "2025-07-01 09:40")["aceitos"]), ("repetido", 1)

    def mesmo_id(p):
        _dois_julgados(p)
        outra = p.receber(_sinal("a1", "2025-07-01 14:59"), "2025-07-01 15:00")
        return (outra, p.placar("teste", "2025-07-01 15:00")["aceitos"]), ("recusado", 2)

    def falta_campo(p):
        p.combinar(PLANO)
        sem = _sinal()
        del sem["feito_em"]
        return (p.receber(sem, "2025-07-01 09:31"), p.receber({}, "2025-07-01 09:31")), ("recusado", "recusado")

    def sem_combinado(p):
        return p.receber(_sinal(), "2025-07-01 09:31"), "recusado"

    def outra_versao(p):
        p.combinar(PLANO)
        return (p.receber(_sinal("a1", versao="2"), "2025-07-01 09:31"), p.receber(_sinal("a2", ativo="ETHUSDT"), "2025-07-01 09:31")), ("recusado", "recusado")

    def futuro(p):
        p.combinar(PLANO)
        return p.receber(_sinal(feito="2025-07-01 10:30"), "2025-07-01 09:31"), "recusado"

    def atrasada(p):
        p.combinar(PLANO)
        no_limite, passou = p.receber(_sinal("a1"), "2025-07-01 09:40"), p.receber(_sinal("a2"), "2025-07-01 09:41")
        return (no_limite, passou, p.placar("teste", "2025-07-01 09:45")["aceitos"]), ("aceito", "atrasado", 1)

    def plano_nao_muda(p):
        primeira, igual, outra = p.combinar(PLANO), p.combinar(dict(PLANO)), p.combinar({**PLANO, "acerto_minimo": 10.0})
        return (primeira, igual, outra), (True, True, False)

    def chegada(p):
        p.combinar(PLANO)
        for hora, valor in (("09:00", 1), ("10:00", 100), ("11:00", 200), ("12:00", 110), ("13:00", 300)):
            p.preco("BTCUSDT", f"2025-07-01 {hora}", valor)
        p.receber(_sinal(feito="2025-07-01 09:55"), "2025-07-01 10:00")
        return round(p.placar("teste", "2025-07-01 13:00")["ganho_do_sinal"], 6), 10.0

    def depois_da_chegada(p):
        p.combinar(PLANO)
        for hora, valor in (("10:00", 50), ("11:00", 100), ("12:00", 70), ("13:00", 120)):
            p.preco("BTCUSDT", f"2025-07-01 {hora}", valor)
        p.receber(_sinal(feito="2025-07-01 09:58"), "2025-07-01 10:05")
        return round(p.placar("teste", "2025-07-01 13:00")["ganho_do_sinal"], 6), 20.0

    def sem_olhar_o_futuro(p):
        _dois_julgados(p)
        antes, depois = p.placar("teste", "2025-07-01 11:59"), p.placar("teste", "2025-07-01 12:00")
        return (antes["julgados"], antes["ganho_do_sinal"], depois["julgados"]), (0, None, 1)

    def preco_que_falta(p):
        p.combinar(PLANO)
        for hora, valor in (("10:00", 100), ("11:00", 105), ("14:00", 130)):  # faltou o das 12:00
            p.preco("BTCUSDT", f"2025-07-01 {hora}", valor)
        p.receber(_sinal(), "2025-07-01 09:31")
        return (p.placar("teste", "2025-07-01 13:00")["julgados"], round(p.placar("teste", "2025-07-01 14:00")["ganho_do_sinal"], 6)), (0, 30.0)

    def sinal_e_operacao(p):
        _dois_julgados(p)
        x = p.placar("teste", "2025-07-01 15:00")
        sinal = 100 * ((110 / 100 - 1) + (90 / 120 - 1)) / 2
        operacao = 100 * ((110 * 0.99 / (100 * 1.01) - 1) + (90 * 0.99 / (120 * 1.01) - 1)) / 2
        return (x["acertos"], _perto(x["ganho_do_sinal"], sinal), _perto(x["ganho_da_operacao"], operacao)), (1, True, True)

    def provisorio(p):
        _dois_julgados(p)
        antes, fim = p.placar("teste", "2025-07-01 14:00"), p.placar("teste", "2025-07-01 15:00")
        return (antes["provisorio"], antes["veredito"], fim["provisorio"], fim["veredito"]), (True, None, False, "inconclusivo")

    def vereditos(p):
        saidas = []
        for nome, valores in (("sobe", (100, 110)), ("cai", (100, 90)), ("sobe pouco", (100, 101))):
            p.combinar({**PLANO, "estrategia": nome, "ativo": nome, "sinais": 1, "horas": 1})
            for hora, valor in zip(("10:00", "11:00"), valores, strict=True):
                p.preco(nome, f"2025-07-01 {hora}", valor)
            p.receber(_sinal(nome, estrategia=nome, ativo=nome), "2025-07-01 09:31")
            saidas.append(p.placar(nome, "2025-07-01 11:00")["veredito"])
        return tuple(saidas), ("aprovado", "reprovado", "inconclusivo")

    def depois_do_fim(p):
        _dois_julgados(p)
        p.receber(_sinal("a3", "2025-07-01 15:30"), "2025-07-01 15:31")
        for hora, valor in (("16:00", 100), ("18:00", 500)):
            p.preco("BTCUSDT", f"2025-07-01 {hora}", valor)
        x = p.placar("teste", "2025-07-01 18:00")
        return (x["aceitos"], x["julgados"], x["acertos"], x["veredito"]), (3, 2, 1, "inconclusivo")

    def silencio(p):
        p.combinar(PLANO)
        antes = p.placar("teste", "2025-07-01 09:00")["situacao"]
        p.receber({"tipo": "vivo", "estrategia": "teste"}, "2025-07-01 09:00")
        no_limite, passou = p.placar("teste", "2025-07-01 12:00")["situacao"], p.placar("teste", "2025-07-01 12:01")["situacao"]
        p.receber({"tipo": "vivo", "estrategia": "teste"}, "2025-07-01 12:05")
        return (antes, no_limite, passou, p.placar("teste", "2025-07-01 12:06")["situacao"]), ("esperando", "viva", "calada", "viva")

    def tela(p):
        p.combinar({**PLANO, "estrategia": "regra <b>x"})
        p.receber({"tipo": "vivo", "estrategia": "regra <b>x"}, "2025-07-01 09:00")
        pagina = p.tela("2025-07-01 18:00").lower()
        return ("provisório" in pagina, "calada" in pagina, "regra <b>x" in pagina, "regra &lt;b&gt;x" in pagina), (True, True, False, True)

    return {
        "aceita um sinal certo": aceita,
        "o sinal repetido não conta duas vezes": repetida,
        "o mesmo id com outro conteúdo é recusado": mesmo_id,
        "mensagem sem um campo é recusada": falta_campo,
        "sem combinado, nada vale": sem_combinado,
        "outra versão ou outro ativo é recusado": outra_versao,
        "sinal feito no futuro é recusado": futuro,
        "sinal atrasado não conta": atrasada,
        "o combinado não muda no meio": plano_nao_muda,
        "a entrada usa a hora da chegada": chegada,
        "a entrada nunca é um preço de antes da chegada": depois_da_chegada,
        "o placar não usa preço do futuro": sem_olhar_o_futuro,
        "se falta o preço da saída, espera o próximo": preco_que_falta,
        "o sinal e a operação têm contas separadas": sinal_e_operacao,
        "é provisório até o último sinal": provisorio,
        "os três vereditos": vereditos,
        "o que vem depois do fim não muda o veredito": depois_do_fim,
        "a estratégia calada gera aviso": silencio,
        "a tela avisa, e texto de fora não vira código": tela,
    }


def conferir_painel(Painel, mostrar: bool = True) -> list[str]:
    """Roda todas as provas, cada uma em um arquivo novo. Devolve os nomes das que falharam."""
    falhas, provas = [], _provas()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
        for n, (nome, prova) in enumerate(provas.items()):
            try:
                veio, devia = prova(Painel(str(Path(pasta) / f"{n}.db")))
                certo, recado = veio == devia, f"veio {veio}, e devia ser {devia}"
            except Exception as e:  # o painel é de outra pessoa: qualquer erro vira recado, e as outras provas continuam
                certo, recado = False, f"deu erro: {type(e).__name__}: {e}"
            falhas += [] if certo else [nome]
            if mostrar:
                print(f"ok       {nome}" if certo else f"confira  {nome}: {recado}")
        try:
            arquivo = str(Path(pasta) / "volta.db")
            _dois_julgados(Painel(arquivo))
            veio = Painel(arquivo).placar("teste", "2025-07-01 15:00")["julgados"]
            certo, recado = veio == 2, f"veio {veio}, e devia ser 2"
        except Exception as e:
            certo, recado = False, f"deu erro: {type(e).__name__}: {e}"
    nome = "fechar e abrir de novo não perde nada"
    falhas += [] if certo else [nome]
    if mostrar:
        print(f"ok       {nome}" if certo else f"confira  {nome}: {recado}")
        print(f"\n{len(provas) + 1 - len(falhas)} de {len(provas) + 1} provas")
    return falhas


def ultimas_horas(simbolo: str, quantas: int = 200, ler=urllib.request.urlopen) -> dict[str, float]:
    """O preço de abertura das últimas horas, na Binance: {"2025-07-01 09:00": 107000.0}. Não precisa de chave."""
    pedido = f"https://data-api.binance.vision/api/v3/klines?symbol={simbolo}&interval=1h&limit={quantas}"
    with ler(pedido, timeout=30) as r:
        linhas = json.load(r)
    return {(datetime(1970, 1, 1) + timedelta(milliseconds=x[0])).strftime("%Y-%m-%d %H:%M"): float(x[1]) for x in linhas}


def agora_de_verdade() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M")
