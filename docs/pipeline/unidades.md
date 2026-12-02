# Fonte unidades (#49)

Unidades da Polícia Científica de SC (PCI-SC), raspadas do portal oficial.

## Rodar

```bash
python -m pipeline unidades
```

Grava em `data/database/fontes/fonte_unidades.duckdb` e atualiza
`data/processed/unidades_policia_cientifica_sc.json`, que é o arquivo que a
fonte geo lê. Depois de rodar, rode `python -m pipeline geo` para a
acessibilidade usar as coordenadas novas e `python -m pipeline montar`.

Rodar de novo não duplica nada: a tabela é regravada inteira, uma linha por
unidade (chave `slug`). Se o portal não mudou, nada é reprocessado.

## O que é coletado

A lista de unidades em <https://www.policiacientifica.sc.gov.br/unidades/> e
a página de cada uma. Unidade nova no portal entra sozinha; unidade que sumiu
da lista continua sendo buscada pelo endereço conhecido e fica com
`na_lista_do_portal = false`.

De cada página: nome, sigla (ex.: PCI/SCRI/NRARA), tipo (superintendência ou
núcleo), superintendência a que responde, responsável, e-mail e, de cada
serviço (identificação, medicina legal, criminalística), endereço, telefone,
horário e o ponto do mapa.

## Tabelas (esquema `unidades`)

| Tabela | Para quê |
| :--- | :--- |
| `pci_unidades` | uma linha por unidade, com `cod_ibge`, coordenada e contato |
| `pci_servicos` | um bloco por serviço de cada unidade |

Colunas: [`docs/dados/unidades_dicionario.md`](../dados/unidades_dicionario.md).

## Coordenadas

A coordenada vem do mapa da página da unidade, que aponta para o prédio. O
levantamento anterior usava o centro da cidade. Quando a página não tem mapa,
vale a coordenada da referência em `config/fontes/unidades.toml`. Se as duas
ficarem a mais de 5 km uma da outra, a unidade sai com `conferir_coordenada = true`.

O município (`cod_ibge`) de cada unidade também está na referência do TOML.
Unidade nova que não esteja lá recebe o município pelo nome da página
(`origem_municipio = nome_da_pagina`) e deve ser conferida e incluída no TOML.

## Polícia Civil

Não há dado aberto das delegacias da Polícia Civil de SC. O portal da PC-SC
só tem uma consulta por município
(<https://sistemas.pc.sc.gov.br/publicacoes/pesquisa.unidades.php>), sem
download nem API. Por isso a Polícia Civil não entra nesta fonte.

## Notebooks

Passo a passo da fonte em [`notebooks/unidades/`](../../notebooks/unidades/README.md).
