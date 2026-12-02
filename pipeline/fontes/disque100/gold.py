"""Modelo final, funil da N2 e conciliação com a base anterior (#46)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import duckdb
import polars as pl

from pipeline.fontes.disque100 import FONTE, silver
from pipeline.fontes.disque100.conciliacao import carregar_referencia, conciliar_arquivos
from pipeline.nucleo import base, bronze, etapas
from pipeline.nucleo.config import carregar, DIR_CONFIG
from pipeline.nucleo.controle import hash_combinado, ultima_carga


def assinatura():
    """Mudança de regra, configuração ou referência geográfica invalida o silver."""
    raiz = carregar().caminhos.raiz
    arquivos = [*Path(__file__).parent.glob("*.py"), DIR_CONFIG / "fontes/disque100.toml",
                raiz / "scripts/colunas_disque100.py", raiz / "scripts/classificar_grupos_vulneraveis.py",
                raiz / "scripts/classificar_indicio_penal.py"]
    arquivos.append(raiz / carregar().fonte(FONTE)["validacao"]["referencia_arquivos"])
    hashes = {str(p.relative_to(raiz)): bronze.sha256_texto(p) for p in arquivos}
    # Usa o conteúdo das referências, evitando invalidar por mudanças só em meta.*.
    with duckdb.connect(base.caminho_base("geo"), read_only=True) as con:
        for tabela in ("dim_municipios", "municipios_nomes"):
            linhas = con.execute(f"SELECT * FROM geo.{tabela} ORDER BY ALL").fetchall()
            hashes[tabela] = bronze.sha256(json.dumps(linhas, default=str).encode())
    anterior = raiz / carregar().fonte(FONTE)["validacao"]["base_anterior"]
    hashes["base_anterior"] = bronze.sha256_arquivo(anterior) if anterior.exists() else "ausente"
    return hash_combinado(hashes)


COLUNAS = {
    "_bronze_sha": "Primeiros 16 dígitos do SHA-256 do bronze, completo no inventário e em meta.cargas",
    "_coletado_em": "Instante de chegada da versão do bronze em UTC, em texto ISO 8601",
    "id_fato": "Identificador estável do registro: recurso e número da linha original (antes de filtrar SC)",
    "arquivo_origem": "Nome do Parquet de origem sincronizado pela #45",
    "linha_origem": "Linha original, começando em 1; preserva repetições legítimas dos microdados",
    "ano": "Ano do arquivo publicado, usado no funil; não é derivado da data de cadastro",
    "semestre": "Semestre do arquivo (0 para os arquivos anuais de 2011 a 2019)",
    "uf": "Sigla da UF informada pela fonte, normalizada e filtrada para SC",
    "cod_ibge": "Código IBGE de 7 dígitos, validado em geo.dim_municipios; NULL se não identificado",
    "municipio_original": "Município na fonte, sem alteração, para rastrear a resolução geográfica",
    "municipio_status": "ok ou nao_identificado; ausência não exclui o registro da fato",
    "identificador_original": "Identificador informado na fonte, de denúncia ou de par vítima-suspeito",
    "id_denuncia": "Hash oficial da denúncia (desde 2020/2); NULL quando só há hash do par ou não há identificador",
    "id_par_vitima_suspeito": "Hash do par vítima-suspeito em 2020/1, que não deve ser contado como denúncia",
    "grain_denuncia_confiavel": "1 quando id_denuncia é um identificador oficial preenchido; 0 nos demais casos",
    "data_cadastro": "Data e hora interpretadas, sem fuso na fonte; precisão até microssegundos",
    "data_cadastro_original": "Data de cadastro/denúncia/atendimento como veio da fonte",
    "data_cadastro_status": "ok, ausente ou invalida; valor inválido é preservado no campo original",
    "relacao_vitima_suspeito_original": "Relação vítima-suspeito como veio da fonte",
    "relacao_vitima_suspeito": "Relação vítima-suspeito em maiúsculas, sem acentos/pontuação, com ausência como NULL",
    "grupo_vulneravel_coluna_presente": "Indica se o arquivo possui a coluna de grupo; falsa em 2023/1",
    "indicio_penal": "Indício penal por regras do classificador existente; não equivale a demanda pericial",
    "categoria_penal": "Categoria atribuída pela primeira regra aplicável da taxonomia existente",
    "grau_certeza": "Grau atribuído pela regra de classificação penal",
    "orgao_prioritario": "Órgão de encaminhamento indicado pela regra de classificação",
    "fundamentacao_legal": "Referência legal da regra de classificação existente",
    "grupo_primario": "Grupo prioritário escolhido para visualização; as flags podem se sobrepor",
    "qtd_grupos": "Quantidade de flags de grupo marcadas no registro",
    "sem_grupo": "1 quando nenhuma flag de grupo foi identificada; 0 nos demais casos",
    "municipio_nome": "Nome oficial do município na referência geo; NULL quando não identificado",
    "regiao_intermediaria": "Região intermediária do município na referência geo",
    "regiao_imediata": "Região imediata do município na referência geo",
    "motivo_separacao": "Motivo de encaminhamento para classificação na #33, sem inferir grupo ausente",
}
ROTULOS = {
    "grupo_vulneravel": "Grupo vulnerável declarado", "subgrupo_violacao": "Subgrupo de violação declarado",
    "genero_vitima": "Gênero/sexo da vítima", "faixa_etaria_vitima": "Faixa etária/idade da vítima",
    "deficiencia_vitima": "Deficiência declarada", "orientacao_sexual_vitima": "Orientação sexual declarada",
    "vitima_presa": "Situação de prisão da vítima", "violacao": "Descrição da violação",
    "motivacao": "Motivação declarada (não confundir com relação vítima-suspeito)",
    "cenario_violacao": "Cenário da violação", "denuncia_emergencial": "Caráter emergencial da denúncia",
    "suspeito_preso": "Situação de prisão do suspeito",
}
COLUNAS.update({c: f"{r}: categoria em maiúsculas, sem acentos/pontuação, ausência como NULL"
                for c, r in ROTULOS.items()})
COLUNAS["violacao"] = "Descrição original da violação em maiúsculas, com marcadores de ausência como NULL"
COLUNAS.update({c: f"Flag de pertencimento ao grupo {c[3:]}, inferida pelo classificador existente (0/1)"
                for c in silver.GRUPOS_CANONICOS})


def consultas_funil(cfg):
    excluidas = set(cfg["funil"].get("categorias_excluidas", []))
    if excluidas.intersection(cfg["funil"]["categorias_periciais"]):
        raise ValueError("Uma categoria não pode ser simultaneamente pericial e excluída")
    ano = int(cfg["funil"]["ano_inicial"])
    cats = ",".join(base._aspas(c) for c in cfg["funil"]["categorias_periciais"])
    filtros = {
        "base_bruta": f"ano >= {ano}",
        "territorial": f"ano >= {ano} AND cod_ibge IS NOT NULL",
    }
    filtros["pericial"] = filtros["territorial"] + f" AND categoria_penal IN ({cats})"
    filtros["rotulado"] = filtros["pericial"] + " AND sem_grupo = 0"
    filtros["criancas_idosos"] = filtros["rotulado"] + " AND (is_crianca = 1 OR is_idoso = 1)"
    return filtros


def construir(ex, cfg, hashes_silver, forcar=False):
    inicio = time.time()
    regras = assinatura()
    entrada = hash_combinado({**hashes_silver, "regras": regras})
    anterior = ultima_carga(FONTE, "gold", "gold", ("ok", "sem_mudanca"))
    if not forcar and anterior and anterior["hash_entrada"] == entrada:
        ex.registrar_carga("gold", "gold", "sem_mudanca", hash_entrada=entrada, inicio=inicio)
        return {"status": "sem_mudanca", "hash_entrada": entrada}

    fato = pl.concat([etapas.ler_silver(FONTE, r) for r in cfg["recursos"]])
    with duckdb.connect(base.caminho_base("geo"), read_only=True) as geo:
        municipios = geo.execute("SELECT cod_ibge, nome AS municipio_nome, regiao_intermediaria, "
                                 "regiao_imediata FROM geo.dim_municipios").pl()
    fato = fato.join(municipios, on="cod_ibge", how="left")
    filtros = consultas_funil(cfg)
    with base.conexao(FONTE) as con:
        def gravar(tabela, dados, descricao, colunas, chave=None):
            return base.gravar_tabela(con, FONTE, tabela, dados, fonte=FONTE, descricao=descricao,
                                      colunas=colunas, chave=chave, id_execucao=ex.id_execucao)

        gravar("registros_sc", fato.to_arrow(), "Universo de SC para auditoria do funil; inclui categorias descartadas da base analítica",
               COLUNAS, "id_fato")
        funil = []
        for ordem, (etapa, filtro) in enumerate(filtros.items()):
            registros, denuncias = con.execute(
                "SELECT count(*), count(DISTINCT CASE WHEN grain_denuncia_confiavel=1 THEN id_denuncia END) "
                f"FROM disque100.registros_sc WHERE {filtro}").fetchone()
            esperado = cfg["referencia_n2"][etapa]
            funil.append({"ordem": ordem, "etapa": etapa, "regra": filtro, "registros": registros,
                          "denuncias": denuncias, "registros_n2": esperado, "diferenca_registros": registros-esperado,
                          "denuncias_n2": cfg["referencia_n2"][f"denuncias_{etapa}"],
                          "diferenca_denuncias": denuncias-cfg["referencia_n2"][f"denuncias_{etapa}"]})
        gravar("funil_pericial", pl.DataFrame(funil).to_arrow(), "Funil da N2 desde 2021, com comparação explícita",
               {"ordem": "Ordem da etapa", "etapa": "Nome da etapa do funil", "regra": "Filtro SQL cumulativo",
                "registros": "Registros de violação nesta etapa", "denuncias": "Denúncias distintas confiáveis nesta etapa",
                "registros_n2": "Registros apresentados na N2", "diferenca_registros": "Registros atuais menos N2",
                "denuncias_n2": "Denúncias apresentadas na N2 nesta etapa",
                "diferenca_denuncias": "Denúncias atuais menos N2 nesta etapa"}, "etapa")
        n = gravar("fato_denuncias", f"SELECT * FROM disque100.registros_sc WHERE {filtros['criancas_idosos']}",
               "Base analítica final (#2/#46): demanda pericial de crianças e idosos desde 2021, com município e grupo identificados",
               COLUNAS, "id_fato")
        gravar("fato_pericial_criancas_idosos", f"SELECT * FROM disque100.registros_sc WHERE {filtros['criancas_idosos']}",
               "Recorte final da N2: crianças ou idosos, com demanda pericial e município válido", COLUNAS, "id_fato")
        gravar("fato_pericial_sem_grupo",
               "SELECT *, CASE WHEN NOT grupo_vulneravel_coluna_presente THEN 'coluna_grupo_ausente' "
               "WHEN grupo_vulneravel IS NULL THEN 'grupo_nao_informado' ELSE 'grupo_nao_classificado' END AS motivo_separacao "
               f"FROM disque100.registros_sc WHERE {filtros['pericial']} AND sem_grupo=1",
               "Registros periciais sem grupo identificado: entrada da #33; fora da base final e preservados no universo de auditoria", COLUNAS, "id_fato")

        gravar("qualidade_periodo", """SELECT ano, semestre, count(*) AS registros,
               count(*) FILTER (WHERE cod_ibge IS NULL) AS municipio_nao_identificado,
               count(*) FILTER (WHERE data_cadastro_status='invalida') AS data_invalida,
               count(*) FILTER (WHERE data_cadastro_status='ausente') AS data_ausente,
               count(*) FILTER (WHERE relacao_vitima_suspeito IS NULL) AS relacao_ausente,
               count(*) FILTER (WHERE NOT grupo_vulneravel_coluna_presente) AS coluna_grupo_ausente
               FROM disque100.registros_sc GROUP BY ano, semestre ORDER BY ano, semestre""",
               "Cobertura e falhas de limpeza por período, sem descarte silencioso",
               {"ano": "Ano do arquivo", "semestre": "Semestre (0: anual)", "registros": "Total de registros de SC",
                "municipio_nao_identificado": "Registros sem município válido", "data_invalida": "Datas informadas não interpretadas",
                "data_ausente": "Datas ausentes na fonte", "relacao_ausente": "Relação vítima-suspeito não informada",
                "coluna_grupo_ausente": "Registros de arquivos sem coluna de grupo"}, "ano, semestre")

        legado = carregar().caminhos.raiz / cfg["validacao"]["base_anterior"]
        if not legado.exists():
            raise FileNotFoundError(f"Base para conciliação não encontrada: {legado}")
        con.execute(f"ATTACH {base._aspas(legado.as_posix())} AS legado (READ_ONLY)")
        gravar("conciliacao_ano", """WITH atual AS (
            SELECT ano, count(*) registros, count(DISTINCT CASE WHEN grain_denuncia_confiavel=1 THEN id_denuncia END) denuncias,
            sum(indicio_penal)::BIGINT penal FROM disque100.registros_sc GROUP BY ano
        ), anterior AS (
            SELECT ano, count(*) registros, count(DISTINCT CASE WHEN grain_denuncia_confiavel=1 THEN id_denuncia END) denuncias,
            sum(indicio_penal)::BIGINT penal FROM legado.fato_denuncias GROUP BY ano
        ) SELECT coalesce(a.ano,b.ano) ano, coalesce(a.registros,0) registros,
            coalesce(b.registros,0) registros_anteriores, coalesce(a.registros,0)-coalesce(b.registros,0) diferenca_registros,
            coalesce(a.denuncias,0) denuncias, coalesce(b.denuncias,0) denuncias_anteriores,
            coalesce(a.denuncias,0)-coalesce(b.denuncias,0) diferenca_denuncias,
            coalesce(a.penal,0) penal, coalesce(b.penal,0) penal_anterior,
            coalesce(a.penal,0)-coalesce(b.penal,0) diferenca_penal
            FROM atual a FULL JOIN anterior b ON a.ano=b.ano ORDER BY ano""",
               "Comparação anual com a base do gerador legado, sem modificar a referência",
               {"ano": "Ano do arquivo", "registros": "Registros atuais", "registros_anteriores": "Registros na base anterior",
                "diferenca_registros": "Registros atuais menos anteriores", "denuncias": "Denúncias distintas confiáveis atuais",
                "denuncias_anteriores": "Denúncias distintas confiáveis anteriores", "diferenca_denuncias": "Denúncias atuais menos anteriores",
                "penal": "Registros com indício penal atuais", "penal_anterior": "Registros com indício penal anteriores",
                "diferenca_penal": "Registros penais atuais menos anteriores"}, "ano")
        gravar("ajustes_municipios", """WITH atual AS (
            SELECT *, row_number() OVER (PARTITION BY arquivo_origem ORDER BY linha_origem) AS indice_sc
            FROM disque100.registros_sc
        ) SELECT a.ano, a.semestre, a.municipio_original, b.ibge_code AS codigo_anterior,
            a.cod_ibge, count(*) AS registros
            FROM atual a JOIN legado.fato_denuncias b
            ON b.id_fato=concat(a.ano,'_',a.semestre,'_',a.indice_sc)
            WHERE a.cod_ibge IS DISTINCT FROM nullif(b.ibge_code,'4200000')
            GROUP BY ALL ORDER BY a.ano, a.semestre, a.municipio_original""",
               "Mudanças de município contra a referência legada; correlação pela ordem da linha de SC no mesmo arquivo",
               {"ano": "Ano do arquivo", "semestre": "Semestre do arquivo", "municipio_original": "Valor na fonte",
                "codigo_anterior": "Código da referência legada, incluindo o sentinela 4200000",
                "cod_ibge": "Código validado pela fonte geo", "registros": "Quantidade de registros com a mesma alteração"})
        con.execute("DETACH legado")
    ex.registrar_carga("gold", "gold", "ok", linhas=n, hash_entrada=entrada, inicio=inicio)
    ex.registrar_carga("transformacao", "gold", "ok", hash_entrada=regras, inicio=inicio)
    return {"status": "ok", "hash_entrada": entrada}


def exportar(cfg):
    pasta = carregar().caminhos.processados
    saidas = {}
    with base.conexao(FONTE, somente_leitura=True) as con:
        for tabela, nome in (("fato_pericial_sem_grupo", "sc_pericial_sem_grupo.parquet"),
                            ("fato_pericial_criancas_idosos", "sc_pericial_criancas_idosos.parquet")):
            destino = pasta / nome
            con.execute(f"COPY (SELECT * FROM disque100.{tabela} ORDER BY id_fato) "
                        f"TO {base._aspas(destino.as_posix())} (FORMAT PARQUET, COMPRESSION ZSTD)")
            saidas[tabela] = str(destino)
        relatorio = {t: con.execute(f"SELECT * FROM disque100.{t} ORDER BY 1").pl().to_dicts()
                     for t in ("funil_pericial", "conciliacao_ano", "qualidade_periodo", "ajustes_municipios")}
        ano = int(cfg["funil"]["ano_inicial"])
        relatorio["decisao_crimes_contra_a_vida"] = {
            "incluidos": "CRIMES_CONTRA_A_VIDA" in cfg["funil"]["categorias_periciais"],
            "justificativa": cfg["funil"]["justificativa_exclusao_vida"],
            "registros_sc_desde_2021": con.execute(
                "SELECT count(*) FROM disque100.registros_sc WHERE ano >= ? AND categoria_penal='CRIMES_CONTRA_A_VIDA'",
                [ano]).fetchone()[0],
            "registros_com_municipio_desde_2021": con.execute(
                "SELECT count(*) FROM disque100.registros_sc WHERE ano >= ? AND cod_ibge IS NOT NULL "
                "AND categoria_penal='CRIMES_CONTRA_A_VIDA'", [ano]).fetchone()[0],
        }
        relatorio["registros_sem_grupo_periciais"] = con.execute(
            "SELECT count(*) FROM disque100.fato_pericial_sem_grupo").fetchone()[0]
    relatorio["referencia_n2"] = cfg["referencia_n2"]
    relatorio["hash_base_anterior"] = bronze.sha256_arquivo(
        carregar().caminhos.raiz / cfg["validacao"]["base_anterior"])
    relatorio["inventario"] = []
    for recurso in cfg["recursos"]:
        v = bronze.ultima(FONTE, recurso)
        r = silver.ResolvedorColunas(pl.read_parquet_schema(v.caminho))
        relatorio["inventario"].append({"recurso": recurso,
            "arquivo": Path(cfg["recursos"][recurso]["arquivo"].replace("\\", "/")).name,
            "sha256": v.sha256, **r.relatorio()})
    referencia = carregar_referencia(cfg, carregar().caminhos.raiz)
    with base.conexao(FONTE, somente_leitura=True) as con:
        relatorio["conciliacao_arquivos"] = conciliar_arquivos(con, cfg, relatorio["inventario"], referencia)
    destino = pasta / "sc_conciliacao_disque100.json"
    destino.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    saidas["conciliacao"] = str(destino)
    return saidas
