"""Integrações demográficas, de saúde e de acesso para a análise da #31."""

from __future__ import annotations

import hashlib

import duckdb
import numpy as np
import pandas as pd


def ler_contexto(banco):
    """Lê fontes reais da base comum; não consulta serviços nem altera as fontes."""
    with duckdb.connect(str(banco), read_only=True) as con:
        municipios = con.execute("SELECT cod_ibge, nome AS municipio, regiao_intermediaria AS regiao FROM geo.dim_municipios ORDER BY 1").fetchdf()
        populacao = con.execute("SELECT cod_ibge, ano, populacao FROM ibge.populacao_anual ORDER BY 1,2").fetchdf()
        censo = con.execute("SELECT cod_ibge, populacao AS populacao_censo_2022 FROM ibge.censo_2022 ORDER BY 1").fetchdf()
        osrm = con.execute("SELECT cod_ibge, km_estrada, minutos, pci_sigla, pci_municipio FROM osrm.tempo_pci ORDER BY 1").fetchdf()
        anatel = con.execute("SELECT cod_ibge, periodo AS periodo_anatel, moradores_4g5g_pct, area_4g5g_pct, cobertura FROM anatel_cobertura.cobertura_municipio ORDER BY 1").fetchdf()
        dive = con.execute("""SELECT cod_ibge, ano, grupo_etario, casos FROM tabnet_dive.notificacoes
            WHERE tipo_violencia='total' AND grupo_etario IN ('crianca','idoso') ORDER BY 1,2,3""").fetchdf()
    if municipios['cod_ibge'].duplicated().any() or municipios['regiao'].isna().any():
        raise ValueError('Dimensão municipal incompatível com a análise regional')
    codigos = set(municipios['cod_ibge'])
    tabelas = {'geo.dim_municipios': municipios, 'ibge.populacao_anual': populacao,
               'ibge.censo_2022': censo, 'osrm.tempo_pci': osrm,
               'anatel_cobertura.cobertura_municipio': anatel, 'tabnet_dive.notificacoes': dive}
    hashes = {nome: hashlib.sha256(df.to_json(orient='split', index=False, force_ascii=False).encode()).hexdigest()
              for nome, df in tabelas.items()}
    for nome, df in (('Censo', censo), ('OSRM', osrm), ('Anatel', anatel)):
        if df['cod_ibge'].duplicated().any() or set(df['cod_ibge']) != codigos:
            raise ValueError(f'{nome}: municípios ausentes, desconhecidos ou duplicados')
    if not set(populacao['cod_ibge']).issubset(codigos) or populacao.duplicated(['cod_ibge','ano']).any() or not populacao['populacao'].gt(0).all():
        raise ValueError('População anual duplicada ou não positiva')
    if dive.empty or dive.duplicated(['cod_ibge','ano','grupo_etario']).any() or not set(dive['cod_ibge']).issubset(codigos):
        raise ValueError('DIVE vazia ou com municípios desconhecidos')
    if dive['casos'].isna().any() or not dive['casos'].ge(0).all():
        raise ValueError('Contagens DIVE ausentes ou negativas')
    # Um registro por município: o cruzamento não expande denúncias nem previsões.
    municipal = municipios.merge(censo, on='cod_ibge', validate='one_to_one').merge(
        osrm, on='cod_ibge', validate='one_to_one').merge(anatel, on='cod_ibge', validate='one_to_one')
    if municipal.isna().any().any() or municipal['periodo_anatel'].nunique() != 1:
        raise ValueError('Contexto operacional incompleto ou com referências Anatel diferentes')
    if not np.isfinite(municipal[['populacao_censo_2022','km_estrada','minutos','moradores_4g5g_pct','area_4g5g_pct']].to_numpy()).all():
        raise ValueError('Contexto operacional com valores não finitos')
    if not municipal['minutos'].ge(0).all() or not municipal['km_estrada'].ge(0).all():
        raise ValueError('Acesso OSRM inválido')
    if not municipal[['moradores_4g5g_pct','area_4g5g_pct']].ge(0).all().all() or not municipal[['moradores_4g5g_pct','area_4g5g_pct']].le(100).all().all():
        raise ValueError('Cobertura móvel fora de 0 a 100%')
    municipal['acima_50km_osrm'] = municipal['km_estrada'].gt(50)
    municipal['acima_60min_osrm'] = municipal['minutos'].gt(60)
    municipal['acima_90min_osrm'] = municipal['minutos'].gt(90)
    municipal['baixa_ou_critica_4g5g'] = municipal['cobertura'].isin(['baixa','critica'])
    municipal['isolado_osrm_e_baixa_cobertura'] = municipal['acima_50km_osrm'] & municipal['baixa_ou_critica_4g5g']
    linhas = []
    for regiao, df in municipal.groupby('regiao', sort=True):
        pesos = df['populacao_censo_2022']
        linhas.append({'regiao': regiao, 'municipios': len(df), 'populacao_censo_2022': int(pesos.sum()),
            'municipios_acima_50km_osrm': int(df['acima_50km_osrm'].sum()),
            'municipios_acima_60min_osrm': int(df['acima_60min_osrm'].sum()),
            'municipios_acima_90min_osrm': int(df['acima_90min_osrm'].sum()),
            'municipios_baixa_ou_critica_4g5g': int(df['baixa_ou_critica_4g5g'].sum()),
            'municipios_isolados_osrm_baixa_cobertura': int(df['isolado_osrm_e_baixa_cobertura'].sum()),
            'populacao_isolada_osrm_baixa_cobertura': int(pesos[df['isolado_osrm_e_baixa_cobertura']].sum()),
            'tempo_osrm_medio_ponderado_min': float(np.average(df['minutos'], weights=pesos)),
            'area_4g5g_media_municipal_pct': float(df['area_4g5g_pct'].mean()),
            'periodo_anatel': df['periodo_anatel'].iloc[0]})
    regional = pd.DataFrame(linhas)
    pop = populacao.merge(municipios[['cod_ibge','regiao']], on='cod_ibge', validate='many_to_one')
    # Somente anos que cobrem todos os municípios, sem interpolar Censo/estimativas.
    completos = pop.groupby('ano')['cod_ibge'].nunique()
    completos = completos[completos.eq(len(codigos))].index
    pop = pop[pop['ano'].isin(completos)].groupby(['regiao','ano'], as_index=False)['populacao'].sum()
    saude = dive.merge(municipios[['cod_ibge','regiao']], on='cod_ibge', validate='many_to_one').groupby(
        ['regiao','ano'], as_index=False)['casos'].sum().rename(columns={'casos':'notificacoes_dive_criancas_idosos'})
    fontes = {'sha256': hashes, 'periodo_anatel': municipal['periodo_anatel'].iloc[0],
        'anos_populacao': sorted(int(a) for a in completos),
        'anos_dive': sorted(int(a) for a in dive['ano'].unique()),
        'referencia_operacional': 'Retratos da base comum atual; não reconstituem condições históricas dos meses previstos',
        'dive': 'Total anual de notificações de saúde de crianças 0–11 e idosos 60+; não somar a denúncias nem aos tipos de violência',
        'isolamento': 'km_estrada > 50 no OSRM (centroide); não reutiliza a flag isolado da Anatel, calculada pela malha geo',
        'ponderacao': 'Tempo OSRM ponderado pela população municipal do Censo 2022; média de área 4G/5G sem ponderação'}
    return municipal, regional, pop, saude, fontes


