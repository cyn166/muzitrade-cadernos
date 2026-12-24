"""Uma corretora de mentira, com preço de verdade, que falha sem avisar. Serve para provar um sistema antes de existir dinheiro."""

import numpy as np

from muzilab.sorteio import sorteio

FALHAS = {
    "ida perdida": "o pedido não chegou, e você só vê o silêncio",
    "volta perdida": "o pedido chegou, e a resposta se perdeu",
    "aviso repetido": "a mesma execução foi avisada duas vezes",
    "aviso perdido": "uma execução nunca foi avisada",
    "fora do ar": "por 12 minutos, nada responde",
    "preço parado": "por 20 minutos, o preço chega sem mudar de hora",
    "queda do programa": "o seu programa morre logo depois de mandar a ordem",
    "ordem estranha": "aparece na conta uma execução que não é sua",
}
DE_ORDEM = ("ida perdida", "volta perdida", "queda do programa")
DE_AVISO = ("aviso repetido", "aviso perdido")


class ProgramaCaiu(BaseException):
    """Não é um erro para tratar: é a energia que acabou. Só o que está gravado em arquivo continua."""


class Corretora:
    """Um minuto por vez. As ordens são a mercado, e as maiores do que 20 saem em duas partes.

    precos: um preço por minuto.   falhas: uma lista de (minuto, tipo). Sem ela, a semente sorteia oito, em horas que você não vê.
    """

    def __init__(self, precos, falhas=None, semente=None):
        self.precos, self.minuto = [float(p) for p in precos], -1
        if falhas is None:
            sorte = sorteio(semente)
            quando = np.sort(sorte.choice(np.arange(60, len(self.precos) - 120), 8, replace=False))
            falhas = list(zip(quando.tolist(), sorte.permutation(list(FALHAS)).tolist(), strict=True))
        for _, tipo in falhas:
            if tipo not in FALHAS:
                raise ValueError(f"não conheço a falha {tipo!r}. As que existem: {', '.join(FALHAS)}")
        self._espera, self._houve = sorted(falhas), []
        self._ordens, self._execucoes, self._avisos, self._partes = {}, [], [], []
        self._fora_ate = self._preco_parado_ate = -1
        self._hora_do_preco = 0

    # o tempo

    def avancar(self):
        self.minuto += 1
        for falha in [f for f in self._espera if f[0] <= self.minuto and f[1] not in DE_ORDEM + DE_AVISO]:
            self._usar(falha)
            if falha[1] == "fora do ar":
                self._fora_ate = self.minuto + 12
            elif falha[1] == "preço parado":
                self._preco_parado_ate = self.minuto + 20
            else:
                self._executar("de-outra-pessoa", -7)
        if self.minuto >= self._preco_parado_ate:
            self._hora_do_preco = self.minuto
        for parte in [p for p in self._partes if p[0] <= self.minuto]:
            self._partes.remove(parte)
            self._executar(*parte[1:])

    def _usar(self, falha):
        self._espera.remove(falha)
        self._houve.append((self.minuto, falha[1]))

    def _tira(self, tipos):
        """A próxima falha destes tipos que já venceu, se houver."""
        falha = next((f for f in self._espera if f[0] <= self.minuto and f[1] in tipos), None)
        if falha:
            self._usar(falha)
        return falha[1] if falha else ""

    def _executar(self, nome, quantidade):
        execucao = {"numero": len(self._execucoes) + 1, "nome": nome, "quantidade": quantidade, "preco": self.precos[self.minuto], "minuto": self.minuto}
        self._execucoes.append(execucao)
        falha = self._tira(DE_AVISO) if nome != "de-outra-pessoa" else ""
        if falha != "aviso perdido" and nome != "de-outra-pessoa" and self.minuto >= self._fora_ate:
            self._avisos += [execucao] * (2 if falha == "aviso repetido" else 1)

    def _responde(self):
        if self.minuto < self._fora_ate:
            raise TimeoutError("a corretora não respondeu")

    # o que o seu programa pode chamar

    def preco(self):
        """(minuto em que o preço nasceu, preço). O preço parado não dá erro nenhum: só a hora dele conta."""
        self._responde()
        return self._hora_do_preco, self.precos[self._hora_do_preco]

    def enviar(self, nome, quantidade):
        """Quantidade positiva compra, e negativa vende. Nome repetido NÃO é barrado: vira outra ordem."""
        self._responde()
        falha = self._tira(DE_ORDEM)
        if falha == "ida perdida":
            raise TimeoutError("a corretora não respondeu")
        if quantidade == 0:
            return "recusada"
        self._ordens[nome] = self._ordens.get(nome, 0) + quantidade
        agora = quantidade if abs(quantidade) <= 20 else quantidade // 2
        self._executar(nome, agora)
        if agora != quantidade:
            self._partes.append((self.minuto + 3, nome, quantidade - agora))
        if falha == "volta perdida":
            raise TimeoutError("a corretora não respondeu")
        if falha == "queda do programa":
            raise ProgramaCaiu
        return "aceita"

    def consultar(self, nome):
        """Quanto foi pedido com este nome, ou None se ela nunca viu a ordem."""
        self._responde()
        return self._ordens.get(nome)

    def avisos(self):
        """As execuções que chegaram desde a última vez. Pode vir repetida, e pode faltar."""
        self._responde()
        saem, self._avisos = self._avisos, []
        return saem

    def execucoes(self):
        """A lista completa da conta. É a fonte da verdade, e a mais demorada de pedir."""
        self._responde()
        return [dict(e) for e in self._execucoes]

    # só depois do fim

    def revelar(self):
        """(minuto, tipo) de cada falha que aconteceu. Abra só depois da sua ficha pronta."""
        return sorted(self._houve)

    def verdade(self):
        """O que a conta tem de verdade, sem depender de resposta: pedidos por nome e execuções."""
        return dict(self._ordens), [dict(e) for e in self._execucoes]
