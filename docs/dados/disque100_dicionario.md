# Dicionário Disque 100 (#46)

Esquema `disque100`; descrições extraídas dos comentários da base.

Chave municipal: `cod_ibge` (texto, 7 dígitos), junção com `geo.dim_municipios`.

`fato_denuncias` é a base final pericial de crianças e idosos (#2/#46). `registros_sc` conserva o universo completo exclusivamente para auditoria do funil. Data de cadastro e relação vítima-suspeito são preservadas na base final (#41).

## ajustes_municipios

Mudanças de município contra a referência legada; correlação pela ordem da linha de SC no mesmo arquivo.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `ano` | `BIGINT` | Ano do arquivo |
| `semestre` | `BIGINT` | Semestre do arquivo |
| `municipio_original` | `VARCHAR` | Valor na fonte |
| `codigo_anterior` | `VARCHAR` | Código da referência legada, incluindo o sentinela 4200000 |
| `cod_ibge` | `VARCHAR` | Código validado pela fonte geo |
| `registros` | `BIGINT` | Quantidade de registros com a mesma alteração |

## conciliacao_ano

Comparação anual com a base do gerador legado, sem modificar a referência.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `ano` | `BIGINT` | Ano do arquivo |
| `registros` | `BIGINT` | Registros atuais |
| `registros_anteriores` | `BIGINT` | Registros na base anterior |
| `diferenca_registros` | `BIGINT` | Registros atuais menos anteriores |
| `denuncias` | `BIGINT` | Denúncias distintas confiáveis atuais |
| `denuncias_anteriores` | `BIGINT` | Denúncias distintas confiáveis anteriores |
| `diferenca_denuncias` | `BIGINT` | Denúncias atuais menos anteriores |
| `penal` | `BIGINT` | Registros com indício penal atuais |
| `penal_anterior` | `BIGINT` | Registros com indício penal anteriores |
| `diferenca_penal` | `BIGINT` | Registros penais atuais menos anteriores |

## fato_denuncias

Base analítica final (#2/#46): demanda pericial de crianças e idosos desde 2021, com município e grupo identificados.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `grupo_vulneravel` | `VARCHAR` | Grupo vulnerável declarado: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `subgrupo_violacao` | `VARCHAR` | Subgrupo de violação declarado: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `genero_vitima` | `VARCHAR` | Gênero/sexo da vítima: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `faixa_etaria_vitima` | `VARCHAR` | Faixa etária/idade da vítima: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `deficiencia_vitima` | `VARCHAR` | Deficiência declarada: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `orientacao_sexual_vitima` | `VARCHAR` | Orientação sexual declarada: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `vitima_presa` | `VARCHAR` | Situação de prisão da vítima: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `violacao` | `VARCHAR` | Descrição original da violação em maiúsculas, com marcadores de ausência como NULL |
| `motivacao` | `VARCHAR` | Motivação declarada (não confundir com relação vítima-suspeito): categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `relacao_vitima_suspeito` | `VARCHAR` | Relação vítima-suspeito em maiúsculas, sem acentos/pontuação, com ausência como NULL |
| `cenario_violacao` | `VARCHAR` | Cenário da violação: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `denuncia_emergencial` | `VARCHAR` | Caráter emergencial da denúncia: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `suspeito_preso` | `VARCHAR` | Situação de prisão do suspeito: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `categoria_penal` | `VARCHAR` | Categoria atribuída pela primeira regra aplicável da taxonomia existente |
| `grau_certeza` | `VARCHAR` | Grau atribuído pela regra de classificação penal |
| `orgao_prioritario` | `VARCHAR` | Órgão de encaminhamento indicado pela regra de classificação |
| `fundamentacao_legal` | `VARCHAR` | Referência legal da regra de classificação existente |
| `id_fato` | `VARCHAR` | Identificador estável do registro: recurso e número da linha original (antes de filtrar SC) |
| `arquivo_origem` | `VARCHAR` | Nome do Parquet de origem sincronizado pela #45 |
| `uf` | `VARCHAR` | Sigla da UF informada pela fonte, normalizada e filtrada para SC |
| `cod_ibge` | `VARCHAR` | Código IBGE de 7 dígitos, validado em geo.dim_municipios; NULL se não identificado |
| `municipio_original` | `VARCHAR` | Município na fonte, sem alteração, para rastrear a resolução geográfica |
| `municipio_status` | `VARCHAR` | ok ou nao_identificado; ausência não exclui o registro da fato |
| `identificador_original` | `VARCHAR` | Identificador informado na fonte, de denúncia ou de par vítima-suspeito |
| `id_denuncia` | `VARCHAR` | Hash oficial da denúncia (desde 2020/2); NULL quando só há hash do par ou não há identificador |
| `id_par_vitima_suspeito` | `VARCHAR` | Hash do par vítima-suspeito em 2020/1, que não deve ser contado como denúncia |
| `data_cadastro_original` | `VARCHAR` | Data de cadastro/denúncia/atendimento como veio da fonte |
| `data_cadastro_status` | `VARCHAR` | ok, ausente ou invalida; valor inválido é preservado no campo original |
| `relacao_vitima_suspeito_original` | `VARCHAR` | Relação vítima-suspeito como veio da fonte |
| `grupo_primario` | `VARCHAR` | Grupo prioritário escolhido para visualização; as flags podem se sobrepor |
| `linha_origem` | `BIGINT` | Linha original, começando em 1; preserva repetições legítimas dos microdados |
| `ano` | `BIGINT` | Ano do arquivo publicado, usado no funil; não é derivado da data de cadastro |
| `semestre` | `BIGINT` | Semestre do arquivo (0 para os arquivos anuais de 2011 a 2019) |
| `grain_denuncia_confiavel` | `BIGINT` | 1 quando id_denuncia é um identificador oficial preenchido; 0 nos demais casos |
| `indicio_penal` | `BIGINT` | Indício penal por regras do classificador existente; não equivale a demanda pericial |
| `qtd_grupos` | `BIGINT` | Quantidade de flags de grupo marcadas no registro |
| `sem_grupo` | `BIGINT` | 1 quando nenhuma flag de grupo foi identificada; 0 nos demais casos |
| `is_crianca` | `BIGINT` | Flag de pertencimento ao grupo crianca, inferida pelo classificador existente (0/1) |
| `is_mulher` | `BIGINT` | Flag de pertencimento ao grupo mulher, inferida pelo classificador existente (0/1) |
| `is_idoso` | `BIGINT` | Flag de pertencimento ao grupo idoso, inferida pelo classificador existente (0/1) |
| `is_pcd` | `BIGINT` | Flag de pertencimento ao grupo pcd, inferida pelo classificador existente (0/1) |
| `is_lgbtqia` | `BIGINT` | Flag de pertencimento ao grupo lgbtqia, inferida pelo classificador existente (0/1) |
| `is_prisional_rua` | `BIGINT` | Flag de pertencimento ao grupo prisional_rua, inferida pelo classificador existente (0/1) |
| `data_cadastro` | `TIMESTAMP` | Data e hora interpretadas, sem fuso na fonte; precisão até microssegundos |
| `grupo_vulneravel_coluna_presente` | `BOOLEAN` | Indica se o arquivo possui a coluna de grupo; falsa em 2023/1 |
| `_bronze_sha` | `VARCHAR` | Primeiros 16 dígitos do SHA-256 do bronze, completo no inventário e em meta.cargas |
| `_coletado_em` | `VARCHAR` | Instante de chegada da versão do bronze em UTC, em texto ISO 8601 |
| `municipio_nome` | `VARCHAR` | Nome oficial do município na referência geo; NULL quando não identificado |
| `regiao_intermediaria` | `VARCHAR` | Região intermediária do município na referência geo |
| `regiao_imediata` | `VARCHAR` | Região imediata do município na referência geo |

## fato_pericial_criancas_idosos

Recorte final da N2: crianças ou idosos, com demanda pericial e município válido.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `grupo_vulneravel` | `VARCHAR` | Grupo vulnerável declarado: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `subgrupo_violacao` | `VARCHAR` | Subgrupo de violação declarado: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `genero_vitima` | `VARCHAR` | Gênero/sexo da vítima: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `faixa_etaria_vitima` | `VARCHAR` | Faixa etária/idade da vítima: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `deficiencia_vitima` | `VARCHAR` | Deficiência declarada: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `orientacao_sexual_vitima` | `VARCHAR` | Orientação sexual declarada: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `vitima_presa` | `VARCHAR` | Situação de prisão da vítima: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `violacao` | `VARCHAR` | Descrição original da violação em maiúsculas, com marcadores de ausência como NULL |
| `motivacao` | `VARCHAR` | Motivação declarada (não confundir com relação vítima-suspeito): categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `relacao_vitima_suspeito` | `VARCHAR` | Relação vítima-suspeito em maiúsculas, sem acentos/pontuação, com ausência como NULL |
| `cenario_violacao` | `VARCHAR` | Cenário da violação: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `denuncia_emergencial` | `VARCHAR` | Caráter emergencial da denúncia: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `suspeito_preso` | `VARCHAR` | Situação de prisão do suspeito: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `categoria_penal` | `VARCHAR` | Categoria atribuída pela primeira regra aplicável da taxonomia existente |
| `grau_certeza` | `VARCHAR` | Grau atribuído pela regra de classificação penal |
| `orgao_prioritario` | `VARCHAR` | Órgão de encaminhamento indicado pela regra de classificação |
| `fundamentacao_legal` | `VARCHAR` | Referência legal da regra de classificação existente |
| `id_fato` | `VARCHAR` | Identificador estável do registro: recurso e número da linha original (antes de filtrar SC) |
| `arquivo_origem` | `VARCHAR` | Nome do Parquet de origem sincronizado pela #45 |
| `uf` | `VARCHAR` | Sigla da UF informada pela fonte, normalizada e filtrada para SC |
| `cod_ibge` | `VARCHAR` | Código IBGE de 7 dígitos, validado em geo.dim_municipios; NULL se não identificado |
| `municipio_original` | `VARCHAR` | Município na fonte, sem alteração, para rastrear a resolução geográfica |
| `municipio_status` | `VARCHAR` | ok ou nao_identificado; ausência não exclui o registro da fato |
| `identificador_original` | `VARCHAR` | Identificador informado na fonte, de denúncia ou de par vítima-suspeito |
| `id_denuncia` | `VARCHAR` | Hash oficial da denúncia (desde 2020/2); NULL quando só há hash do par ou não há identificador |
| `id_par_vitima_suspeito` | `VARCHAR` | Hash do par vítima-suspeito em 2020/1, que não deve ser contado como denúncia |
| `data_cadastro_original` | `VARCHAR` | Data de cadastro/denúncia/atendimento como veio da fonte |
| `data_cadastro_status` | `VARCHAR` | ok, ausente ou invalida; valor inválido é preservado no campo original |
| `relacao_vitima_suspeito_original` | `VARCHAR` | Relação vítima-suspeito como veio da fonte |
| `grupo_primario` | `VARCHAR` | Grupo prioritário escolhido para visualização; as flags podem se sobrepor |
| `linha_origem` | `BIGINT` | Linha original, começando em 1; preserva repetições legítimas dos microdados |
| `ano` | `BIGINT` | Ano do arquivo publicado, usado no funil; não é derivado da data de cadastro |
| `semestre` | `BIGINT` | Semestre do arquivo (0 para os arquivos anuais de 2011 a 2019) |
| `grain_denuncia_confiavel` | `BIGINT` | 1 quando id_denuncia é um identificador oficial preenchido; 0 nos demais casos |
| `indicio_penal` | `BIGINT` | Indício penal por regras do classificador existente; não equivale a demanda pericial |
| `qtd_grupos` | `BIGINT` | Quantidade de flags de grupo marcadas no registro |
| `sem_grupo` | `BIGINT` | 1 quando nenhuma flag de grupo foi identificada; 0 nos demais casos |
| `is_crianca` | `BIGINT` | Flag de pertencimento ao grupo crianca, inferida pelo classificador existente (0/1) |
| `is_mulher` | `BIGINT` | Flag de pertencimento ao grupo mulher, inferida pelo classificador existente (0/1) |
| `is_idoso` | `BIGINT` | Flag de pertencimento ao grupo idoso, inferida pelo classificador existente (0/1) |
| `is_pcd` | `BIGINT` | Flag de pertencimento ao grupo pcd, inferida pelo classificador existente (0/1) |
| `is_lgbtqia` | `BIGINT` | Flag de pertencimento ao grupo lgbtqia, inferida pelo classificador existente (0/1) |
| `is_prisional_rua` | `BIGINT` | Flag de pertencimento ao grupo prisional_rua, inferida pelo classificador existente (0/1) |
| `data_cadastro` | `TIMESTAMP` | Data e hora interpretadas, sem fuso na fonte; precisão até microssegundos |
| `grupo_vulneravel_coluna_presente` | `BOOLEAN` | Indica se o arquivo possui a coluna de grupo; falsa em 2023/1 |
| `_bronze_sha` | `VARCHAR` | Primeiros 16 dígitos do SHA-256 do bronze, completo no inventário e em meta.cargas |
| `_coletado_em` | `VARCHAR` | Instante de chegada da versão do bronze em UTC, em texto ISO 8601 |
| `municipio_nome` | `VARCHAR` | Nome oficial do município na referência geo; NULL quando não identificado |
| `regiao_intermediaria` | `VARCHAR` | Região intermediária do município na referência geo |
| `regiao_imediata` | `VARCHAR` | Região imediata do município na referência geo |

## fato_pericial_sem_grupo

Registros periciais sem grupo identificado: entrada da #33; fora da base final e preservados no universo de auditoria.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `grupo_vulneravel` | `VARCHAR` | Grupo vulnerável declarado: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `subgrupo_violacao` | `VARCHAR` | Subgrupo de violação declarado: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `genero_vitima` | `VARCHAR` | Gênero/sexo da vítima: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `faixa_etaria_vitima` | `VARCHAR` | Faixa etária/idade da vítima: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `deficiencia_vitima` | `VARCHAR` | Deficiência declarada: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `orientacao_sexual_vitima` | `VARCHAR` | Orientação sexual declarada: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `vitima_presa` | `VARCHAR` | Situação de prisão da vítima: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `violacao` | `VARCHAR` | Descrição original da violação em maiúsculas, com marcadores de ausência como NULL |
| `motivacao` | `VARCHAR` | Motivação declarada (não confundir com relação vítima-suspeito): categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `relacao_vitima_suspeito` | `VARCHAR` | Relação vítima-suspeito em maiúsculas, sem acentos/pontuação, com ausência como NULL |
| `cenario_violacao` | `VARCHAR` | Cenário da violação: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `denuncia_emergencial` | `VARCHAR` | Caráter emergencial da denúncia: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `suspeito_preso` | `VARCHAR` | Situação de prisão do suspeito: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `categoria_penal` | `VARCHAR` | Categoria atribuída pela primeira regra aplicável da taxonomia existente |
| `grau_certeza` | `VARCHAR` | Grau atribuído pela regra de classificação penal |
| `orgao_prioritario` | `VARCHAR` | Órgão de encaminhamento indicado pela regra de classificação |
| `fundamentacao_legal` | `VARCHAR` | Referência legal da regra de classificação existente |
| `id_fato` | `VARCHAR` | Identificador estável do registro: recurso e número da linha original (antes de filtrar SC) |
| `arquivo_origem` | `VARCHAR` | Nome do Parquet de origem sincronizado pela #45 |
| `uf` | `VARCHAR` | Sigla da UF informada pela fonte, normalizada e filtrada para SC |
| `cod_ibge` | `VARCHAR` | Código IBGE de 7 dígitos, validado em geo.dim_municipios; NULL se não identificado |
| `municipio_original` | `VARCHAR` | Município na fonte, sem alteração, para rastrear a resolução geográfica |
| `municipio_status` | `VARCHAR` | ok ou nao_identificado; ausência não exclui o registro da fato |
| `identificador_original` | `VARCHAR` | Identificador informado na fonte, de denúncia ou de par vítima-suspeito |
| `id_denuncia` | `VARCHAR` | Hash oficial da denúncia (desde 2020/2); NULL quando só há hash do par ou não há identificador |
| `id_par_vitima_suspeito` | `VARCHAR` | Hash do par vítima-suspeito em 2020/1, que não deve ser contado como denúncia |
| `data_cadastro_original` | `VARCHAR` | Data de cadastro/denúncia/atendimento como veio da fonte |
| `data_cadastro_status` | `VARCHAR` | ok, ausente ou invalida; valor inválido é preservado no campo original |
| `relacao_vitima_suspeito_original` | `VARCHAR` | Relação vítima-suspeito como veio da fonte |
| `grupo_primario` | `VARCHAR` | Grupo prioritário escolhido para visualização; as flags podem se sobrepor |
| `linha_origem` | `BIGINT` | Linha original, começando em 1; preserva repetições legítimas dos microdados |
| `ano` | `BIGINT` | Ano do arquivo publicado, usado no funil; não é derivado da data de cadastro |
| `semestre` | `BIGINT` | Semestre do arquivo (0 para os arquivos anuais de 2011 a 2019) |
| `grain_denuncia_confiavel` | `BIGINT` | 1 quando id_denuncia é um identificador oficial preenchido; 0 nos demais casos |
| `indicio_penal` | `BIGINT` | Indício penal por regras do classificador existente; não equivale a demanda pericial |
| `qtd_grupos` | `BIGINT` | Quantidade de flags de grupo marcadas no registro |
| `sem_grupo` | `BIGINT` | 1 quando nenhuma flag de grupo foi identificada; 0 nos demais casos |
| `is_crianca` | `BIGINT` | Flag de pertencimento ao grupo crianca, inferida pelo classificador existente (0/1) |
| `is_mulher` | `BIGINT` | Flag de pertencimento ao grupo mulher, inferida pelo classificador existente (0/1) |
| `is_idoso` | `BIGINT` | Flag de pertencimento ao grupo idoso, inferida pelo classificador existente (0/1) |
| `is_pcd` | `BIGINT` | Flag de pertencimento ao grupo pcd, inferida pelo classificador existente (0/1) |
| `is_lgbtqia` | `BIGINT` | Flag de pertencimento ao grupo lgbtqia, inferida pelo classificador existente (0/1) |
| `is_prisional_rua` | `BIGINT` | Flag de pertencimento ao grupo prisional_rua, inferida pelo classificador existente (0/1) |
| `data_cadastro` | `TIMESTAMP` | Data e hora interpretadas, sem fuso na fonte; precisão até microssegundos |
| `grupo_vulneravel_coluna_presente` | `BOOLEAN` | Indica se o arquivo possui a coluna de grupo; falsa em 2023/1 |
| `_bronze_sha` | `VARCHAR` | Primeiros 16 dígitos do SHA-256 do bronze, completo no inventário e em meta.cargas |
| `_coletado_em` | `VARCHAR` | Instante de chegada da versão do bronze em UTC, em texto ISO 8601 |
| `municipio_nome` | `VARCHAR` | Nome oficial do município na referência geo; NULL quando não identificado |
| `regiao_intermediaria` | `VARCHAR` | Região intermediária do município na referência geo |
| `regiao_imediata` | `VARCHAR` | Região imediata do município na referência geo |
| `motivo_separacao` | `VARCHAR` | Motivo de encaminhamento para classificação na #33, sem inferir grupo ausente |

## funil_pericial

Funil da N2 desde 2021, com comparação explícita.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `ordem` | `BIGINT` | Ordem da etapa |
| `etapa` | `VARCHAR` | Nome da etapa do funil |
| `regra` | `VARCHAR` | Filtro SQL cumulativo |
| `registros` | `BIGINT` | Registros de violação nesta etapa |
| `denuncias` | `BIGINT` | Denúncias distintas confiáveis nesta etapa |
| `registros_n2` | `BIGINT` | Registros apresentados na N2 |
| `diferenca_registros` | `BIGINT` | Registros atuais menos N2 |
| `denuncias_n2` | `BIGINT` | Denúncias apresentadas na N2 nesta etapa |
| `diferenca_denuncias` | `BIGINT` | Denúncias atuais menos N2 nesta etapa |

## qualidade_periodo

Cobertura e falhas de limpeza por período, sem descarte silencioso.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `ano` | `BIGINT` | Ano do arquivo |
| `semestre` | `BIGINT` | Semestre (0: anual) |
| `registros` | `BIGINT` | Total de registros de SC |
| `municipio_nao_identificado` | `BIGINT` | Registros sem município válido |
| `data_invalida` | `BIGINT` | Datas informadas não interpretadas |
| `data_ausente` | `BIGINT` | Datas ausentes na fonte |
| `relacao_ausente` | `BIGINT` | Relação vítima-suspeito não informada |
| `coluna_grupo_ausente` | `BIGINT` | Registros de arquivos sem coluna de grupo |

## registros_sc

Universo de SC para auditoria do funil; inclui categorias descartadas da base analítica.

| Coluna | Tipo | Descrição |
| :--- | :--- | :--- |
| `grupo_vulneravel` | `VARCHAR` | Grupo vulnerável declarado: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `subgrupo_violacao` | `VARCHAR` | Subgrupo de violação declarado: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `genero_vitima` | `VARCHAR` | Gênero/sexo da vítima: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `faixa_etaria_vitima` | `VARCHAR` | Faixa etária/idade da vítima: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `deficiencia_vitima` | `VARCHAR` | Deficiência declarada: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `orientacao_sexual_vitima` | `VARCHAR` | Orientação sexual declarada: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `vitima_presa` | `VARCHAR` | Situação de prisão da vítima: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `violacao` | `VARCHAR` | Descrição original da violação em maiúsculas, com marcadores de ausência como NULL |
| `motivacao` | `VARCHAR` | Motivação declarada (não confundir com relação vítima-suspeito): categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `relacao_vitima_suspeito` | `VARCHAR` | Relação vítima-suspeito em maiúsculas, sem acentos/pontuação, com ausência como NULL |
| `cenario_violacao` | `VARCHAR` | Cenário da violação: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `denuncia_emergencial` | `VARCHAR` | Caráter emergencial da denúncia: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `suspeito_preso` | `VARCHAR` | Situação de prisão do suspeito: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL |
| `categoria_penal` | `VARCHAR` | Categoria atribuída pela primeira regra aplicável da taxonomia existente |
| `grau_certeza` | `VARCHAR` | Grau atribuído pela regra de classificação penal |
| `orgao_prioritario` | `VARCHAR` | Órgão de encaminhamento indicado pela regra de classificação |
| `fundamentacao_legal` | `VARCHAR` | Referência legal da regra de classificação existente |
| `id_fato` | `VARCHAR` | Identificador estável do registro: recurso e número da linha original (antes de filtrar SC) |
| `arquivo_origem` | `VARCHAR` | Nome do Parquet de origem sincronizado pela #45 |
| `uf` | `VARCHAR` | Sigla da UF informada pela fonte, normalizada e filtrada para SC |
| `cod_ibge` | `VARCHAR` | Código IBGE de 7 dígitos, validado em geo.dim_municipios; NULL se não identificado |
| `municipio_original` | `VARCHAR` | Município na fonte, sem alteração, para rastrear a resolução geográfica |
| `municipio_status` | `VARCHAR` | ok ou nao_identificado; ausência não exclui o registro da fato |
| `identificador_original` | `VARCHAR` | Identificador informado na fonte, de denúncia ou de par vítima-suspeito |
| `id_denuncia` | `VARCHAR` | Hash oficial da denúncia (desde 2020/2); NULL quando só há hash do par ou não há identificador |
| `id_par_vitima_suspeito` | `VARCHAR` | Hash do par vítima-suspeito em 2020/1, que não deve ser contado como denúncia |
| `data_cadastro_original` | `VARCHAR` | Data de cadastro/denúncia/atendimento como veio da fonte |
| `data_cadastro_status` | `VARCHAR` | ok, ausente ou invalida; valor inválido é preservado no campo original |
| `relacao_vitima_suspeito_original` | `VARCHAR` | Relação vítima-suspeito como veio da fonte |
| `grupo_primario` | `VARCHAR` | Grupo prioritário escolhido para visualização; as flags podem se sobrepor |
| `linha_origem` | `BIGINT` | Linha original, começando em 1; preserva repetições legítimas dos microdados |
| `ano` | `BIGINT` | Ano do arquivo publicado, usado no funil; não é derivado da data de cadastro |
| `semestre` | `BIGINT` | Semestre do arquivo (0 para os arquivos anuais de 2011 a 2019) |
| `grain_denuncia_confiavel` | `BIGINT` | 1 quando id_denuncia é um identificador oficial preenchido; 0 nos demais casos |
| `indicio_penal` | `BIGINT` | Indício penal por regras do classificador existente; não equivale a demanda pericial |
| `qtd_grupos` | `BIGINT` | Quantidade de flags de grupo marcadas no registro |
| `sem_grupo` | `BIGINT` | 1 quando nenhuma flag de grupo foi identificada; 0 nos demais casos |
| `is_crianca` | `BIGINT` | Flag de pertencimento ao grupo crianca, inferida pelo classificador existente (0/1) |
| `is_mulher` | `BIGINT` | Flag de pertencimento ao grupo mulher, inferida pelo classificador existente (0/1) |
| `is_idoso` | `BIGINT` | Flag de pertencimento ao grupo idoso, inferida pelo classificador existente (0/1) |
| `is_pcd` | `BIGINT` | Flag de pertencimento ao grupo pcd, inferida pelo classificador existente (0/1) |
| `is_lgbtqia` | `BIGINT` | Flag de pertencimento ao grupo lgbtqia, inferida pelo classificador existente (0/1) |
| `is_prisional_rua` | `BIGINT` | Flag de pertencimento ao grupo prisional_rua, inferida pelo classificador existente (0/1) |
| `data_cadastro` | `TIMESTAMP` | Data e hora interpretadas, sem fuso na fonte; precisão até microssegundos |
| `grupo_vulneravel_coluna_presente` | `BOOLEAN` | Indica se o arquivo possui a coluna de grupo; falsa em 2023/1 |
| `_bronze_sha` | `VARCHAR` | Primeiros 16 dígitos do SHA-256 do bronze, completo no inventário e em meta.cargas |
| `_coletado_em` | `VARCHAR` | Instante de chegada da versão do bronze em UTC, em texto ISO 8601 |
| `municipio_nome` | `VARCHAR` | Nome oficial do município na referência geo; NULL quando não identificado |
| `regiao_intermediaria` | `VARCHAR` | Região intermediária do município na referência geo |
| `regiao_imediata` | `VARCHAR` | Região imediata do município na referência geo |