def contexto_anual(serie, populacao, saude):
    anual = serie.assign(ano=serie['mes'].dt.year).groupby(['regiao','ano'], as_index=False).agg(
        denuncias_periciais=('denuncias_observadas','sum'), meses_disque100=('mes','size'))
    anual = anual.merge(saude, on=['regiao','ano'], how='left', validate='one_to_one')
    # Ausência não vira zero: cada fonte é apresentada como indicador distinto.
    referencias, valores = [], []
    for regiao, ano in anual[['regiao','ano']].itertuples(index=False, name=None):
        linha = populacao[populacao['regiao'].eq(regiao) & populacao['ano'].le(ano)].sort_values('ano').iloc[-1]
        referencias.append(int(linha['ano']))
        valores.append(int(linha['populacao']))
    anual['ano_populacao_contexto'] = referencias
    anual['populacao_contexto'] = valores
    anual['taxa_denuncias_100mil_pop_total'] = anual['denuncias_periciais'] / anual['populacao_contexto'] * 100000
    anual['disque100_ano_completo'] = anual['meses_disque100'].eq(12)
    return anual.sort_values(['regiao','ano']).reset_index(drop=True)


def ler_dive_regional(banco, grupos_etarios):
    """Notificações DIVE por região intermediária e ano (`total`), para os grupos etários dados."""
    lista = ", ".join(f"'{g}'" for g in grupos_etarios)
    with duckdb.connect(str(banco), read_only=True) as con:
        dive = con.execute(f"""SELECT m.regiao_intermediaria AS regiao, n.ano, sum(n.casos) AS casos
            FROM tabnet_dive.notificacoes n JOIN geo.dim_municipios m USING (cod_ibge)
            WHERE n.tipo_violencia = 'total' AND n.grupo_etario IN ({lista}) GROUP BY 1, 2""").fetchdf()
    if dive.empty or dive["casos"].isna().any() or not dive["casos"].ge(0).all():
        raise ValueError("DIVE regional vazia, ausente ou negativa")
    return dive.pivot(index="regiao", columns="ano", values="casos")
