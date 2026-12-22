# Dados

Cada dado é uma pasta com o arquivo e uma `ficha.json`. Sem ficha completa, `abrir()` recusa o dado.

## O que a ficha diz

| Campo | Conteúdo |
|---|---|
| `nome`, `versao`, `criado_em` | Identificação. Mudou uma linha, muda a versão |
| `origem` | De onde veio, com endereço e data da coleta, ou como foi gerado |
| `licenca` | Nome da licença e endereço dos termos lidos |
| `pode_distribuir` | `sim` ou `nao`, conforme os termos |
| `arquivo`, `sha256`, `linhas` | O arquivo exato |
| `colunas` | O dicionário: nome, tipo, unidade e descrição |
| `limitacoes` | O que este dado não mostra |
| `vies_de_sobrevivencia` | `true` quando os ativos foram escolhidos hoje para olhar o passado |

## O que entra aqui

Fica no git só dado com `pode_distribuir: "sim"`. Os outros, como os da Binance, ficam em `dados/baixados/`, fora do git, e são baixados por script.

## O que existe

| Pasta | Conteúdo | Licença |
|---|---|---|
| `precos-simulados` | 500 dias de um preço sorteado. Não é ativo real | Feito pela MuziTrade |
| `candles-estragados` | Candles sorteados, com defeitos postos de propósito. Usado na AP09 | Feito pela MuziTrade |

## O que se baixa

| Nome | Conteúdo | Licença |
|---|---|---|
| `btc-1d-2021-2025` | Bitcoin em dólar, um candle por dia, de 2021 a 2025. Usado na AP02, na AP05 e na AP53 | Da Binance, sem uso comercial. Fica só no computador de quem baixou |
| `eth-1d-2021-2025` | Ethereum, no mesmo formato. Usado na AP05 | A mesma |
| `ouro-1d-2021-2025` | PAX Gold (PAXG), um token que acompanha o preço do ouro. Usado na AP05 | A mesma |
| `btc-1h-2025` | Bitcoin em dólar, um candle por hora, em 2025. Usado na AP08 | A mesma |
| `petr4-1d-2021-2025` | Petrobras (PETR4) na B3, um candle por dia, com o preço ajustado. Usado na AP11 e na AP57 | Do Yahoo Finance, para uso pessoal. Fica só no computador de quem baixou |
| `bova11-1d-2021-2025` | O fundo BOVA11, que acompanha o Ibovespa, no mesmo formato. Usado na AP57 | A mesma |

Para baixar, com o ambiente pronto: `.venv/bin/python dados/baixar.py btc-1d-2021-2025`, com o nome do dado no fim. O programa grava o arquivo e a ficha em `dados/baixados/`.
