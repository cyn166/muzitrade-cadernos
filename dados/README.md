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
| `petrobras-balancos` | Receita, lucro, ativo e patrimônio da Petrobras por trimestre, com o dia em que cada número foi entregue. Usado na AP15 | Dados abertos da CVM (ODbL) |
| `livro-simulado` | 240 fotos sorteadas de um livro de ofertas, uma por minuto. Usado na AP17 e na AP40 | Feito pela MuziTrade |
| `ordens-simuladas` | Uma hora de ordens sorteadas, com a hora em que entraram e saíram. Usado na AP18 | Feito pela MuziTrade |
| `negocios-simulados` | Os negócios da mesma hora, com o lado de quem teve pressa. Usado na AP18 | Feito pela MuziTrade |
| `empresas-simuladas` | Preços sorteados de empresas inventadas, com defeitos postos de propósito. Usado na AP23 | Feito pela MuziTrade |

## O que se baixa

| Nome | Conteúdo | Licença |
|---|---|---|
| `btc-1d-2021-2025` | Bitcoin em dólar, um candle por dia, de 2021 a 2025. Usado na AP02, na AP05, na AP13, na AP16 e na AP53 | Da Binance, sem uso comercial. Fica só no computador de quem baixou |
| `eth-1d-2021-2025` | Ethereum, no mesmo formato. Usado na AP05 | A mesma |
| `ouro-1d-2021-2025` | PAX Gold (PAXG), um token que acompanha o preço do ouro. Usado na AP05 | A mesma |
| `btc-1h-2025` | Bitcoin em dólar, um candle por hora, em 2025. Usado na AP08 | A mesma |
| `petr4-1d-2021-2025` | Petrobras (PETR4) na B3, um candle por dia, com o preço ajustado. Usado na AP11, na AP15 e na AP57 | Do Yahoo Finance, para uso pessoal. Fica só no computador de quem baixou |
| `bova11-1d-2021-2025` | O fundo BOVA11, que acompanha o Ibovespa, no mesmo formato. Usado na AP57 | A mesma |
| `btc-perpetuo-1d-2023-2025` | O perpétuo de Bitcoin, um dia por linha, com funding e contratos em aberto. Usado na AP13 e na AP14. Demora cerca de um minuto | Da Binance, sem uso comercial. Fica só no computador de quem baixou |
| `btc-perpetuo-1h-2020-2023` | O perpétuo de Bitcoin, uma hora por linha, com o funding, de 2020 a 2023. Usado no livro Stops e Alvos | A mesma |
| `btc-perpetuo-1h-2024-2025` | O mesmo contrato e o mesmo formato, em 2024 e 2025. Usado no livro Stops e Alvos e na AP59 | A mesma |
| `eth-perpetuo-1h-2024-2025` | O perpétuo de Ethereum, no mesmo formato. Usado no livro Stops e Alvos | A mesma |
| `sol-perpetuo-1h-2024-2025` | O perpétuo de Solana, no mesmo formato. Usado no livro Stops e Alvos | A mesma |
| `btc-cofre-1h-2026` | O perpétuo de Bitcoin de janeiro a novembro de 2026, guardado para o teste final do livro Stops e Alvos. Só abra depois de escrever as suas regras | A mesma |
| `btc-perpetuo-1m-2023` | O perpétuo de Bitcoin, minuto a minuto, em 2023, com o preço de marcação ao lado. Usado no livro Stops e Alvos. Demora cerca de um minuto | A mesma |
| `btc-perpetuo-1m-2025-10` | O mesmo, em outubro de 2025. Usado no livro Stops e Alvos | A mesma |
| `btc-profundidade-2025-10` | Quanto havia no livro do Bitcoin, minuto a minuto, em 9 e 10 de outubro de 2025. Usado na AP17 | A mesma |
| `arb-1d-2023-2025` | O token Arbitrum (ARB) em dólar, um candle por dia. Usado na AP16 | A mesma |
| `ipca-2021-2025` | A inflação de cada mês, com o dia em que o IBGE publicou. Usado na AP15 | Banco Central e IBGE. Veja a ficha que vem com o arquivo |
| `cesta-1d-2021-2025` | Quatro moedas e quatro papéis da B3 na mesma tabela. Usado da AP19 à AP22 | Da Binance e do Yahoo Finance, para uso pessoal |
| `mercados-1d-2016-2025` | Moedas, ações e fundos do Brasil e dos Estados Unidos, 26 ativos em dez anos, na mesma tabela. Usado da AP25 à AP33. Demora cerca de um minuto | A mesma |
| `pares-1d-2010-2025` | Trinta ações de cinco setores e seis fundos dos Estados Unidos, com o fechamento ajustado. Usado no livro Pares e Arbitragem Estatística e na AP34. Demora cerca de um minuto | Yahoo Finance, sem licença para distribuir |
| `volatilidade-implicita-1d-2016-2025` | Dois índices de volatilidade implícita, em % ao ano: o VIX, da bolsa americana, de 2016 a 2025, e o DVOL, do Bitcoin, de março de 2021 a 2025. Usado no livro Volatilidade e Regimes de Mercado | Yahoo Finance e Deribit |
| `fatores-eua-1963-2025` | Bolsa, tamanho, valor, lucro, investimento, momentum e reversão dos Estados Unidos, por mês, de julho de 1963 a 2025. Usado na AP35 e no livro Fatores Quantitativos | Da biblioteca de Kenneth French, com direitos de Fama e French. Só para uso próprio: fica no computador de quem baixou |
| `setores-eua-1963-2025` | O retorno de 49 setores das ações dos Estados Unidos, por mês, com as empresas que já saíram da bolsa. Usado na AP35 | A mesma |
| `fatores-brasil-2001-2025` | Os mesmos fatores no Brasil, calculados pelo NEFIN, da USP. Usado no livro Fatores Quantitativos | Do NEFIN. Os termos de uso não foram confirmados: fica só no computador de quem baixou |
| `moedas-semana-2018-2025` | Todas as moedas que já tiveram par com USDT na Binance, por semana, com as que saíram. Usado na AP36. Demora cerca de um minuto | Da Binance, sem uso comercial. Fica só no computador de quem baixou |
| `btc-1m-2025-10` | Bitcoin em dólar, minuto a minuto, em outubro de 2025. Usado no livro Execução Algorítmica | A mesma |
| `btc-coinbase-1m-2025-10` | Bitcoin e USDT em dólar na Coinbase, minuto a minuto, de 8 a 12 de outubro de 2025. Usado no livro Microestrutura: Modelos, Praças e Cascatas e na AP39 | Da Coinbase, sem licença para distribuir. Só para uso próprio |
| `dash-topo-1s-2024-03-04` | O melhor preço de cada lado do contrato de Dash, segundo a segundo, em um dia, com o fluxo de ordens. Usado no mesmo livro e na AP38 | Da Binance, sem uso comercial. Fica só no computador de quem baixou |
| `ltc-negocios-2025-10-08` | Cada negócio de Litecoin em um dia, com a hora e o lado de quem teve pressa. Usado no mesmo livro e na AP37 | A mesma |

Para baixar, com o ambiente pronto: `.venv/bin/python dados/baixar.py btc-1d-2021-2025`, com o nome do dado no fim. O programa grava o arquivo e a ficha em `dados/baixados/`.
