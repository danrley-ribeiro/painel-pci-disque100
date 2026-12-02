"""Constantes do modelo: variáveis, classes e mapeamento de rótulos."""

from __future__ import annotations

from typing import Dict, Tuple


# Features do próprio registro do Disque 100 (categóricas).
FEATURES: Tuple[str, ...] = (
    "faixa_etaria_vitima",
    "relacao_vitima_suspeito",
    "violacao",
)


# Features de contexto municipal (numéricas), unidas pelo código IBGE do
# município do registro. Ausências ficam como NaN, que o XGBoost trata como
# valor faltante. Descrições e origem de cada uma em FEATURES_MUNICIPAIS_DOC.
FEATURES_MUNICIPAIS: Tuple[str, ...] = (
    "ibge_pct_criancas",
    "ibge_pct_idosos",
    "tabnet_taxa_crianca",
    "tabnet_taxa_idoso",
    "osrm_minutos_pci",
    "anatel_cobertura_4g5g_pct",
)


FEATURES_MUNICIPAIS_DOC: Dict[str, str] = {
    "ibge_pct_criancas": (
        "IBGE (#50) ibge.populacao_criancas_idosos.pct_criancas: percentual de "
        "crianças de 0 a 14 anos no município (Censo 2022)"
    ),
    "ibge_pct_idosos": (
        "IBGE (#50) ibge.populacao_criancas_idosos.pct_idosos: percentual de "
        "pessoas de 60 anos ou mais no município (Censo 2022)"
    ),
    "tabnet_taxa_crianca": (
        "TABNET DIVE/SC (#47,#48) tabnet_dive.notificacoes: notificações de "
        "violência contra crianças e adolescentes (grupos crianca e adolescente, "
        "tipo total) por 1.000 habitantes, média anual dos anos <= ano do registro"
    ),
    "tabnet_taxa_idoso": (
        "TABNET DIVE/SC (#47,#48) tabnet_dive.notificacoes: notificações de "
        "violência contra pessoas idosas (grupo idoso, tipo total) por 1.000 "
        "habitantes, média anual dos anos <= ano do registro"
    ),
    "osrm_minutos_pci": (
        "OSRM (#29) osrm.tempo_pci.minutos: tempo de estrada do município até a "
        "unidade da Polícia Científica de referência, em minutos"
    ),
    "anatel_cobertura_4g5g_pct": (
        "Anatel (#30) anatel_cobertura.cobertura_municipio.moradores_4g5g_pct: "
        "percentual de moradores do município com cobertura móvel 4G/5G"
    ),
}


CLASSES: Tuple[str, ...] = (
    "CRIANCAS_E_ADOLESCENTES",
    "PESSOAS_IDOSAS",
    "PESSOAS_COM_DEFICIENCIA",
    "CIDADAO_FAMILIA_COMUNIDADE",
    "PESSOAS_EM_RESTRICAO_DE_LIBERDADE",
    "POPULACAO_LGBTQIA",
    "POPULACAO_EM_SITUACAO_DE_RUA",
)


CLASSE_MULHER_NAO_TREINADA = "VIOLENCIA_CONTRA_A_MULHER"


ROTULO_PARA_CLASSE = {
    "criancas_e_adolescentes": "CRIANCAS_E_ADOLESCENTES",
    "violencia_contra_crianca_ou_adolescente": "CRIANCAS_E_ADOLESCENTES",
    "pessoa_idosa": "PESSOAS_IDOSAS",
    "violencia_contra_pessoa_idosa": "PESSOAS_IDOSAS",
    "pessoas_com_deficiencia": "PESSOAS_COM_DEFICIENCIA",
    "violencia_contra_pessoa_com_deficiencia": "PESSOAS_COM_DEFICIENCIA",
    "violencia_contra_cidadao_familia_ou_comunidade": "CIDADAO_FAMILIA_COMUNIDADE",
    "pessoas_em_restricao_de_liberdade": "PESSOAS_EM_RESTRICAO_DE_LIBERDADE",
    "violencia_contra_pessoa_em_restricao_de_liberdade": "PESSOAS_EM_RESTRICAO_DE_LIBERDADE",
    "lgbt": "POPULACAO_LGBTQIA",
    "violencia_contra_populacao_lgbtqia": "POPULACAO_LGBTQIA",
    "populacao_situacao_de_rua": "POPULACAO_EM_SITUACAO_DE_RUA",
    "violencia_contra_pessoa_em_situacao_de_rua": "POPULACAO_EM_SITUACAO_DE_RUA",
}


CATEGORIAS_PERICIAIS = (
    "CRIMES_INTEGRIDADE_FISICA_E_TORTURA",
    "CRIMES_SEXUAIS",
)


IBGE_NAO_IDENTIFICADO = "4200000"


ARQUIVO_SEM_ROTULO = "disque100-primeiro-semestre-2023.parquet"


ROTULO_AUSENTE = "__AUSENTE__"
