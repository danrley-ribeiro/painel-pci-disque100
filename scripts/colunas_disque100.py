#!/usr/bin/env python3
"""
Resolve os nomes de coluna do Disque 100, que mudam de grafia entre anos
(ex.: vitima_sexo em 2011-2019, Genero_da_vitima depois, Sexo_da_vitima so em 2024/2).
2023/1 nem tem grupo vulneravel.
"""

from __future__ import annotations

import unicodedata
from typing import Any, Dict, Iterable, List, Optional

__all__ = [
    "ALIASES_CANONICOS",
    "NULOS_EXATOS",
    "NULOS_PREFIXOS",
    "NULOS_TEXTUAIS",
    "normalizar_chave",
    "ResolvedorColunas",
    "texto_limpo",
]


# nulos disfarcados, tirados dos 22 arquivos. sem isso "N/D" (48 mil no campo
# de deficiencia) e "NAO TEM DEFICIENCIA" contavam como deficiencia
# ja na forma de normalizar_chave
NULOS_EXATOS = frozenset({
    "", "nan", "null", "none", "na", "n_a", "n_d", "nd", "ni",
    "nao", "sim_nao", "vazio", "ignorado", "indefinido",
    "nao_tem_deficiencia", "sem_deficiencia", "nao_possui",
    "sem_informacao", "atendimento_interrompido",
})

# variantes longas tipo "NAO SE APLICA - VITIMA COMUNIDADE/FAMILIA"
NULOS_PREFIXOS = (
    "nao_informad", "nao_identificad", "nao_declarad", "nao_soube",
    "nao_se_aplica", "denunciante_nao_soube", "sem_informac",
)

# nome antigo, pra nao quebrar import
NULOS_TEXTUAIS = NULOS_EXATOS


# comparado depois de normalizar, entao nao precisa repetir variacao de acento/caixa
ALIASES_CANONICOS: Dict[str, List[str]] = {
    "id_denuncia": ["hash", "hash_par_vitima_suspeito"],
    "uf": ["UF", "vitima_uf", "UF da vítima", "Estado"],
    "municipio": [
        "vitima_cod_municipio", "Município", "Município da vítima",
        "vitima_municipio", "sl_vitima_naturalizado_municipio",
    ],
    "data_cadastro": ["Data de cadastro", "Data da denúncia", "data_atendimento"],

    "grupo_vulneravel": ["Grupo vulnerável", "grupo_violacao"],
    "subgrupo_violacao": ["sub_grupo_violacao"],
    "genero_vitima": [
        "Gênero da vítima", "Genero da vítima", "Sexo da vítima", "vitima_sexo",
    ],
    "faixa_etaria_vitima": [
        "Faixa etária da vítima", "vitima_faixa_etaria", "idade_vitima",
    ],
    "deficiencia_vitima": ["Deficiência da vítima", "deficiencia_vitima"],
    "orientacao_sexual_vitima": [
        "Orientação sexual da vítima", "vitima_orientacao_sexual", "orientacao_sexual",
    ],
    "vitima_presa": ["Vítima preso(a)", "Vítima preso a"],

    "violacao": ["violacao", "violacoes"],
    "motivacao": ["Motivação", "motivacoes"],
    "relacao_vitima_suspeito": [
        "Relação vítima-suspeito", "Relação Suspeito x Vítima", "relacao_suspeito",
    ],
    "cenario_violacao": ["Cenário da violação", "cenario_local", "cenario_ocorrencia"],
    "denuncia_emergencial": ["Denúncia emergencial", "Denúncia Emergencial"],
    "suspeito_preso": ["Suspeito preso"],
}


def normalizar_chave(nome: Any) -> str:
    # "Gênero da vítima" -> "genero_da_vitima"
    if nome is None:
        return ""
    texto = unicodedata.normalize("NFKD", str(nome))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    saida: List[str] = []
    for ch in texto.lower():
        saida.append(ch if ch.isalnum() else "_")
    return "_".join(p for p in "".join(saida).split("_") if p)


def texto_limpo(valor: Any) -> str:
    """maiusculo e sem espaco; "" se for nulo disfarcado"""
    if valor is None:
        return ""
    try:
        # NaN do pandas/polars
        if valor != valor:  # noqa: PLR0124 - teste de NaN
            return ""
    except Exception:
        pass
    s = str(valor).strip()
    if not s:
        return ""
    chave = normalizar_chave(s)
    if chave in NULOS_EXATOS or any(chave.startswith(pref) for pref in NULOS_PREFIXOS):
        return ""
    return s.upper()


class ResolvedorColunas:
    """Resolve uma vez por arquivo (pelo esquema), nao por linha."""

    def __init__(self, colunas: Iterable[str], aliases: Optional[Dict[str, List[str]]] = None):
        self.aliases = aliases or ALIASES_CANONICOS
        self.colunas_originais = list(colunas)
        # fica a primeira ocorrencia
        indice: Dict[str, str] = {}
        for c in self.colunas_originais:
            chave = normalizar_chave(c)
            indice.setdefault(chave, c)
        # Aceita também os próprios nomes canônicos na saída da limpeza.
        self._indice = indice

        self.mapa: Dict[str, str] = {}
        self.ausentes: List[str] = []
        for canonico, variantes in self.aliases.items():
            achado = None
            for v in [canonico, *variantes]:
                real = indice.get(normalizar_chave(v))
                if real is not None:
                    achado = real
                    break
            if achado is not None:
                self.mapa[canonico] = achado
            else:
                self.ausentes.append(canonico)

    def coluna(self, canonico: str) -> Optional[str]:
        return self.mapa.get(canonico)

    def tem(self, canonico: str) -> bool:
        return canonico in self.mapa

    def valor(self, row: Dict[str, Any], canonico: str) -> str:
        col = self.mapa.get(canonico)
        if col is None:
            return ""
        return texto_limpo(row.get(col))

    def valor_bruto(self, row: Dict[str, Any], canonico: str) -> Any:
        # sem limpar, mantem o tipo original
        col = self.mapa.get(canonico)
        return None if col is None else row.get(col)

    def concatenar(self, row: Dict[str, Any], canonicos: Iterable[str], sep: str = " ; ") -> str:
        partes = [self.valor(row, c) for c in canonicos]
        return sep.join(p for p in partes if p)

    def relatorio(self) -> Dict[str, Any]:
        # vai pro relatorio de auditoria
        return {
            "total_colunas_arquivo": len(self.colunas_originais),
            "campos_resolvidos": dict(sorted(self.mapa.items())),
            "campos_ausentes": sorted(self.ausentes),
        }
