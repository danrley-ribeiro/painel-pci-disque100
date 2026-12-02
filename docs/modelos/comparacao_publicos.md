# Crianças e adolescentes x pessoas idosas nas denúncias (#52)

Código em [`modelagem/comparacao_publicos/`](../../modelagem/comparacao_publicos/); visão geral das
modelagens em [`modelagem/README.md`](../../modelagem/README.md).

```bash
python -m modelagem.comparacao_publicos   # depois de python -m pipeline montar; ~40 s
```

## Objetivo e tipo de modelo

Comparar as denúncias do Disque 100 em Santa Catarina que envolvem crianças e adolescentes com as que envolvem
pessoas idosas, dimensão por dimensão, e discutir o que as diferenças podem significar para a Polícia Científica.

- **Tipo de saída: testes de hipóteses.** Qui-quadrado de independência 2×k por dimensão, com correção de Holm,
  V de Cramér como tamanho do efeito e resíduos padronizados ajustados para apontar as categorias que mais pesam.
- **Taxas descritivas:** denúncias únicas por 100 mil habitantes de cada público, por município e no estado.

## Hipóteses definidas antes dos resultados

Em cada dimensão, H0 é distribuição igual nos dois públicos e H1 é associação entre público e categoria.

1. **Tipo de violação:** verificar se as categorias sexuais pesam mais entre crianças e adolescentes.
2. **Classificação sexual:** a proporção de denúncias com violência sexual é maior entre crianças e adolescentes.
3. **Relação com o suspeito:** verificar se filhos, familiares e cuidadores aparecem mais entre pessoas idosas.
4. **Local da violação:** verificar diferenças de local, incluindo domicílio e via pública.
5. **Domicílio x via pública:** só entre as denúncias classificadas num desses dois locais.
6. **Caráter emergencial.**
7. **Gênero da vítima.**
8. **Município do fato:** verificar se as denúncias de pessoas idosas se concentram em menos municípios.

## Bases utilizadas

| Base | Uso |
| :--- | :--- |
| `disque100.registros_sc` | Todas as violações de 2021 a 2025 com vítima criança/adolescente (0 a 17) ou idosa (60+). O recorte com indício penal usa a marcação `indicio_penal` da #46 |
| `ibge.populacao_faixa_etaria` (2022) | Estrutura etária de cada município: 0 a 14 + 3/5 de 15 a 19 anos (aproxima 0 a 17) e 60 anos ou mais |
| `ibge.populacao_anual` | População total de cada ano; 2023 fica na média de 2022 e 2024 |
| `geo.dim_municipios` | Os 295 municípios, inclusive os sem denúncia |

A base é o universo das denúncias dos dois públicos, não o recorte pericial da #31/#32 (`disque100.fato_denuncias`).
Por isso os totais daqui são maiores que os da previsão e das zonas. A população usa a mesma regra da #10 e da #54,
em `modelagem/_compartilhado.py`.

## Método

- **Unidade:** a denúncia única por público. Uma denúncia tem várias violações; o valor de cada dimensão é a moda
  das violações (empate em ordem alfabética). A classificação sexual é a exceção: a denúncia conta como sexual quando
  tem ao menos uma violação sexual, porque a moda esconderia a violência sexual registrada junto com outras.
- **Independência:** as denúncias com vítimas dos dois públicos (25) aparecem nas frequências, mas saem dos testes.
- **Categorias raras:** categorias com frequência conjunta abaixo da que garante valor esperado 5 viram "Outros" no
  teste; as frequências completas ficam na tabela descritiva. Com menos de duas categorias o teste não é feito.
- **Correção:** Holm sobre os 16 testes (8 dimensões × 2 recortes: todas as denúncias e só as com indício penal).
- **Leitura:** com 65 mil denúncias, qualquer diferença pequena dá p-valor baixo. O que importa é o V de Cramér
  (efeito) e os resíduos (onde está a diferença).
- **Taxas:** a linha estadual soma as denúncias municipais e divide pela população dos 295 municípios. Uma denúncia
  com vítimas em dois municípios conta nos dois.
- **Concentração:** participação dos 5 maiores municípios, Gini e HHI, contando os municípios sem denúncia como zero.

## Resultados

Todas as 16 hipóteses de diferença se sustentam depois de Holm, e nenhum teste ficou com valor esperado abaixo de 5.
O tamanho do efeito muda muito entre as dimensões:

