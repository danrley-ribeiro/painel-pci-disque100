# Painel: páginas e o que cada uma mostra

`streamlit run streamlit_app/app.py`. O painel lê a base comum (`data/database/grupo3.duckdb`) e as saídas dos modelos
em `data/processed`; não treina nada ao abrir.

**Barra lateral:**
- **Público:** crianças, adolescentes e idosos; só crianças e adolescentes; ou só pessoas idosas.
- **Região intermediária:** o estado ou uma das 7 regiões do IBGE.
- **Município:** com busca. Mostra a ficha do município e o destaca nos mapas.
- **Período:** fixo em 2021 a 06/2026 (o Disque 100 traz o identificador da denúncia só desde 2021).

**Navegação:** duas seções. **Análise** tem as sete páginas de resultados; **Sobre o trabalho** tem modelos e
validação, metodologia e dados.

Cada resultado de modelo aparece numa linha em linguagem simples, com a confiabilidade (confiável, indicativo ou
descartado). O nome técnico, a validação e a anotação de auditoria ficam em "Detalhes técnicos".

## Análise

| Página | O que mostra | Modelo por trás | Muda com o público? |
| :--- | :--- | :--- | :--- |
| Visão geral | Denúncias periciais por ano e por mês, Disque 100 × notificações da saúde, denúncias/ano a mais de 1 h e um resumo dos resultados (cenário recomendado, erro da previsão, próximo pico, zona de prioridade alta) | Resumo dos modelos abaixo | Sim |
| Vítimas e perfil | Série por grupo, quem é o suspeito, onde acontece, violações, crianças × idosos (tamanho da diferença em cada dimensão, modo "Comparar públicos" com os dois lado a lado e o teste de hipótese, denúncias por 100 mil), perfis que se repetem, denúncias sem grupo devolvidas a cada grupo | Comparação crianças × idosos (confiável), Apriori (indicativo), XGBoost do grupo vulnerável (confiável) | Sim; na comparação crianças × idosos os testes valem para o estado e só as denúncias por 100 mil seguem o território |
| Acesso à perícia | Mapa por tempo de carro (OSRM), taxa, bolsões, cobertura 4G/5G ou indício de subnotificação; taxa por faixa de tempo; onde a Saúde e o Disque 100 divergem; municípios isolados com sinal fraco (Anatel e Conexis) | Efeito da distância (indicativo), Moran/LISA (indicativo), indício de subnotificação (indicativo), distância e telefonia no registro (indicativo) | Sim |
| Previsibilidade | Séries mensais SINAN × Disque 100 por região, comparação dos erros e resultado da #53; crescimento, oscilação e métodos de série temporal | Conjunto da #31 (confiável); SARIMA, ETS, Theta, Prophet, XGBoost sozinho (indicativos); SINAN mensal (descartado) | Sim |
| Previsão e calendário | Horizonte publicado com datas explícitas, faixa regional de 80%, erro do recorte e orientações para cada mês | Conjunto da #31, com alvo próprio para cada público | Sim |
| Zonas prioritárias | Mapa das zonas, municípios foco, bolsões, municípios com indício de subnotificação, tabela e matriz taxa × tempo, escolha do número de zonas | K-Means ponderado (confiável), DBSCAN/HDBSCAN (indicativos), indício de subnotificação (indicativo) | Taxa, denúncias e indício sim; as zonas são fixas |
| Cenários | Denúncias/ano a mais de 1 h hoje e no cenário recomendado, tabela de cenários, custo × casos com custos editáveis e a referência deles, mapa, circuito e municípios | Otimização de localização (confiável), demanda por município (indicativo), p-mediana (descartada) | Os números do topo sim; a otimização é conjunta |

## Sobre o trabalho

| Página | O que mostra |
| :--- | :--- |
| Modelos e validação | Os 21 modelos e métodos com resultado, confiabilidade e anotação de auditoria; o funil do pipeline contra a contagem da análise preliminar; a validação contra o MDHC (2011 a 2019); as limitações |
| Metodologia | O que cada fase do CRISP-DM produziu e onde aparece no painel |
| Dados | Fontes da base comum, tabela municipal com busca e CSV, comandos para reproduzir, SHA-256 das saídas |

## Mapas

- **Tecnologia:** Plotly `Choroplethmap` sobre o mapa claro da CARTO.
- **Malha:** a do IBGE, simplificada (cerca de 400 m, topologia preservada) e lida uma vez por servidor.
- **Interação:** zoom com a roda do mouse; as camadas ligam e desligam ao lado do mapa; o município escolhido aparece
  em destaque.

