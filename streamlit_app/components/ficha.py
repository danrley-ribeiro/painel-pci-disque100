"""Ficha do município escolhido na barra lateral: acesso, demanda, zona, telefonia, situação no cenário recomendado
e indício de subnotificação (#54)."""

from __future__ import annotations

from typing import Dict, Optional

import pandas as pd
import streamlit as st

from streamlit_app.components.publico import ROTULO, Recorte
from streamlit_app.data_loader import (carregar_cenarios, carregar_complementares, carregar_municipal,
                                       carregar_subnotificacao)
from streamlit_app.utils.formatters import formatar_numero

CASOS = {"total": ("casos_periodo", "populacao_alvo"), "criancas": ("casos_criancas_adolescentes", "populacao_criancas_adolescentes"),
         "idosos": ("casos_idosos", "populacao_idosos")}

# Indício de subnotificação (#54): classes do mapa. Com os dois públicos juntos, a classe diz em qual deles há indício.
SEM_INDICIO, DOIS_CANAIS = "Sem indício", "Registro baixo nos dois canais"
INDICIO = {"Saúde abaixo do esperado": "#c0392b", "Disque 100 abaixo do esperado": "#2a78d6", DOIS_CANAIS: "#eda100",
           SEM_INDICIO: "#e7e6e1"}
INDICIO_PUBLICOS = {"Crianças e idosos": "#6b0f1a", "Só crianças e adolescentes": "#2a78d6",
                    "Só pessoas idosas": "#eb6834", SEM_INDICIO: "#e7e6e1"}


def linha(cod_ibge: str) -> Optional[pd.Series]:
    """Tudo o que o painel sabe do município numa linha (ou None)."""
    mun = carregar_municipal()
    if mun.get("erro"):
        return None
    df = mun["municipios"]
    achado = df[df["cod_ibge"].eq(str(cod_ibge))]
    if achado.empty:
        return None
    m = achado.iloc[0].copy()
    cen = carregar_cenarios()
    if not cen.get("erro"):
        rec_id = cen["metricas"]["recomendacao"]["cenario_id"]
        c = cen["municipios"]
        c = c[c["cod_ibge"].astype(str).eq(str(cod_ibge))]
        atual = c[c["cenario_id"].eq("sede|60|-|atual|n0|m0|r0")]
        rec = c[c["cenario_id"].eq(rec_id)]
        if len(atual):
            m["minutos_sede"] = float(atual["minutos_atual"].iloc[0])
        if len(rec):
            m["classe_recomendado"] = rec["classe"].iloc[0]
            m["minutos_recomendado"] = float(rec["minutos_efetivo"].iloc[0])
            m["parada"] = rec["parada"].iloc[0]
    return m


def destaque(cod_ibge: Optional[str]) -> Optional[Dict]:
    """Camada de mapa com o município escolhido (estrela)."""
    if not cod_ibge:
        return None
    m = linha(cod_ibge)
    if m is None:
        return None
    return {"lat": [m["lat"]], "lon": [m["lon"]], "texto": [m["municipio"]], "nome": m["municipio"], "cor": "#e34948",
            "tamanho": 16}


def _classe_indicio(d: pd.DataFrame) -> pd.Series:
    """Classe de um público: o sentido do indício; sem sentido, o registro baixo nos dois canais."""
    classe = d["indicio"].where(d["indicio"].isin(list(INDICIO)), SEM_INDICIO)
    return classe.mask(classe.eq(SEM_INDICIO) & d["registro_baixo_dois_canais"], DOIS_CANAIS)


def indicio(publico: str) -> Optional[pd.DataFrame]:
    """Por município: `classe_indicio`, `tem_indicio` e `texto_indicio` (para o mapa), no público do recorte.

    A #54 só tem crianças e idosos; com os dois públicos juntos, a classe diz em qual deles o município tem indício.
    """
    sub = carregar_subnotificacao()
    if sub.get("erro"):
        return None
    d = sub["municipios"].copy()
    d["classe"] = _classe_indicio(d)
    d["texto"] = (d["classe"] + " (SINAN " + d["sinan"].map(formatar_numero) + " × Disque 100 "
                  + d["disque100"].map(formatar_numero) + ")")
    if publico != "total":
        d = d[d["publico"].eq(publico)]
        return pd.DataFrame({"cod_ibge": d["cod_ibge"], "classe_indicio": d["classe"],
                             "tem_indicio": d["indicio_subnotificacao"].astype(bool),
                             "texto_indicio": "Indício: " + d["texto"]}).reset_index(drop=True)
    c, i = (d[d["publico"].eq(p)].set_index("cod_ibge") for p in ("criancas", "idosos"))
    i = i.reindex(c.index)
    tem_c, tem_i = c["indicio_subnotificacao"].astype(bool), i["indicio_subnotificacao"].astype(bool)
    classe = pd.Series(SEM_INDICIO, index=c.index)
    classe[tem_c & tem_i] = "Crianças e idosos"
    classe[tem_c & ~tem_i] = "Só crianças e adolescentes"
    classe[~tem_c & tem_i] = "Só pessoas idosas"
    return pd.DataFrame({"cod_ibge": c.index.to_numpy(), "classe_indicio": classe.to_numpy(),
                         "tem_indicio": (tem_c | tem_i).to_numpy(),
                         "texto_indicio": ("Indício em crianças: " + c["texto"] + "<br>Indício em idosos: "
                                           + i["texto"]).to_numpy()})


