#!/usr/bin/env python3
"""Marca os seis grupos prioritarios em cada registro do Disque 100.

As flags podem se sobrepor; grupo_primario so existe pra graficos que precisam de particao.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

try:
    from .colunas_disque100 import ResolvedorColunas, texto_limpo
except ImportError:  # execução direta do script
    from colunas_disque100 import ResolvedorColunas, texto_limpo

__all__ = [
    "GRUPOS_CANONICOS",
    "IDADE_MAXIMA_CRIANCA",
    "IDADE_MINIMA_IDOSA",
    "classificar_grupos",
    "faixas_etarias",
    "interpretar_faixa_etaria",
]


IDADE_MAXIMA_CRIANCA = 17   # ECA, Lei 8.069/1990, art. 2
IDADE_MINIMA_IDOSA = 60     # Estatuto da Pessoa Idosa, Lei 10.741/2003, art. 1

GRUPOS_CANONICOS: Tuple[str, ...] = (
    "is_crianca",
    "is_mulher",
    "is_idoso",
    "is_pcd",
    "is_lgbtqia",
    "is_prisional_rua",
)

# "12 a 14 anos", "00 a 1 ano", "40 A 44 ANOS"
_RE_INTERVALO = re.compile(r"(\d{1,3})\s*A\s*(\d{1,3})\s*ANOS?\b")
# "80 anos ou mais", "91 ANOS OU MAIS"
_RE_OU_MAIS = re.compile(r"(\d{1,3})\s*ANOS?\s*OU\s*MAIS")
# idade cheia, 2020/2 em diante
_RE_IDADE_CHEIA = re.compile(r"^(\d{1,3})\s*ANOS?$")

_TERMOS_CRIANCA_IDADE = ("RECEM", "NASCITURO", "NASCIDO", "MENOR DE IDADE")
_TERMOS_IDOSO_IDADE = ("IDOS",)


def interpretar_faixa_etaria(valor: Any) -> Optional[Tuple[int, int]]:
    """
    Faixa etaria -> (min, max). A serie tem 3 formatos ("12 a 14 anos",
    "05 a 09 anos", "08 ANOS"), por isso le os numeros em vez do rotulo.
    Antes, "0 A 4" casava dentro de "40 A 44 ANOS" e virava crianca.
    """
    texto = texto_limpo(valor)
    if not texto:
        return None

    # "ou mais" tem que vir antes do intervalo
    m = _RE_OU_MAIS.search(texto)
    if m:
        return (int(m.group(1)), 120)

    m = _RE_INTERVALO.search(texto)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        return (min(lo, hi), max(lo, hi))

    m = _RE_IDADE_CHEIA.match(texto)
    if m:
        idade = int(m.group(1))
        return (idade, idade)

    if any(t in texto for t in _TERMOS_CRIANCA_IDADE):
        return (0, 0)

    return None


def faixas_etarias(valor: Any) -> Dict[str, bool]:
    """
    so marca se a faixa inteira cair no grupo. "56 a 60 anos" nao marca
    nenhum, melhor deixar de fora do que errar
    """
    texto = texto_limpo(valor)
    intervalo = interpretar_faixa_etaria(valor)

    crianca = False
    idoso = False

    if intervalo is not None:
        lo, hi = intervalo
        crianca = hi <= IDADE_MAXIMA_CRIANCA
        idoso = lo >= IDADE_MINIMA_IDOSA

    # rotulo sem idade
    if not crianca and ("CRIANCA" in texto or "CRIANÇA" in texto or "ADOLESC" in texto):
        crianca = True
    if not idoso and any(t in texto for t in _TERMOS_IDOSO_IDADE):
        idoso = True

    return {"crianca": crianca, "idoso": idoso}


_TERMOS_GENERO_FEMININO = ("FEMIN", "MULHER")
_TERMOS_VIOLENCIA_GENERO = (
    "DOMESTICA", "DOMÉSTICA", "CONJUGAL", "MARIA DA PENHA", "COMPANHEIR",
    "NAMORAD", "CONJUGE", "CÔNJUGE", "FEMINICIDIO", "FEMINICÍDIO",
    "147-B", "EX-MARIDO", "EX-COMPANHEIRO", "VIOLENCIA DE GENERO",
)
_TERMOS_LGBT = (
    "HOMO", "LESB", "LÉSB", "GAY", "BISSEX", "TRANS", "TRAVEST",
    "NAO BINARI", "NÃO BINÁRI", "QUEER", "ASSEXU", "PANSSEX",
)
_TERMOS_PRISIONAL_RUA = ("LIBERDADE", "PRISIONAL", "PRESIDIO", "PRESÍDIO", "RUA", "ENCARCERAD")
# campo de custodia tem "PENA (RECLUSAO)", "PREVENTIVA", "FLAGRANTE" etc.
# os "NAO"/"N/D" ja sairam no texto_limpo
_TERMOS_CUSTODIA = (
    "SIM", "PRESO", "PRESA", "PENA", "RECLUS", "SEMI-ABERTO", "SEMIABERTO",
    "PROVISORI", "PROVISÓRI", "PREVENTIV", "TEMPORARI", "TEMPORÁRI",
    "FLAGRANTE", "SOCIOEDUCATIV", "REGIME",
)


def _contem(texto: str, termos: Iterable[str]) -> bool:
    return any(t in texto for t in termos)


def classificar_grupos(
    row: Dict[str, Any],
    resolvedor: ResolvedorColunas,
) -> Dict[str, Any]:
    """resolvedor tem que ser do esquema do mesmo arquivo da linha."""
    grupo = resolvedor.valor(row, "grupo_vulneravel")
    genero = resolvedor.valor(row, "genero_vitima")
    faixa_bruta = resolvedor.valor_bruto(row, "faixa_etaria_vitima")
    deficiencia = resolvedor.valor(row, "deficiencia_vitima")
    orientacao = resolvedor.valor(row, "orientacao_sexual_vitima")
    violacao = resolvedor.concatenar(row, ("violacao", "subgrupo_violacao"))
    motivacao = resolvedor.concatenar(row, ("motivacao", "relacao_vitima_suspeito"))
    vitima_presa = resolvedor.valor(row, "vitima_presa")

    idade = faixas_etarias(faixa_bruta)
    texto_violencia = f"{violacao} ; {motivacao}"

    is_crianca = (
        "CRIANCA" in grupo or "CRIANÇA" in grupo or "ADOLESC" in grupo
        or idade["crianca"]
    )

    is_idoso = ("IDOS" in grupo) or idade["idoso"]

    # "NAO INFORMADO" ja virou "" aqui, nao conta como deficiencia
    is_pcd = ("DEFICIENCIA" in grupo or "DEFICIÊNCIA" in grupo) or bool(deficiencia)

    is_lgbt = ("LGBT" in grupo) or _contem(orientacao, _TERMOS_LGBT)

    # modulo "Violencia contra a Mulher" basta. fora dele precisa de genero
    # feminino + contexto, senao toda vitima mulher vira violencia de genero
    is_mulher = (
        "MULHER" in grupo
        or (
            _contem(genero, _TERMOS_GENERO_FEMININO)
            and _contem(texto_violencia, _TERMOS_VIOLENCIA_GENERO)
        )
    )

    is_prisional_rua = (
        _contem(grupo, _TERMOS_PRISIONAL_RUA)
        or _contem(vitima_presa, _TERMOS_CUSTODIA)
    )

    if is_crianca:
        grupo_primario = "CRIANCAS_E_ADOLESCENTES"
    elif is_mulher:
        grupo_primario = "MULHERES_VIOLENCIA_GENERO"
    elif is_idoso:
        grupo_primario = "PESSOAS_IDOSAS"
    elif is_pcd:
        grupo_primario = "PESSOAS_COM_DEFICIENCIA"
    elif is_lgbt:
        grupo_primario = "POPULACAO_LGBTQIA+"
    elif is_prisional_rua:
        grupo_primario = "SISTEMA_PRISIONAL_E_RUA"
    else:
        grupo_primario = "GERAL_OUTROS"

    # pra separar "nao e do grupo" de "arquivo nao tinha a info" (ex. 2023/1)
    sinais: List[str] = []
    if grupo:
        sinais.append("grupo_vulneravel")
    if idade["crianca"] or idade["idoso"] or interpretar_faixa_etaria(faixa_bruta):
        sinais.append("faixa_etaria")
    if genero:
        sinais.append("genero")
    if deficiencia:
        sinais.append("deficiencia")
    if orientacao:
        sinais.append("orientacao_sexual")

    return {
        "grupo_primario": grupo_primario,
        "is_crianca": is_crianca,
        "is_mulher": is_mulher,
        "is_idoso": is_idoso,
        "is_pcd": is_pcd,
        "is_lgbtqia": is_lgbt,
        "is_prisional_rua": is_prisional_rua,
        "sinais_disponiveis": sinais,
    }
