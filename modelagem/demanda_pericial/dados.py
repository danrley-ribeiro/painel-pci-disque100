"""Dados do Disque 100: série mensal validada, série diária, sinais auxiliares e insumos do modelo."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import duckdb
import pandas as pd

from .constantes import INICIO, MESES_AVALIACAO
from .modelo import AUXILIARES, Insumos


def hash_entrada(banco):
    with duckdb.connect(str(banco), read_only=True) as con:
        entrada = con.execute("""SELECT id_denuncia, data_cadastro, regiao_intermediaria, is_crianca, is_idoso
            FROM disque100.fato_denuncias ORDER BY ALL""").fetchall()
    return hashlib.sha256(json.dumps(entrada, default=str, ensure_ascii=False).encode()).hexdigest()


def montar_serie(banco: Path, hoje=None):
    """Completa zeros apenas dentro de semestres presentes na carga da #46."""
    with duckdb.connect(str(banco), read_only=True) as con:
        periodos = con.execute("""SELECT DISTINCT ano, semestre
            FROM disque100.registros_sc WHERE ano >= 2021 ORDER BY 1, 2""").fetchall()
        if not periodos or any(s not in (1, 2) for _, s in periodos):
            raise ValueError("Carga sem cobertura semestral válida desde 2021")
        cobertura = pd.DatetimeIndex([
            pd.Timestamp(year=int(a), month=(int(s)-1)*6+m, day=1)
            for a, s in periodos for m in range(1, 7)
        ]).sort_values()
        esperado = pd.date_range(INICIO, cobertura.max(), freq="MS")
        if not cobertura.equals(esperado):
            raise ValueError("Há semestres ausentes na carga; não serão convertidos em zeros")
        agora = pd.Timestamp(hoje) if hoje is not None else pd.Timestamp.now(tz="America/Sao_Paulo").tz_localize(None)
        ultimo_completo = agora.to_period("M").to_timestamp() - pd.offsets.MonthBegin(1)
        fim = min(cobertura.max(), ultimo_completo)
        if fim < MESES_AVALIACAO[-1]:
            raise ValueError("A carga precisa cobrir integralmente 2025 para a avaliação")
        regioes = con.execute("""SELECT DISTINCT regiao_intermediaria AS regiao
            FROM geo.dim_municipios ORDER BY 1""").fetchdf()["regiao"].tolist()
        fato = con.execute("""SELECT id_denuncia, grain_denuncia_confiavel,
            data_cadastro, regiao_intermediaria AS regiao, ano, semestre,
            cod_ibge, categoria_penal, sem_grupo, is_crianca, is_idoso
            FROM disque100.fato_denuncias""").fetchdf()
    if fato.empty or fato[["id_denuncia", "data_cadastro", "regiao", "cod_ibge"]].isna().any().any():
        raise ValueError("Base final vazia ou com identificador, data, região ou município ausentes")
    recorte = (fato["ano"].ge(2021) & fato["grain_denuncia_confiavel"].eq(1)
               & fato["categoria_penal"].isin(["CRIMES_INTEGRIDADE_FISICA_E_TORTURA", "CRIMES_SEXUAIS"])
               & fato["sem_grupo"].eq(0) & (fato["is_crianca"].eq(1) | fato["is_idoso"].eq(1)))
    if not recorte.all() or not fato["regiao"].isin(regioes).all():
        raise ValueError("A base não respeita o recorte ou as regiões da #46")
    fato["mes"] = pd.to_datetime(fato["data_cadastro"]).dt.to_period("M").dt.to_timestamp()
    if not fato["mes"].isin(cobertura).all():
        raise ValueError("Data de cadastro fora da cobertura carregada; revisar a origem")
    if fato.groupby("id_denuncia")["mes"].nunique().gt(1).any():
        raise ValueError("Denúncia em mais de um mês: tratamento depende de revisão da origem")
    excluidos = int(fato["mes"].gt(fim).sum())
    fato = fato[fato["mes"].between(INICIO, fim)].copy()
    multiplas = int(fato.groupby("id_denuncia")["regiao"].nunique().gt(1).sum())
    meses = pd.date_range(INICIO, fim, freq="MS")
    serie = contar_denuncias(fato, regioes, meses)
    auditoria = {
        "inicio_historico": INICIO.date().isoformat(), "ultimo_mes_completo": fim.date().isoformat(),
        "cobertura_semestres": [[int(a), int(s)] for a, s in periodos],
        "registros_excluidos_meses_incompletos": excluidos,
        "denuncias_unicas_estaduais": int(fato["id_denuncia"].nunique()),
        "denuncias_em_multiplas_regioes": multiplas,
        "soma_denuncias_regionais": int(serie["denuncias_observadas"].sum()),
        "regra_multiplas_regioes": "Contar uma vez em cada região onde a denúncia aparece",
        "denuncias_criancas_adolescentes": int(fato.loc[fato["is_crianca"].eq(1), "id_denuncia"].nunique()),
        "denuncias_idosos": int(fato.loc[fato["is_idoso"].eq(1), "id_denuncia"].nunique()),
    }
    return serie, auditoria, fato, regioes, meses


