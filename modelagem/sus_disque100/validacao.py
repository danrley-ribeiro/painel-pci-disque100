"""QA somente leitura: integridade, cálculos e atualidade dos artefatos da #53."""

from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from .assinaturas import codigo
from .avaliacao import conferir_referencia, metricas
from .contrato import ARQUIVOS, ler_resumo
from .dados import ler
from .relatorio import conclusao
from .series import correlacoes, sazonalidade


def validar(banco, destino, referencia):
    resumo = ler_resumo(destino)
    if resumo["sha256_codigo"] != codigo():
        raise ValueError("Código mudou; regenere as saídas da #53")
    if resumo["sha256_referencia_31"] != hashlib.sha256(referencia.read_bytes()).hexdigest():
        raise ValueError("Referência #31 mudou; regenere a comparação")
    for nome, esperado in resumo["sha256_saidas"].items():
        if hashlib.sha256((destino / nome).read_bytes()).hexdigest() != esperado:
            raise ValueError(f"Hash divergente: {nome}")
    tabelas = {k: pd.read_parquet(destino / nome) for k, nome in ARQUIVOS.items()}
    chaves = {"series": ["publico", "regiao", "mes"],
              "correlacoes": ["publico", "regiao", "transformacao", "defasagem_meses"],
              "sazonalidade": ["publico", "regiao", "fonte", "mes_ano"],
              "retroteste": ["publico", "regiao", "metodo", "origem", "horizonte"],
              "erros": ["publico", "regiao", "metodo", "janela"]}
    for nome, df in tabelas.items():
        if df.empty or df[chaves[nome]].isna().any().any() or df.duplicated(chaves[nome]).any():
            raise ValueError(f"Chaves inválidas em {nome}")
    atuais, _, _, auditoria = ler(banco)
    if auditoria["sha256_entradas"] != resumo["sha256_entradas"]:
        raise ValueError("Dados de entrada mudaram; regenere as saídas da #53")
    pd.testing.assert_frame_equal(tabelas["series"], atuais)
    pd.testing.assert_frame_equal(tabelas["correlacoes"], correlacoes(atuais))
    pd.testing.assert_frame_equal(tabelas["sazonalidade"], sazonalidade(atuais))
    retro = tabelas["retroteste"]
    if not np.isfinite(retro[["observado", "previsto", "erro_absoluto"]]).all().all() or retro["previsto"].lt(0).any():
        raise ValueError("Retroteste contém números inválidos")
    obs = retro.merge(atuais, on=["publico", "regiao", "mes"], validate="many_to_one")
    if not obs["observado"].eq(obs["denuncias_observadas"]).all():
        raise ValueError("Observações do retroteste divergentes da série")
    if not (retro["mes"].dt.to_period("M").astype(int) - retro["origem"].dt.to_period("M").astype(int)).eq(retro["horizonte"]).all():
        raise ValueError("Horizonte ou mês-alvo incorreto")
    np.testing.assert_allclose(retro["erro_absoluto"], (retro["observado"] - retro["previsto"]).abs(), rtol=0, atol=0)
    for publico, df in retro.groupby("publico"):
        base = None
        for _, grupo in df.groupby("metodo"):
            idx = grupo[["regiao", "origem", "horizonte", "mes"]].reset_index(drop=True)
            if base is None:
                base = idx
            else:
                pd.testing.assert_frame_equal(base, idx)
    pd.testing.assert_frame_equal(tabelas["erros"], metricas(retro))
    conferir_referencia(tabelas["erros"], json.loads(referencia.read_text(encoding="utf-8")))
    if resumo["conclusao"] != conclusao(resumo, tabelas):
        raise ValueError("Conclusões não correspondem às métricas atuais")
    print("QA #53 aprovado: hashes, atualidade, chaves, cobertura, correlações, sazonalidade, pareamento, MAE e referência #31.")
    print({nome: len(df) for nome, df in tabelas.items()})
    return {nome: len(df) for nome, df in tabelas.items()}
