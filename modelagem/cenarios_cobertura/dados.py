"""Entradas por município: demanda do Disque 100, população-alvo, tempos OSRM, cobertura, DIVE e saídas da #31/#32."""

from __future__ import annotations

import hashlib

import duckdb
import numpy as np
import pandas as pd

from .._compartilhado import estrutura_etaria, populacao_anual
from .constantes import ANO_REFERENCIA, ANOS, CATEGORIA_URGENTE, ORIGENS


def _hash(df):
    return hashlib.sha256(df.to_json(orient="split", index=False, force_ascii=False).encode()).hexdigest()


def _populacao_alvo(faixas, anual, codigos):
    """População-alvo por município e ano: estrutura etária do Censo 2022 aplicada à população total do ano.

    0 a 14 anos + 3/5 de 15 a 19 anos (aproxima 0 a 17) + 60 anos ou mais, como na #32 (regra comum em
    `modelagem/_compartilhado.py`). 2023 não tem estimativa do IBGE e fica na média de 2022 e 2024.
    """
    estrutura = estrutura_etaria(faixas, codigos)
    fracao = (estrutura["criancas"] + estrutura["idosos"]) / estrutura["populacao"]
    alvo = populacao_anual(anual, codigos, list(ANOS) + [ANO_REFERENCIA]).mul(fracao, axis=0)
    return estrutura, alvo.reset_index().melt(id_vars="cod_ibge", var_name="ano", value_name="populacao_alvo")