def contar_denuncias(fato, regioes, meses):
    contagem = fato.groupby(["regiao", "mes"])["id_denuncia"].nunique()
    indice = pd.MultiIndex.from_product([regioes, meses], names=["regiao", "mes"])
    return contagem.reindex(indice, fill_value=0).astype("int64").rename("denuncias_observadas").reset_index()


def montar_diario(fato, regioes, meses):
    """Denúncias únicas por dia de cadastro e região (zeros nos dias sem denúncia), dias x regiões."""
    dias = pd.date_range(meses[0], meses[-1] + pd.offsets.MonthEnd(0), freq="D")
    dia = pd.to_datetime(fato["data_cadastro"]).dt.normalize()
    tabela = fato.assign(dia=dia).groupby(["dia", "regiao"])["id_denuncia"].nunique().unstack("regiao")
    return tabela.reindex(index=dias, columns=regioes).fillna(0.0)


def montar_auxiliares(banco, regioes, meses):
    """Sinais do próprio Disque 100 no universo de SC (sem o recorte pericial), meses x regiões."""
    filtros = {"todas": "", "penal": "AND indicio_penal = 1", "crianca_qq": "AND is_crianca = 1",
               "sexual": "AND categoria_penal = 'CRIMES_SEXUAIS'"}
    saida = {}
    with duckdb.connect(str(banco), read_only=True) as con:
        for nome in AUXILIARES:
            df = con.execute(f"""SELECT regiao_intermediaria AS regiao,
                date_trunc('month', cast(data_cadastro AS date)) AS mes, count(DISTINCT id_denuncia) AS n
                FROM disque100.registros_sc WHERE grain_denuncia_confiavel = 1 AND ano >= 2021
                AND regiao_intermediaria IS NOT NULL {filtros[nome]} GROUP BY 1, 2""").fetchdf()
            df["mes"] = pd.to_datetime(df["mes"])
            saida[nome] = df.pivot(index="mes", columns="regiao", values="n").reindex(
                index=meses, columns=regioes).fillna(0.0).to_numpy()
    return saida


def montar_insumos(grupo, fato, regioes, meses, auxiliares, dive):
    filtro = {"criancas": "is_crianca", "idosos": "is_idoso"}.get(grupo)
    alvo = fato[fato[filtro].eq(1)] if filtro else fato
    serie = contar_denuncias(alvo, regioes, meses)
    y = serie.pivot(index="mes", columns="regiao", values="denuncias_observadas")[regioes].to_numpy(dtype=float)
    return serie, Insumos(meses=meses, regioes=regioes, y=y, diario=montar_diario(alvo, regioes, meses),
                          auxiliares=auxiliares, dive=dive.reindex(regioes))
