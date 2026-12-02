"""Contrato de saída da comparação entre públicos (versão 1): arquivos em `data/processed` e relatório JSON."""

from __future__ import annotations

import hashlib
import json
from importlib.metadata import version

from .constantes import ALFA, ANOS, DIMENSOES, ESPERADO_MINIMO, RECORTES, Z_DESTAQUE

VERSAO_CONTRATO = 1
ARQUIVO_METRICAS = "sc_comparacao_publicos_metricas.json"
ARQUIVOS = {
    "testes": "sc_comparacao_publicos_testes.parquet",
    "residuos": "sc_comparacao_publicos_residuos.parquet",
    "frequencias": "sc_comparacao_publicos_frequencias.parquet",
    "taxas": "sc_comparacao_publicos_taxas.parquet",
    "concentracao": "sc_comparacao_publicos_concentracao.parquet",
    "hipoteses": "sc_comparacao_publicos_hipoteses.parquet",
    "sintese": "sc_comparacao_publicos_sintese.parquet",
}


def gravar_parquets(saidas, destino):
    """Grava cada saída em Parquet e devolve o SHA-256 de cada arquivo."""
    destino.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for chave, df in saidas.items():
        caminho = destino / ARQUIVOS[chave]
        df.to_parquet(caminho, index=False)
        hashes[caminho.name] = hashlib.sha256(caminho.read_bytes()).hexdigest()
    return hashes


def gravar_resumo(resumo, destino):
    (destino / ARQUIVO_METRICAS).write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def montar_resumo(*, fontes, cobertura, n_registros, n_denuncias, n_mistas, testes, taxas_estado, concentracao,
                  sintese, hashes):
    """Relatório JSON: tipo de análise, bases, método, resultado de cada hipótese, taxas estaduais e hashes."""
    testaveis = [t for t in testes if t["p_holm"] is not None]
    return {
        "issue": 52, "versao_contrato": VERSAO_CONTRATO, "situacao": "gerada",
        "tipo_modelo_saida": "Testes de hipóteses (qui-quadrado de independência 2×k com correção de Holm), "
                             "V de Cramér e resíduos padronizados ajustados; taxas descritivas por 100 mil",
        "objetivo": "Comparar as denúncias do Disque 100 envolvendo crianças e adolescentes com as envolvendo "
                    "pessoas idosas em SC: tipo de violação, violência sexual, relação com o suspeito, local, "
                    "caráter emergencial, gênero e território",
        "unidade": "denúncia única por grupo (uma denúncia com vítimas dos dois grupos sai dos testes)",
        "periodo": {"anos": [ANOS[0], ANOS[-1]], "observacao": "anos completos; 2026 tem só o 1º semestre"},
        "bases_avaliacao": {
            "base_principal": "disque100.registros_sc: todas as violações de crianças/adolescentes (0 a 17) e de "
                              "pessoas idosas (60+); o recorte com indício penal usa a marcação indicio_penal da #46. "
                              "Por isso os totais são maiores que os da #31/#32, que usam o recorte pericial "
                              "(disque100.fato_denuncias)",
            "populacao": "ibge.populacao_faixa_etaria (estrutura de 2022: 0 a 14 + 3/5 de 15 a 19; 60+) aplicada a "
                         "ibge.populacao_anual; 2023 = média de 2022 e 2024 (modelagem/_compartilhado.py)",
        },
        "integracoes": fontes,
        "metodo": {
            "teste": "qui-quadrado 2×k sem correção de continuidade por dimensão e recorte; categorias com frequência "
                     f"conjunta abaixo da que garante esperado >= {ESPERADO_MINIMO} viram 'Outros'",
            "valor_da_denuncia": "moda das violações da denúncia (desempate alfabético); a classificação sexual marca "
                                 "a denúncia com ao menos uma violação sexual",
            "correcao": f"Holm sobre os {len(testaveis)} testes feitos ({len(DIMENSOES)} dimensões × "
                        f"{len(RECORTES)} recortes)",
            "efeito": "V de Cramér; resíduo padronizado ajustado por célula, destaque quando "
                      f"|z| >= {Z_DESTAQUE}",
            "taxas": "denúncias únicas por 100 mil habitantes do público; linha estadual com a população dos 295 "
                     "municípios",
            "concentracao": "participação dos 5 maiores municípios, Gini e HHI das denúncias municipais",
            "ressalvas": [
                "Indício penal é classificação automática por taxonomia, não crime confirmado nem perícia realizada",
                "Denúncia registrada sofre subnotificação e não mede a prevalência da violência",
                "O campo de emergência cobre cerca de 3% das denúncias; o teste vale só para as preenchidas",
                "A população de 0 a 17 anos aproxima 15 a 17 por 3/5 da faixa de 15 a 19 anos",
            ]},
        "parametros": {"alfa": ALFA, "esperado_minimo": ESPERADO_MINIMO, "z_destaque": Z_DESTAQUE},
        "cobertura": cobertura,
        "totais": {"violacoes_com_grupo_alvo": n_registros, "denuncias_grupo": n_denuncias,
                   "denuncias_mistas_fora_dos_testes": n_mistas,
                   "testes_feitos": len(testaveis),
                   "testes_com_esperado_abaixo_do_minimo": sum(
                       1 for t in testaveis if t["min_esperado"] < ESPERADO_MINIMO)},
        "hipoteses": [{k: s[k] for k in ("recorte", "dimensao", "situacao", "p_holm", "v_cramer", "resultado",
                                         "resultado_direcional")} for s in sintese],
        "taxas_estado": taxas_estado,
        "concentracao": concentracao,
        "versoes": {p: version(p) for p in ("polars", "pandas", "scipy", "duckdb", "pyarrow")},
        "sha256_saidas": hashes,
    }