def cores_indicio(publico: str) -> Dict[str, str]:
    return INDICIO_PUBLICOS if publico == "total" else INDICIO


def periodo_indicio() -> str:
    """Período somado no indício, como publicado nas métricas da #54 (ex.: "2021 a 2025")."""
    sub = carregar_subnotificacao()
    return "" if sub.get("erro") else str(sub["metricas"]["periodo"]).split(" (")[0]


def _linhas_indicio(r: Recorte) -> list:
    """Uma frase por público com o indício do município, os dois registros e a razão contra o município típico."""
    sub = carregar_subnotificacao()
    if sub.get("erro"):
        return []
    d = sub["municipios"]
    d = d[d["cod_ibge"].eq(str(r.cod_ibge))]
    linhas = []
    for publico in (("criancas", "idosos") if r.publico == "total" else (r.publico,)):
        m = d[d["publico"].eq(publico)]
        if m.empty:
            continue
        m = m.iloc[0]
        situacao = m["indicio"] if m["indicio"] in INDICIO else SEM_INDICIO.lower()
        if m["registro_baixo_dois_canais"]:
            situacao += ", com registro baixo nos dois canais"
        notificacoes = "notificação" if m["sinan"] == 1 else "notificações"
        denuncias = "denúncia" if m["disque100"] == 1 else "denúncias"
        linhas.append(
            f"**Indício de subnotificação · {ROTULO[publico].lower()}:** {situacao}. Saúde (SINAN): "
            f"{formatar_numero(m['sinan'])} {notificacoes}; Disque 100: {formatar_numero(m['disque100'])} {denuncias}, de "
            f"{periodo_indicio()}. Razão SINAN/Disque 100: {formatar_numero(m['razao_suavizada'], 2)} (suavizada), contra "
            f"{formatar_numero(m['razao_referencia'], 2)} no município típico.")
    return linhas


def render(r: Recorte) -> None:
    if not r.cod_ibge:
        return
    m = linha(r.cod_ibge)
    if m is None:
        st.caption("Município sem dados nas saídas dos modelos.")
        return
    casos, pop = CASOS[r.publico]
    taxa = m[casos] / (m[pop] * 5) * 1e5 if m[pop] else float("nan")
    comp = carregar_complementares()
    lisa = ""
    if not comp.get("erro"):
        l = comp["lisa"][comp["lisa"]["publico"].eq(r.publico) & comp["lisa"]["cod_ibge"].eq(str(r.cod_ibge))]
        lisa = l["classe_lisa"].iloc[0] if len(l) else ""
    with st.container(border=True):
        st.markdown(f"**{m['municipio']}** · região de {m['regiao']} · {m['zona_nome']} (prioridade {m['prioridade_zona'].lower()})")
        c = st.columns(6)
        c[0].metric("Até a PCI", f"{formatar_numero(m.get('minutos_sede', m['minutos']), 0)} min",
                    help=f"Tempo de carro da sede até a unidade de {m['pci_municipio']} (OSRM).")
        c[1].metric(f"Denúncias 2021–2025", formatar_numero(m[casos]), help=f"Denúncias periciais de {r.rotulo_publico.lower()}.")
        c[2].metric("Por 100 mil/ano", formatar_numero(taxa, 0), help=f"Sobre {formatar_numero(m[pop])} pessoas do público.")
        c[3].metric("Casos projetados 2026", formatar_numero(m["casos_projetados"], 1) if pd.notna(m["casos_projetados"]) else "—",
                    help="Crianças, adolescentes e idosos, projeção para 2026.")
        c[4].metric("Moradores com 4G/5G", f"{formatar_numero(m['moradores_4g5g_pct'], 0)}%",
                    help=f"Anatel; {int(m['erbs_dados'] or 0)} antenas 4G/5G (Conexis).")
        c[5].metric("No cenário recomendado", m.get("classe_recomendado", "—"),
                    help=(f"Tempo efetivo: {formatar_numero(m['minutos_recomendado'], 0)} min"
                          + (f"; parada da Unidade Móvel em {m['parada']}" if isinstance(m.get("parada"), str) and m["parada"] else ""))
                    if "minutos_recomendado" in m else None)
        if lisa and lisa != "Não significativo":
            st.caption(f"Bolsão de taxa (LISA): {lisa}.")
        for texto in _linhas_indicio(r):
            st.caption(texto)


def acesso_publico(r: Recorte, cenario_id: str = "sede|60|-|atual|n0|m0|r0") -> Optional[pd.DataFrame]:
    """Por município do recorte: minutos até o atendimento no cenário, denúncias/ano e população do público.

    Denúncias/ano = média de 2021 a 2025 (Disque 100), para o público escolhido na barra lateral.
    """
    mun, cen = carregar_municipal(), carregar_cenarios()
    if mun.get("erro") or cen.get("erro"):
        return None
    casos, pop = CASOS[r.publico]
    df = mun["municipios"][["cod_ibge", "municipio", "regiao", casos, pop]].rename(columns={casos: "casos", pop: "pop"})
    c = cen["municipios"][cen["municipios"]["cenario_id"].eq(cenario_id)][["cod_ibge", "minutos_atual", "minutos_efetivo"]]
    df = df.merge(c.assign(cod_ibge=c["cod_ibge"].astype(str)), on="cod_ibge", how="left")
    df["casos_ano"] = df["casos"] / 5
    if r.cod_ibge:
        df = df[df["cod_ibge"].eq(r.cod_ibge)]
    elif r.regiao:
        df = df[df["regiao"].eq(r.regiao)]
    return df
