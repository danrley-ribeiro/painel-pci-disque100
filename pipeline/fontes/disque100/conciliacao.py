"""Compara os recursos históricos sem rejeitar a expansão para períodos novos."""

import json
from collections import Counter
from pathlib import Path


def carregar_referencia(cfg, raiz):
    caminho = Path(raiz) / cfg["validacao"]["referencia_arquivos"]
    return json.loads(caminho.read_text(encoding="utf-8"))


def conciliar_arquivos(con, cfg, inventario, referencia):
    """Reconta o universo; diferenças históricas e hashes revisados são explícitos."""
    historicos = {r["arquivo_origem"]: r for r in referencia["arquivos"]}
    if not historicos or len(historicos) != len(referencia["arquivos"]):
        raise ValueError("Referência histórica vazia ou com arquivos duplicados")
    limite = max((r["ano"], r["semestre"]) for r in historicos.values())
    hashes = {}
    for item in inventario:
        arquivo = item.get("arquivo") or cfg["recursos"][item["recurso"]]["arquivo"]
        arquivo = Path(arquivo.replace("\\", "/")).name
        if arquivo in hashes:
            raise ValueError(f"Arquivo repetido no inventário: {arquivo}")
        hashes[arquivo] = item["sha256"]
    linhas = con.execute("""SELECT arquivo_origem, ano, semestre, count(*) registros,
        count(DISTINCT CASE WHEN grain_denuncia_confiavel=1 THEN id_denuncia END) denuncias,
        sum(indicio_penal)::BIGINT penal FROM disque100.registros_sc
        GROUP BY arquivo_origem, ano, semestre""").fetchall()
    atuais = {}
    for arquivo, ano, semestre, registros, denuncias, penal in linhas:
        if arquivo in atuais:
            raise ValueError(f"Arquivo com mais de um período: {arquivo}")
        atuais[arquivo] = dict(ano=ano, semestre=semestre, registros=registros, denuncias=denuncias, penal=penal)
    periodos = Counter((r["ano"], r["semestre"]) for r in atuais.values())
    resultado = []
    for arquivo in sorted(historicos.keys() | atuais.keys() | hashes.keys()):
        ref, atual = historicos.get(arquivo), atuais.get(arquivo)
        info = atual or ref
        if info is None:
            raise ValueError(f"Arquivo do inventário sem registros de SC: {arquivo}")
        periodo = (info["ano"], info["semestre"])
        diferencas = {f"diferenca_{c}": (atual[c] if atual else 0) - (ref[c] if ref else 0)
                      for c in ("registros", "denuncias", "penal")}
        if atual is None:
            status = "ausente"
        elif not hashes.get(arquivo):
            status = "hash_ausente"
        elif periodos[periodo] > 1:
            status = "periodo_duplicado"
        elif ref is None:
            status = "novo" if periodo > limite else "periodo_fora_referencia"
        elif periodo != (ref["ano"], ref["semestre"]):
            status = "periodo_alterado"
        elif hashes[arquivo] != ref["sha256"]:
            status = "revisado"
        elif any(diferencas.values()):
            status = "divergente"
        else:
            status = "conciliado"
        resultado.append({"arquivo_origem": arquivo, "ano": info["ano"], "semestre": info["semestre"],
                          "status": status, "sha256": hashes.get(arquivo),
                          "sha256_referencia": ref["sha256"] if ref else None,
                          **{c: atual[c] if atual else 0 for c in ("registros", "denuncias", "penal")},
                          **diferencas})
    return sorted(resultado, key=lambda r: (r["ano"], r["semestre"], r["arquivo_origem"]))
