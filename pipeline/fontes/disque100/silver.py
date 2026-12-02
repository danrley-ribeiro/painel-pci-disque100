"""Bronze -> registros de SC, tipados e com procedência preservada."""

from __future__ import annotations

import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import duckdb
import polars as pl

from pipeline.fontes.disque100 import FONTE
from pipeline.nucleo import base, etapas, qualidade as q
from scripts.colunas_disque100 import ResolvedorColunas, normalizar_chave, texto_limpo
from scripts.classificar_grupos_vulneraveis import GRUPOS_CANONICOS, classificar_grupos
from scripts.classificar_indicio_penal import classificar_caso


def municipios():
    """Referência da fonte geo, sem depender de acesso à rede ou da base montada."""
    caminho = base.caminho_base("geo")
    if not Path(caminho).exists():
        raise FileNotFoundError("Execute python -m pipeline geo antes de disque100")
    with duckdb.connect(caminho, read_only=True) as con:
        nomes = {normalizar_chave(n): c for n, c in con.execute(
            "SELECT nome_normalizado, cod_ibge FROM geo.municipios_nomes").fetchall()}
        codigos = {c for (c,) in con.execute("SELECT cod_ibge FROM geo.dim_municipios").fetchall()}
    return nomes, codigos


def codigo_municipio(valor, nomes, codigos):
    texto = str(valor or "").strip()
    match = re.match(r"^(\d{7})(?:\s*[|/-]|\.0$|$)", texto)
    if match:
        codigo = match.group(1)
    else:
        texto = re.sub(r"\s*\(SC\)\s*", " ", texto, flags=re.I)
        texto = re.sub(r"^\d+\s*[|/-]\s*", "", texto).strip()
        codigo = nomes.get(normalizar_chave(texto))
    return codigo if codigo in codigos else None


@lru_cache(maxsize=100_000)
def data_cadastro(valor: str | None):
    if not valor or not texto_limpo(valor):
        return None
    for formato in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d",
                    "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(valor.strip(), formato)
        except ValueError:
            pass
    return None


def bruto(valor):
    return None if valor is None else str(valor)


def categoria(valor):
    """Categorias equivalentes não diferem por acentos, caixa ou separadores."""
    texto = texto_limpo(valor)
    return normalizar_chave(texto).replace("_", " ").upper() if texto else None


def identificador_esperado(info):
    if info["ano"] < 2020:
        return None
    return "hash_par_vitima_suspeito" if (info["ano"], info["semestre"]) == (2020, 1) else "hash"


def validar_esquema(colunas, recurso, cfg):
    """Confere a origem antes que o parser crie as colunas do silver."""
    info = cfg["recursos"][recurso]
    resolvedor = ResolvedorColunas(colunas)
    obrigatorios = set(cfg["limpeza"].get("campos_obrigatorios", (
        "uf", "municipio", "violacao", "data_cadastro", "faixa_etaria_vitima",
        "relacao_vitima_suspeito", "grupo_vulneravel")))
    opcionais = set(info.get("campos_opcionais", []))
    if opcionais and not info.get("justificativa_campos_opcionais"):
        raise ValueError(f"{recurso}: campos opcionais exigem justificativa explícita")
    faltam = sorted(c for c in obrigatorios - opcionais if not resolvedor.tem(c))
    if faltam:
        raise ValueError(f"{recurso}: campos obrigatórios ausentes na origem: {', '.join(faltam)}")
    esperado = identificador_esperado(info)
    if esperado and normalizar_chave(resolvedor.coluna("id_denuncia")) != esperado:
        raise ValueError(f"{recurso}: identificador de origem esperado: {esperado}")
    return resolvedor


