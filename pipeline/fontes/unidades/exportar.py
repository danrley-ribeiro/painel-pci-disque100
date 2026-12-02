"""Exporta as unidades para `data/processed/unidades_policia_cientifica_sc.json` e o dicionário de dados.

É o arquivo que a fonte geo lê (recurso `pci_unidades` de config/fontes/geo.toml)
e que o painel já usava. O formato das chaves é mantido igual ao do
levantamento antigo para nada quebrar do lado de lá.
"""

from __future__ import annotations

import json
from typing import Any, Dict

from pipeline.nucleo import base
from pipeline.nucleo.config import carregar
from pipeline.nucleo.dicionario import gerar as gerar_dicionario

ARQUIVO = "unidades_policia_cientifica_sc.json"
NOMES_SERVICO = {
    "medicina_legal": "Medicina Legal (IML / Lesão Corporal / Necropsia)",
    "criminalistica": "Criminalística e Perícias Forenses",
    "identificacao": "Identificação Civil e Criminal (CIN)",
}


def exportar(cfg: Dict[str, Any]) -> Dict[str, Any]:
    with base.conexao("unidades", somente_leitura=True) as con:
        unidades = con.execute("SELECT * FROM unidades.pci_unidades ORDER BY municipio").pl().to_dicts()
        servicos = con.execute("SELECT * FROM unidades.pci_servicos").pl().to_dicts()

    por_unidade: Dict[str, Dict[str, Any]] = {}
    for s in servicos:
        por_unidade.setdefault(s["slug"], {})[s["servico"]] = {
            "disponivel": True, "nome": NOMES_SERVICO.get(s["servico"], s["rotulo"]),
            "endereco": s["endereco"] or "", "telefone": s["telefone"] or "", "horario": s["horario"] or "",
        }

    saida = []
    for u in unidades:
        nome = u["nome"] or f"Núcleo Regional de Polícia Científica em {u['municipio']}"
        if u["sigla"] and u["sigla"] not in nome:
            nome = f"{nome} – {u['sigla']}"
        saida.append({
            "slug": u["slug"], "municipio": u["municipio"], "ibge_code": u["cod_ibge"],
            "latitude": u["lat"], "longitude": u["lon"], "rodovia_principal": u["rodovia_principal"],
            "url_oficial": u["url_oficial"], "nome_unidade": nome, "vinculacao": u["vinculacao"],
            "responsavel": u["responsavel"], "email": u["email"],
            "servicos": por_unidade.get(u["slug"], {}),
        })

    destino = carregar().caminhos.processados / ARQUIVO
    temporario = destino.with_suffix(".json.parcial")
    temporario.write_text(json.dumps(saida, ensure_ascii=False, indent=2), encoding="utf-8")
    temporario.replace(destino)
    gerar_dicionario("unidades", "unidades", carregar().caminhos.raiz / "docs" / "dados" / "unidades_dicionario.md",
                     nota="Fonte: portal da Polícia Científica de SC.")
    return {ARQUIVO: len(saida)}
