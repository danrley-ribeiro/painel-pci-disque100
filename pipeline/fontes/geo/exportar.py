"""Saídas do gold da fonte geo para quem não lê a base DuckDB.

1. `data/processed/`: os três arquivos que o painel Streamlit já lê, no mesmo
   formato de antes (as chaves antigas continuam; as novas só se somam):
     sc_malha_municipios.geojson       malha mínima, anéis no sentido do D3/Plotly
     sc_municipios_distancia_pci.json  distância até a PCI (linha reta e, agora, rodoviária)
     sc_eixos_rodoviarios.json         rodovias BR/SC, agora com o traçado real do OSM
2. `data/gold/geo/*.parquet`: cópia das tabelas gold, para abrir no pandas/polars.
3. `docs/dados/geo_dicionario.md`: dicionário de dados gerado do catálogo
   (`meta.catalogo`), então nunca fica desatualizado em relação à base.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import polars as pl
import shapely

from pipeline.clientes.ibge import rewind_para_d3
from pipeline.fontes.geo import FONTE
from pipeline.nucleo import base, bronze
from pipeline.nucleo.config import carregar
from pipeline.nucleo.dicionario import gerar as gerar_dicionario
from pipeline.nucleo.geo import coords_latlon
from pipeline.nucleo.log import obter

log = obter("geo.exportar")


def milhar(valor: float) -> str:
    """1234567 -> '1.234.567' (separador de milhar brasileiro, sem casas decimais)."""
    return f"{valor:,.0f}".replace(",", ".")


def _gravar_json(destino: Path, dados: Any, **kw: Any) -> None:
    tmp = destino.with_suffix(destino.suffix + ".parcial")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, **kw)
    tmp.replace(destino)


def malha_painel(destino: Path) -> int:
    malha = bronze.ultima(FONTE, "ibge_malha_minima").ler_json()
    _gravar_json(destino, rewind_para_d3(malha), separators=(",", ":"))
    return len(malha["features"])


def distancia_pci(cfg: Dict[str, Any], destino: Path) -> int:
    a = cfg["acessibilidade"]
    with base.conexao(FONTE, somente_leitura=True) as con:
        df = con.execute("""
            SELECT d.cod_ibge, d.nome, d.regiao_intermediaria, d.regiao_imediata, d.populacao_2022,
                   a.*, u1.nome AS pci_centroide_nome, u1.municipio_declarado AS pci_centroide_municipio,
                   u2.nome AS pci_rodoviaria_nome
            FROM geo.dim_municipios d
            JOIN geo.acessibilidade_pci a USING (cod_ibge)
            LEFT JOIN geo.unidades_pci u1 ON u1.sigla = a.pci_centroide_sigla
            LEFT JOIN geo.unidades_pci u2 ON u2.sigla = a.pci_rodoviaria_sigla
            ORDER BY d.cod_ibge
        """).pl()
        n_pci = con.execute("SELECT count(*) FROM geo.unidades_pci").fetchone()[0]
    municipios = {}
    for r in df.to_dicts():
        cent = r["distancia_centroide_linha_reta_km"]
        municipios[r["cod_ibge"]] = {
            # chaves antigas: o painel lê estas
            "ibge_code": r["cod_ibge"],
            "municipio": r["nome"],
            "regiao_intermediaria": r["regiao_intermediaria"],
            "regiao_imediata": r["regiao_imediata"],
            "populacao_censo_2022": r["populacao_2022"],
            "lat": round(r["centroide_lat"], 5),
            "lng": round(r["centroide_lon"], 5),
            "distancia_pci_km_linha_reta": round(cent, 1),
            "pci_proxima": r["pci_centroide_nome"],
            "pci_proxima_municipio": r["pci_centroide_municipio"],
            "faixa_distancia": (a["faixa_proxima"] if cent < a["faixa_proxima_km"]
                                else a["faixa_intermediaria"] if cent <= a["faixa_intermediaria_km"]
                                else a["faixa_distante"]),
            # chaves novas (issue #43)
            "sede_lat": round(r["lat"], 5),
            "sede_lng": round(r["lon"], 5),
            "origem_ponto": r["origem_ponto"],
            "distancia_sede_km_linha_reta": round(r["distancia_linha_reta_km"], 1),
            "distancia_pci_km_rodoviaria": round(r["distancia_rodoviaria_km"], 1),
            "pci_proxima_rodoviaria": r["pci_rodoviaria_nome"],
            "pci_proxima_rodoviaria_municipio": r["pci_rodoviaria_municipio"],
            "faixa_distancia_rodoviaria": r["faixa_rodoviaria"],
            "sinuosidade": r["sinuosidade"],
            "alerta_acesso_rede": r["alerta_acesso"],
        }
    saida = {
        "metadata": {
            "metodo": "haversine_geodesico",
            "descricao": (
                "distancia_pci_km_linha_reta: linha reta entre o centroide geométrico do município e a "
                "unidade da Polícia Científica mais próxima (método original do painel). "
                "distancia_pci_km_rodoviaria: menor caminho pela malha rodoviária do OpenStreetMap "
                "(motorway a secondary) a partir da sede municipal, somando em linha reta os trechos de "
                "acesso à rede. Nenhuma das duas é tempo de deslocamento."
            ),
            "raio_terrestre_km": 6371.0088,
            "fonte_malha": "IBGE, API de Malhas v4 (mínima para o mapa, intermediária para os cálculos)",
            "fonte_unidades": "Polícia Científica de Santa Catarina, portal de unidades",
            "fonte_populacao": "IBGE, Censo Demográfico 2022, tabela SIDRA 4714",
            "fonte_malha_viaria": "OpenStreetMap (© colaboradores do OpenStreetMap, ODbL), via Overpass API",
            "fonte_sedes": "OpenStreetMap, nó admin_centre da relação de cada município",
            "faixas_km": {
                a["faixa_proxima"]: f"< {a['faixa_proxima_km']:.0f}",
                a["faixa_intermediaria"]: f"{a['faixa_proxima_km']:.0f} a {a['faixa_intermediaria_km']:.0f}",
                a["faixa_distante"]: f"> {a['faixa_intermediaria_km']:.0f}",
            },
            "municipios": len(municipios),
            "unidades_periciais": int(n_pci),
            "gerado_em": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "gerado_por": "python -m pipeline geo (pipeline/fontes/geo)",
        },
        "municipios": municipios,
    }
    _gravar_json(destino, saida, indent=1)
    return len(municipios)


def eixos_painel(cfg: Dict[str, Any], destino: Path) -> int:
    exp = cfg["exportacao"]
    with base.conexao(FONTE, somente_leitura=True) as con:
        rod = con.execute(
            "SELECT ref_principal, jurisdicao, classe_base, comprimento_km, geom_wkt FROM geo.rodovias "
            "WHERE jurisdicao IN ('federal', 'estadual') AND classe_base IN (SELECT unnest(?))",
            [exp["classes_painel"]],
        ).pl()
    eixos: List[Dict[str, Any]] = []
    for (ref, jur), g in rod.group_by("ref_principal", "jurisdicao", maintain_order=True):
        linhas = shapely.line_merge(shapely.union_all(shapely.from_wkt(g["geom_wkt"].to_numpy())))
        simples = shapely.simplify(linhas, exp["simplificar_graus"], preserve_topology=False)
        partes = coords_latlon(simples, casas=4)
        coords: List[Any] = []
        for p in partes:
            if len(p) < 2:
                continue
            if coords:
                coords.append([None, None])        # quebra de traçado (o Plotly entende None como lacuna)
            coords.extend(p)
        if not coords:
            continue
        km = float(g["comprimento_km"].sum())
        eixos.append({
            "nome": ref,
            "descricao": f"Rodovia {'federal' if jur == 'federal' else 'estadual'}, {milhar(km)} km mapeados em SC (OSM)",
            "tipo": jur,
            "extensao_km": round(km, 1),
            "coords": coords,
        })
    eixos.sort(key=lambda e: (e["tipo"] != "federal", -e["extensao_km"]))
    _gravar_json(destino, {
        "metadata": {
            "natureza": "tracado OpenStreetMap simplificado",
            "advertencia": (
                "Traçado das rodovias federais e estaduais do OpenStreetMap, simplificado para o mapa "
                f"(tolerância {exp['simplificar_graus']} grau). Lacunas no traçado são marcadas com null. "
                "A extensão vem do traçado completo, antes da simplificação."
            ),
            "classes": exp["classes_painel"],
            "eixos": len(eixos),
            "federais": sum(1 for e in eixos if e["tipo"] == "federal"),
            "estaduais": sum(1 for e in eixos if e["tipo"] == "estadual"),
            "fonte": "OpenStreetMap (© colaboradores do OpenStreetMap, ODbL)",
        },
        "eixos": eixos,
    }, separators=(",", ":"))
    return len(eixos)


def parquet_gold(pasta: Path) -> Dict[str, int]:
    pasta.mkdir(parents=True, exist_ok=True)
    out = {}
    with base.conexao(FONTE, somente_leitura=True) as con:
        tabelas = [r[0] for r in con.execute(
            "SELECT tabela FROM meta.catalogo WHERE esquema='geo' AND camada='gold' ORDER BY tabela").fetchall()]
        for t in tabelas:
            destino = pasta / f"{t}.parquet"
            con.execute(f"COPY geo.{t} TO '{destino.as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
            out[t] = destino.stat().st_size
    return out


def dicionario(destino: Path) -> None:
    gerar_dicionario(FONTE, "geo", destino,
                     nota="Coordenadas em graus (SIRGAS 2000); geometrias em WKT.")


def exportar(cfg: Dict[str, Any]) -> Dict[str, Any]:
    c = carregar().caminhos
    proc = c.processados
    res = {
        "sc_malha_municipios.geojson": malha_painel(proc / "sc_malha_municipios.geojson"),
        "sc_municipios_distancia_pci.json": distancia_pci(cfg, proc / "sc_municipios_distancia_pci.json"),
        "sc_eixos_rodoviarios.json": eixos_painel(cfg, proc / "sc_eixos_rodoviarios.json"),
        "parquet": parquet_gold(c.gold / FONTE),
    }
    dicionario(c.raiz / "docs" / "dados" / "geo_dicionario.md")
    log.info("exportação: %s", {k: v for k, v in res.items() if k != "parquet"})
    return res