def limpar(df: pl.DataFrame, recurso: str, cfg: dict[str, Any], nomes, codigos) -> pl.DataFrame:
    info = cfg["recursos"][recurso]
    resolvedor = validar_esquema(df.columns, recurso, cfg)
    # Índice antes do filtro: localiza a linha original sem eliminar repetições legítimas.
    if "_linha_origem" not in df.columns:
        df = df.with_row_index("_linha_origem", offset=1)
    df = df.filter(
        pl.col(resolvedor.coluna("uf")).cast(pl.String).str.strip_chars().str.to_uppercase()
        == cfg["limpeza"]["uf"])
    linhas = []
    for row in df.iter_rows(named=True):
        campos = {c: categoria(resolvedor.valor_bruto(row, c)) for c in CAMPOS_TEXTO}
        # A descrição da violação é texto livre, não uma categoria.
        campos["violacao"] = resolvedor.valor(row, "violacao") or None
        penal = classificar_caso(row, resolvedor)
        grupos = classificar_grupos(row, resolvedor)
        data_original = bruto(resolvedor.valor_bruto(row, "data_cadastro"))
        data = data_cadastro(data_original)
        municipio = bruto(resolvedor.valor_bruto(row, "municipio"))
        codigo = codigo_municipio(municipio, nomes, codigos)
        identificador = bruto(resolvedor.valor_bruto(row, "id_denuncia"))
        identificador = identificador.strip() if texto_limpo(identificador) else None
        denuncia = normalizar_chave(resolvedor.coluna("id_denuncia")) == "hash"
        qtd = sum(int(grupos[c]) for c in GRUPOS_CANONICOS)
        linhas.append({
            **{c: campos[c] for c in CAMPOS_TEXTO},
            "id_fato": f"{recurso}:{row['_linha_origem']}",
            "arquivo_origem": info["arquivo"].split("/")[-1],
            "linha_origem": row["_linha_origem"], "ano": info["ano"], "semestre": info["semestre"],
            "uf": cfg["limpeza"]["uf"], "cod_ibge": codigo,
            "municipio_original": municipio, "municipio_status": "ok" if codigo else "nao_identificado",
            "identificador_original": identificador,
            "id_denuncia": identificador if denuncia else None,
            "id_par_vitima_suspeito": identificador if not denuncia else None,
            "grain_denuncia_confiavel": int(denuncia and bool(identificador)),
            "data_cadastro": data, "data_cadastro_original": data_original,
            "data_cadastro_status": "ok" if data else (
                "invalida" if texto_limpo(data_original) else "ausente"),
            "relacao_vitima_suspeito_original": bruto(resolvedor.valor_bruto(row, "relacao_vitima_suspeito")),
            "grupo_vulneravel_coluna_presente": resolvedor.tem("grupo_vulneravel"),
            "indicio_penal": int(penal["indicio_penal"]),
            **{c: penal[c] for c in CAMPOS_PENAIS},
            "grupo_primario": grupos["grupo_primario"],
            **{c: int(grupos[c]) for c in GRUPOS_CANONICOS},
            "qtd_grupos": qtd, "sem_grupo": int(qtd == 0),
        })
    return pl.DataFrame(linhas, schema=ESQUEMA)


CAMPOS_TEXTO = ("grupo_vulneravel", "subgrupo_violacao", "genero_vitima", "faixa_etaria_vitima",
                "deficiencia_vitima", "orientacao_sexual_vitima", "vitima_presa", "violacao",
                "motivacao", "relacao_vitima_suspeito", "cenario_violacao", "denuncia_emergencial",
                "suspeito_preso")
CAMPOS_PENAIS = ("categoria_penal", "grau_certeza", "orgao_prioritario", "fundamentacao_legal")
ESQUEMA = {
    **{c: pl.String for c in CAMPOS_TEXTO + CAMPOS_PENAIS},
    **{c: pl.String for c in ("id_fato", "arquivo_origem", "uf", "cod_ibge", "municipio_original",
       "municipio_status", "identificador_original", "id_denuncia", "id_par_vitima_suspeito",
       "data_cadastro_original", "data_cadastro_status", "relacao_vitima_suspeito_original", "grupo_primario")},
    **{c: pl.Int64 for c in ("linha_origem", "ano", "semestre", "grain_denuncia_confiavel",
                           "indicio_penal", "qtd_grupos", "sem_grupo", *GRUPOS_CANONICOS)},
    "data_cadastro": pl.Datetime("us"), "grupo_vulneravel_coluna_presente": pl.Boolean,
}


def ler_recurso(recurso):
    def ler(v, cfg):
        nomes, codigos = municipios()
        # Predicate pushdown evita materializar os microdados nacionais.
        lazy = pl.scan_parquet(v.caminho)
        r = validar_esquema(lazy.collect_schema().names(), recurso, cfg)
        # O índice é criado antes do filtro e preservado por limpar.
        df = lazy.with_row_index("_linha_origem", offset=1).filter(
            pl.col(r.coluna("uf")).cast(pl.String).str.strip_chars().str.to_uppercase()
            == cfg["limpeza"]["uf"]).collect()
        return limpar(df, recurso, cfg, nomes, codigos)
    return ler


def tabelas(cfg):
    return {r: etapas.TabelaSilver(r, ler_recurso(r)) for r in cfg["recursos"]}


def algum_preenchido(coluna):
    def teste(df):
        n = df[coluna].drop_nulls().len()
        return n > 0, f"{n} valores preenchidos em {df.height} linhas"
    return q.Regra(f"{coluna}_cobertura", f"ao menos um valor válido em {coluna}",
                   teste, "bloqueia", de_tabela=True)


def regras(cfg):
    saida = {r: [q.colunas_obrigatorias(list(ESQUEMA)), q.contagem(1),
                q.unico("id_fato"), q.nao_nulo("id_fato"),
                algum_preenchido("violacao"), algum_preenchido("data_cadastro"),
                q.padrao("uf", "^SC$", "somente Santa Catarina"),
                q.padrao("cod_ibge", r"^42\d{5}$", "município válido de SC", severidade="alerta"),
                q.Regra("data_invalida", "data informada mas não interpretada",
                        lambda df: pl.col("data_cadastro_status") == "invalida", "alerta")]
            for r in cfg["recursos"]}
    for recurso, info in cfg["recursos"].items():
        esperado = identificador_esperado(info)
        if esperado:
            coluna = "id_denuncia" if esperado == "hash" else "id_par_vitima_suspeito"
            saida[recurso].append(algum_preenchido(coluna))
    return saida
