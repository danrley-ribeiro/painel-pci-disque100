"""Leituras das análises complementares: insumos da #31, saídas da #31 e da #32, malha e perfil das denúncias."""

from __future__ import annotations

import hashlib
import json

import duckdb
import pandas as pd

from ..demanda_pericial.contexto import ler_contexto, ler_dive_regional
from ..demanda_pericial.dados import montar_auxiliares, montar_insumos, montar_serie
from .constantes import CAMPOS_APRIORI, PUBLICOS

SUFIXO = {"total": "", "criancas": "_criancas", "idosos": "_idosos"}


def _hash(df):
    return hashlib.sha256(pd.util.hash_pandas_object(df, index=False).values.tobytes()).hexdigest()


def insumos_series(banco):
    """Os mesmos insumos da #31 (série mensal, diária, sinais do Disque 100 e DIVE) para os três públicos."""
    _, _, fato, regioes, meses = montar_serie(banco)
    _, _, _, saude, _ = ler_contexto(banco)
    auxiliares = montar_auxiliares(banco, regioes, meses)
    dive = {"total": saude.pivot(index="regiao", columns="ano", values="notificacoes_dive_criancas_idosos"),
            "criancas": ler_dive_regional(banco, ("crianca", "adolescente")),
            "idosos": ler_dive_regional(banco, ("idoso",))}
    return {p: montar_insumos(p, fato, regioes, meses, auxiliares, dive[p])[1] for p in PUBLICOS}


def saidas_previsao(processados):
    """Avaliação de 2025, previsão futura e métricas publicadas pela #31, por público."""
    metricas = json.loads((processados / "sc_previsao_pericial_metricas.json").read_text(encoding="utf-8"))
    if metricas.get("versao_contrato", 0) < 5:
        raise ValueError("A #31 precisa do contrato 5 (alvo de idosos): rode python -m modelagem.demanda_pericial")
    saida = {}
    for p, s in SUFIXO.items():
        saida[p] = {"avaliacao": pd.read_parquet(processados / f"sc_avaliacao_previsao_pericial{s}.parquet"),
                    "previsao": pd.read_parquet(processados / f"sc_previsao_pericial{s}.parquet"),
                    "metricas": metricas["metricas"] if p == "total"
                    else metricas["grupos"]["criancas_adolescentes" if p == "criancas" else "idosos"]}
    return saida


def municipios_zonas(processados):
    """Saída municipal da #32: casos e população-alvo por grupo no mesmo período, e a zona."""
    df = pd.read_parquet(processados / "sc_zonas_prioritarias_municipios.parquet")
    obrigatorias = {"cod_ibge", "municipio", "regiao", "populacao_criancas_adolescentes", "populacao_idosos",
                    "populacao_alvo", "casos_periodo", "casos_criancas_adolescentes", "casos_idosos", "zona_nome",
                    "prioridade_zona", "minutos"}
    if not obrigatorias.issubset(df.columns):
        raise ValueError("Saída municipal da #32 sem as colunas esperadas")
    return df


def malha(processados):
    return json.loads((processados / "sc_malha_municipios.geojson").read_text(encoding="utf-8"))


def transacoes(banco):
    """Uma linha por denúncia pericial e item do perfil (público, campos de CAMPOS_APRIORI e emergencial)."""
    campos = ", ".join(CAMPOS_APRIORI)
    with duckdb.connect(str(banco), read_only=True) as con:
        publico = con.execute("""SELECT id_denuncia, is_crianca, is_idoso, categoria_penal
            FROM disque100.fato_denuncias""").fetchdf()
        perfil = con.execute(f"""SELECT DISTINCT r.id_denuncia, {campos}, r.denuncia_emergencial
            FROM disque100.registros_sc r
            WHERE r.id_denuncia IN (SELECT id_denuncia FROM disque100.fato_denuncias)""").fetchdf()
    itens = []
    for campo, rotulo in CAMPOS_APRIORI.items():
        v = perfil[["id_denuncia", campo]].dropna().drop_duplicates()
        itens.append(pd.DataFrame({"id_denuncia": v["id_denuncia"], "item": rotulo + "=" + v[campo].astype(str)}))
    emerg = perfil.loc[perfil["denuncia_emergencial"].astype(str).str.upper().isin(["SIM", "1", "TRUE"]), "id_denuncia"]
    itens.append(pd.DataFrame({"id_denuncia": emerg.unique(), "item": "denúncia emergencial"}))
    grupo = publico.groupby("id_denuncia")[["is_crianca", "is_idoso"]].max()
    itens.append(pd.DataFrame({"id_denuncia": grupo.index[grupo["is_crianca"].eq(1)], "item": "público=criança ou adolescente"}))
    itens.append(pd.DataFrame({"id_denuncia": grupo.index[grupo["is_idoso"].eq(1)], "item": "público=pessoa idosa"}))
    # sem item de categoria penal: ela é derivada da própria violação e geraria regras tautológicas
    longo = pd.concat(itens, ignore_index=True).drop_duplicates()
    return longo, int(grupo.shape[0]), _hash(longo.sort_values(["id_denuncia", "item"]))