def ler(banco, processados):
    """Tudo o que os cenários usam, alinhado na ordem de `geo.dim_municipios`. Não altera a base."""
    with duckdb.connect(str(banco), read_only=True) as con:
        q = lambda sql: con.execute(sql).fetchdf()  # noqa: E731
        municipios = q("""SELECT d.cod_ibge, d.nome AS municipio, d.regiao_intermediaria AS regiao, d.populacao_2022,
                d.densidade_hab_km2, d.area_km2, d.sede_lat, d.sede_lon, d.centroide_lat, d.centroide_lon,
                a.moradores_4g5g_pct, a.cobertura, a.periodo AS periodo_anatel
            FROM geo.dim_municipios d JOIN anatel_cobertura.cobertura_municipio a USING (cod_ibge) ORDER BY 1""")
        faixas = q("SELECT cod_ibge, faixa_etaria, grupo_etario, populacao FROM ibge.populacao_faixa_etaria "
                   "WHERE ano = 2022 ORDER BY ALL")
        anual = q("SELECT cod_ibge, ano, populacao FROM ibge.populacao_anual WHERE ano >= 2021 ORDER BY ALL")
        casos = q(f"""SELECT cod_ibge, ano, count(DISTINCT id_denuncia) AS casos,
                count(DISTINCT id_denuncia) FILTER (categoria_penal = '{CATEGORIA_URGENTE}'
                    OR denuncia_emergencial IS NOT NULL) AS urgentes,
                count(DISTINCT id_denuncia) FILTER (is_crianca = 1) AS casos_criancas,
                count(DISTINCT id_denuncia) FILTER (is_idoso = 1) AS casos_idosos
            FROM disque100.fato_denuncias WHERE cod_ibge IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2""")
        dive = q("""SELECT cod_ibge, sum(casos) AS notificacoes_dive FROM tabnet_dive.notificacoes
            WHERE grupo_etario IN ('crianca', 'idoso') AND tipo_violencia = 'total' AND ano BETWEEN 2021 AND 2025
            GROUP BY 1 ORDER BY 1""")
        matriz_pci = q("SELECT cod_ibge, origem, sigla, minutos FROM osrm.matriz_tempo ORDER BY ALL")
        matriz_mun = q("SELECT cod_origem, origem, cod_destino, minutos FROM osrm.matriz_municipios ORDER BY ALL")
        unidades = q("""SELECT o.sigla, u.nome, u.tipo, u.cod_ibge, u.municipio, o.lat, o.lon
            FROM osrm.unidades o JOIN unidades.pci_unidades u USING (sigla) ORDER BY o.sigla""")
    codigos = municipios["cod_ibge"].tolist()
    if len(codigos) != 295 or municipios[["sede_lat", "centroide_lat", "moradores_4g5g_pct"]].isna().any().any():
        raise ValueError("Dimensão municipal incompleta (sede, centroide ou cobertura)")
    if len(unidades) != 30 or unidades["tipo"].isna().any():
        raise ValueError("As 30 unidades da PCI precisam estar no OSRM e em unidades.pci_unidades")
    if not set(casos["cod_ibge"]).issubset(codigos):
        raise ValueError("Casos em município fora da dimensão")

    estrutura, alvo = _populacao_alvo(faixas, anual, codigos)
    municipios["populacao_criancas_adolescentes"] = estrutura["criancas"].to_numpy()
    municipios["populacao_idosos"] = estrutura["idosos"].to_numpy()
    municipios["pct_idosos"] = (estrutura["idosos"] / estrutura["populacao"] * 100).to_numpy()
    municipios["populacao_alvo_2022"] = (estrutura["criancas"] + estrutura["idosos"]).to_numpy()
    municipios["notificacoes_dive"] = dive.set_index("cod_ibge")["notificacoes_dive"].reindex(codigos).fillna(0).to_numpy()

    grade = pd.MultiIndex.from_product([codigos, list(ANOS) + [ANO_REFERENCIA]], names=["cod_ibge", "ano"])
    painel = (casos.set_index(["cod_ibge", "ano"]).reindex(grade).fillna(0).astype(int).reset_index()
              .merge(alvo, on=["cod_ibge", "ano"], validate="one_to_one"))
    if painel["populacao_alvo"].isna().any() or not painel["populacao_alvo"].gt(0).all():
        raise ValueError("População-alvo ausente ou não positiva")

    siglas = unidades["sigla"].tolist()
    tempos = {}
    for origem in ORIGENS:
        pci = matriz_pci[matriz_pci["origem"].eq(origem)].pivot(index="cod_ibge", columns="sigla", values="minutos")
        mun = matriz_mun[matriz_mun["origem"].eq(origem)].pivot(index="cod_origem", columns="cod_destino",
                                                                values="minutos")
        pci, mun = pci.reindex(index=codigos, columns=siglas), mun.reindex(index=codigos, columns=codigos)
        if pci.isna().any().any() or mun.isna().any().any():
            raise ValueError(f"Matriz OSRM incompleta para a partida {origem}")
        tempos[origem] = {"pci": pci.to_numpy(float), "municipios": mun.to_numpy(float)}

    previsao = pd.read_parquet(processados / "sc_previsao_pericial.parquet")
    serie = pd.read_parquet(processados / "sc_serie_mensal_pericial.parquet")
    calendario = pd.read_parquet(processados / "sc_calendario_unidades_moveis.parquet")
    zonas = pd.read_parquet(processados / "sc_zonas_prioritarias_municipios.parquet")[
        ["cod_ibge", "zona", "zona_nome", "prioridade_zona", "municipio_foco"]]
    municipios = municipios.merge(zonas, on="cod_ibge", how="left", validate="one_to_one")
    if municipios["zona"].isna().any():
        raise ValueError("Saída da #32 sem algum município: rode python -m modelagem.zonas_prioritarias")

    # Volume regional do ano de referência: meses observados (#31) + meses previstos (#31).
    observado = serie[serie["mes"].dt.year.eq(ANO_REFERENCIA)].groupby("regiao")["denuncias_observadas"].sum()
    previsto = previsao[previsao["mes"].dt.year.eq(ANO_REFERENCIA)].groupby("regiao")["previsao"].sum()
    meses = serie[serie["mes"].dt.year.eq(ANO_REFERENCIA)]["mes"].nunique() + previsao[
        previsao["mes"].dt.year.eq(ANO_REFERENCIA)]["mes"].nunique()
    if meses != 12 or set(observado.index) != set(municipios["regiao"]):
        raise ValueError(f"A #31 precisa cobrir os 12 meses de {ANO_REFERENCIA} em todas as regiões")
    volume = (observado + previsto.reindex(observado.index).fillna(0)).rename("casos_previstos").reset_index()

    fontes = {
        "sha256": {"geo.dim_municipios+anatel": _hash(municipios.drop(columns=["zona", "zona_nome", "prioridade_zona",
                                                                                 "municipio_foco"])),
                   "ibge.populacao_faixa_etaria": _hash(faixas), "ibge.populacao_anual": _hash(anual),
                   "disque100.fato_denuncias": _hash(casos), "tabnet_dive.notificacoes": _hash(dive),
                   "osrm.matriz_tempo": _hash(matriz_pci), "osrm.matriz_municipios": _hash(matriz_mun),
                   "unidades": _hash(unidades)},
        "periodo_anatel": str(municipios["periodo_anatel"].iloc[0]),
    }
    return {"municipios": municipios, "painel": painel, "tempos": tempos, "unidades": unidades,
            "volume_referencia": volume, "calendario": calendario, "fontes": fontes,
            "codigos": np.array(codigos)}