## Custos da página Cenários

Os valores-padrão (R$ 1,90 mi/ano por núcleo e R$ 1,08 mi/ano por Unidade Móvel) são ordem de grandeza. Foram
montados com a prestação de contas 2022 da Polícia Civil de SC (<https://pc.sc.gov.br/?page_id=7341>) e com equipes
hipotéticas. A conta está em [`modelos/cenarios_cobertura.md`](modelos/cenarios_cobertura.md#referências-dos-custos).

## Roteiro curto para a demonstração

Total de 8 a 10 minutos:

1. **Visão geral:** volume, crescimento e o resumo dos resultados.
2. **Vítimas e perfil:** ligar "Comparar públicos" e escolher a relação vítima-suspeito para ver crianças e idosos
   lado a lado com o teste de hipótese.
3. **Acesso à perícia:** trocar a camada do mapa para o indício de subnotificação e escolher um município isolado
   (por exemplo, Santa Terezinha) para ver a ficha.
4. **Zonas prioritárias:** ligar "Indício de subnotificação" e ler na tabela quantos municípios de cada zona têm
   indício.
5. **Previsibilidade:** escolher a região de Blumenau, comparar as séries SINAN × Disque 100 e o erro das variantes
   da #53. Abrir os detalhes de correlação, sazonalidade e limites do experimento.
6. **Previsão e calendário:** manter o público e a região; ler o erro mensal e percorrer as orientações de envio,
   pico e acompanhamento.
7. **Cenários:** subir o custo da Unidade Móvel até a recomendação mudar.
8. **Modelos e validação:** filtrar "pouco conclusivo" e abrir uma anotação de auditoria.
9. **Público:** trocar para "Pessoas idosas" e voltar à Previsibilidade.


## Previsibilidade e Previsão e calendário

As duas páginas só têm resultado por região intermediária do IBGE (Blumenau, Caçador, Chapecó, Criciúma,
Florianópolis, Joinville e Lages, cada uma com o nome da cidade-polo). Com um município escolhido na barra lateral,
elas mostram a região dele. Em Santa Catarina, os gráficos somam as sete regiões, o que pode repetir denúncias
entre regiões; a faixa somada não é um intervalo estadual de 80% validado.

O painel só lê os arquivos de `data/processed`, sem treinar modelo nem recalcular nada:

| O que aparece | De onde vem |
| --- | --- |
| Séries SINAN × Disque 100, nos anos completos em comum | `sc_sus_disque100_series.parquet` |
| Erro das variantes com e sem SINAN | `sc_sus_disque100_erros.parquet` (`janela = movel`; em Santa Catarina, `Média simples regional`) |
| Correlação e sazonalidade | `sc_sus_disque100_correlacoes.parquet` (`diferenca_12m`, sem defasagem) e `sc_sus_disque100_sazonalidade.parquet` |
| Ganho do SINAN mensal e intervalo de 95% | `sc_sus_disque100_metricas.json` (`intervalos_ganho`, `sinan_mensal_3m` contra `sinan_anual_harmonizado`) |
| Histórico, previsão, faixa e pico | `sc_serie_mensal_pericial*.parquet` e `sc_previsao_pericial*.parquet` (sufixo `_criancas` ou `_idosos` por público) |
| Erro da previsão e período do teste | `sc_previsao_pericial_metricas.json` (`por_regiao` e `retroteste_movel`) |
| Calendário e "O que fazer em cada mês" | `sc_calendario_unidades_moveis*.parquet`, combinado com o `pico` da previsão |

SINAN (mês da notificação, município de residência) e Disque 100 (mês de cadastro, local da violação) são
registros diferentes, sem vínculo entre casos: os volumes não se somam. A correlação não mostra que uma fonte
antecipa a outra, e o SINAN mensal ficou fora da previsão publicada ([`modelos/sus_disque100.md`](modelos/sus_disque100.md)).
Quando um mês do SINAN tem menos da metade da mediana mensal do ano, como dezembro de 2024 e de 2025, a página
avisa que o registro veio incompleto da DIVE.

O horizonte da previsão é o publicado e não avança ao abrir a página: se já tiver meses passados, o painel avisa.
O envio da Unidade Móvel é um mês antes do pico; meses sem pico pedem acompanhamento, não significam ausência de
violência. O calendário é indicativo, mede denúncias e não exames, e não otimiza frota nem rotas.

Se algum arquivo da #53 faltar ou não bater com o sha256 registrado nas métricas, a Previsibilidade mostra um
aviso e mantém o resto da página.

## Vítimas e perfil: comparar públicos

O bloco "Crianças x idosos" usa todas as denúncias de SC de 2021 a 2025, não só as periciais. Os testes de hipótese
foram feitos para o estado e não mudam com a região nem com o município; só o gráfico de denúncias por 100 mil
segue o território da barra lateral. O público escolhido aparece marcado no título da coluna e com a linha mais
grossa no gráfico.

Com "Comparar públicos" ligado, a página mostra uma dimensão por vez, nos dois recortes da análise (todos os
registros ou só os com indício penal):

| O que aparece | De onde vem |
| --- | --- |
| Tabela das dimensões, com o tamanho da diferença | `sc_comparacao_publicos_testes.parquet` e `sc_comparacao_publicos_sintese.parquet` (`recorte = Todos os registros`) |
| Barras lado a lado, com as 8 categorias mais frequentes | `sc_comparacao_publicos_frequencias.parquet` (`tipo_contagem = denuncia_unica`, `percentual_validas`) |
| Barra cheia ou clara | `sc_comparacao_publicos_residuos.parquet` (`destaque` com resíduo positivo no público) |
| Hipótese nula e alternativa | `sc_comparacao_publicos_hipoteses.parquet` |
| Denúncias testadas, qui-quadrado, p ajustado e V de Cramér | `sc_comparacao_publicos_testes.parquet` (`n_criancas`, `n_idosos`, `qui2`, `gl`, `p_holm`, `v_cramer`) |
| Resultado, leitura para a perícia e limite | `sc_comparacao_publicos_sintese.parquet` (`situacao`, `resultado`, `leitura_pci`, `limitacao`) |
| Concentração no território | `sc_comparacao_publicos_concentracao.parquet` (último ano: `participacao_top_5_pct` e `indice_gini`) |
| Denúncias por 100 mil | `sc_comparacao_publicos_taxas.parquet`: linha `estado` ou, com região ou município, a soma de `denuncias_unicas` sobre a de `populacao_grupo` dos municípios do recorte |

Com dezenas de milhares de denúncias o p-valor sai sempre pequeno; o tamanho da diferença é lido pelo V de Cramér
e pelos resíduos. Denúncia não é crime confirmado, e as denúncias com vítimas dos dois grupos ficam fora dos testes
([`modelos/comparacao_publicos.md`](modelos/comparacao_publicos.md)). Num município pequeno, a taxa por 100 mil
oscila muito de um ano para o outro.

## Acesso à perícia e Zonas prioritárias: indício de subnotificação

As duas páginas mostram o indício da #54 no público da barra lateral. A análise só tem crianças e idosos: com os
dois públicos juntos, o mapa diz em qual deles o município tem indício e a ficha traz uma linha para cada um. A
região filtra o mapa e a contagem; o município abre a ficha.

| O que aparece | De onde vem |
| --- | --- |
| Camada "Indício de subnotificação" (Acesso) e marcação no mapa (Zonas) | `sc_subnotificacao_municipios.parquet`: `indicio`; sem sentido definido, `registro_baixo_dois_canais`; a marcação usa `indicio_subnotificacao` |
| Linha do indício na ficha municipal | `sc_subnotificacao_municipios.parquet` (`sinan`, `disque100`, `razao_suavizada`, `razao_referencia`) |
| "Onde a Saúde e o Disque 100 divergem" | contagem das classes do mesmo arquivo, nos municípios do recorte |
| Efeito da distância e da telefonia por público | `sc_registro_modelos.json` (`subnotificacao_distancia_publico`) |
| "Como ler o indício" | `sc_subnotificacao_metricas.json` (`ressalvas`) |
| Coluna "Municípios com indício de subnotificação" (Zonas) | `sc_subnotificacao_municipios.parquet` (`indicio_subnotificacao`), somado por zona nos 295 municípios |
| Indício nas zonas de prioridade alta e nas demais | `sc_subnotificacao_metricas.json` (`cruzamento_zonas`, `qualquer_indicio`) |

O indício aponta onde a Saúde (SINAN, município de residência) e o Disque 100 (município do fato) registram em
proporções muito diferentes da do município típico, ou onde os dois registram pouco. Não estima quantos casos
faltam e não se concentra nas zonas de prioridade alta ([`modelos/subnotificacao.md`](modelos/subnotificacao.md)).
O SINAN veio incompleto da DIVE em dezembro de 2024 e de 2025, e o indício soma os anos inteiros: a página avisa
em "Como ler o indício".

Se algum arquivo da #52 ou da #54 faltar ou não bater com o sha256 registrado nas métricas, a página mostra o
comando que gera a saída e mantém o resto.