| Dimensão | V de Cramér (todas) | V de Cramér (indício penal) | Onde está a diferença |
| :--- | ---: | ---: | :--- |
| Relação com o suspeito | 0,878 | 0,880 | Filho(a) é o suspeito típico nas denúncias de idosos; mãe e pai nas de crianças |
| Local da violação | 0,412 | 0,410 | Casa da vítima pesa mais em idosos; casa onde moram vítima e suspeito, em crianças |
| Tipo de violação | 0,352 | 0,310 | Abandono pesa mais em idosos; proteção à infância, em crianças |
| Classificação sexual | 0,232 | 0,243 | 14,96% das denúncias de crianças têm violação sexual, contra 0,78% das de idosos |
| Município do fato | 0,223 | 0,223 | Florianópolis e São Bento do Sul pesam mais em crianças; Concórdia, em idosos |
| Caráter emergencial | 0,203 | 0,203 | Risco iminente de morte pesa mais em idosos; flagrante, em crianças |
| Gênero da vítima | 0,113 | 0,109 | Feminino pesa mais em idosos; masculino, em crianças |
| Domicílio x via pública | 0,060 | 0,060 | Quase tudo é domicílio nos dois (98,2% e 99,6%); efeito pequeno |

O caráter emergencial só está preenchido em cerca de 3% das denúncias: o teste vale para esse subconjunto.

**Taxas estaduais (denúncias únicas por 100 mil habitantes do público):**

| Ano | Crianças e adolescentes | Pessoas idosas |
| :--- | ---: | ---: |
| 2021 | 192,1 | 219,6 |
| 2022 | 311,8 | 286,0 |
| 2023 | 495,7 | 418,8 |
| 2024 | 638,9 | 545,5 |
| 2025 | 672,7 | 526,0 |

**Concentração:** a direção não é consistente. O Gini é maior entre idosos em 4 dos 5 anos, mas o HHI e a
participação dos 5 maiores municípios são maiores entre idosos em só 1 dos 5. Não dá para dizer que as denúncias de
idosos se concentram em menos municípios.

**Para a PCI (exploratório):** a relação com o suspeito é a maior diferença entre os públicos e pode orientar a
coleta de contexto e a escuta. A violência sexual, muito mais frequente entre crianças, pode orientar a preparação de
equipes e fluxos. As denúncias não confirmam crime, autoria nem perícia realizada.

## Contrato de saída — versão 1

Arquivos em `data/processed`:

| Arquivo | Conteúdo |
| :--- | :--- |
| `sc_comparacao_publicos_testes.parquet` | Um teste por recorte e dimensão: n, cobertura, categorias, qui², gl, p, p de Holm, V de Cramér, menor esperado |
| `sc_comparacao_publicos_residuos.parquet` | Observado, esperado, resíduo de Pearson e ajustado por célula, com `destaque` quando \|z\| >= 1,96 |
| `sc_comparacao_publicos_frequencias.parquet` | Frequências por categoria original: denúncias únicas (`tipo_contagem = denuncia_unica`) e violações (`registro_de_violacao`) |
| `sc_comparacao_publicos_taxas.parquet` | Denúncias, indício penal, população e taxas por 100 mil; `nivel` = `municipio` (com `cod_ibge`) ou `estado` |
| `sc_comparacao_publicos_concentracao.parquet` | Top 5, Gini e HHI por ano e público |
| `sc_comparacao_publicos_hipoteses.parquet` | As hipóteses e a direção esperada, definidas antes dos resultados |
| `sc_comparacao_publicos_sintese.parquet` | Situação de cada hipótese, resultado, células de destaque e leitura para a PCI |
| `sc_comparacao_publicos_metricas.json` | Método, bases, cobertura por arquivo, resultado das hipóteses, taxas estaduais, versões e SHA-256 |

## Limitações

- O indício penal é classificação automática pela taxonomia; não é crime confirmado, laudo nem demanda observada.
- O Disque 100 mede denúncias registradas, sujeitas à subnotificação e ao acesso ao canal; não mede prevalência.
- A população de 0 a 17 anos aproxima 15 a 17 por 3/5 da faixa de 15 a 19, e a estrutura etária é a de 2022 em
  todos os anos.
- Registros sem município identificado ficam fora das taxas e da dimensão territorial, mas entram nas demais.
- A concentração descreve registros; não mede carga de trabalho pericial.
