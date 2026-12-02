"""Modelos e validação: todos os modelos com a métrica e o selo, a conferência dos totais e as limitações (#34)."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from streamlit_app.components import narrativa as nv
from streamlit_app.data_loader import carregar_cenarios, carregar_registro_modelos, get_root_dir
from streamlit_app.utils.formatters import formatar_numero

ETAPAS = ["Vítimas e perfil", "Acesso à perícia", "Previsibilidade", "Zonas prioritárias", "Cenários"]


def _resultado(m) -> str:
    r = m.get("resultado") or {}
    for chave, rotulo in (("razao", "razão ao ano anterior"), ("silhouette", "silhouette"), ("f1_criancas", "F1 crianças"),
                          ("mae", "MAE"), ("irr", "IRR por 10 min"), ("or_idosos", "OR idosos por 10 min"),
                          ("moran_i", "I de Moran"), ("lift_maximo", "lift máximo"),
                          ("v_cramer_maximo", "maior V de Cramér")):
        if chave in r and isinstance(r[chave], (int, float)):
            return f"{rotulo} {formatar_numero(r[chave], 3 if chave in ('irr', 'or_idosos', 'moran_i', 'v_cramer_maximo') else 2)}"
    if "criancas" in r and isinstance(r["criancas"], dict) and "municipios_com_indicio" in r["criancas"]:
        return (f"indício em {r['criancas']['municipios_com_indicio']} municípios (crianças) e "
                f"{r['idosos']['municipios_com_indicio']} (idosos)")
    if "total" in r and isinstance(r["total"], dict) and "moran_i" in r["total"]:
        return f"I de Moran {formatar_numero(r['total']['moran_i'], 3)} (p {formatar_numero(r['total']['p_valor'], 3)})"
    if "regras" in r:
        return f"{r['regras']} regras; lift máximo {formatar_numero(r['lift_maximo'], 2)}"
    return ""


def render() -> None:
    nv.cabecalho("Modelos e validação", "Todos os modelos testados, com a métrica, o selo e a anotação de auditoria.")
    st.caption("Esta página não depende do público nem do território escolhidos.")
    reg = carregar_registro_modelos()
    if reg.get("erro"):
        st.warning("Registro de modelos ausente: rode `python -m modelagem.analises_complementares`.")
        return
    lista = pd.DataFrame(reg["lista"])
    contagem = lista["selo"].value_counts()
    nv.destaques([("Modelos e métodos testados", formatar_numero(len(lista)), None),
                  ("Sustentam a decisão", formatar_numero(contagem.get("sustenta a decisão", 0)), None),
                  ("Pouco conclusivos", formatar_numero(contagem.get("pouco conclusivo", 0)),
                   "Usados ou testados, mas sem vencer a referência: cada um tem anotação de auditoria."),
                  ("Descartados", formatar_numero(contagem.get("descartado", 0)), None)])

    selos = st.multiselect("Selo", ["sustenta a decisão", "pouco conclusivo", "descartado", "referência"],
                           default=["sustenta a decisão", "pouco conclusivo", "descartado"], key="confianca_selo")
    vis = lista[lista["selo"].isin(selos)].copy()
    vis["ordem"] = vis["etapa"].map({e: i for i, e in enumerate(ETAPAS)})
    vis = vis.sort_values(["ordem", "selo"])
    st.dataframe(pd.DataFrame({
        "Página": vis["etapa"], "Modelo": vis["modelo"], "Selo": vis["selo"], "Resultado": vis.apply(_resultado, axis=1, result_type="reduce"),
        "Anotação de auditoria": vis["nota_auditoria"], "Validação": vis["validacao"], "Tipo": vis["tipo"],
        "Proposto em": vis["proposta"]}), hide_index=True, width="stretch", height=520,
        column_config={"Anotação de auditoria": st.column_config.TextColumn(width="large"),
                       "Modelo": st.column_config.TextColumn(width="medium")})
    st.download_button("Baixar o registro dos modelos (JSON)",
                       json.dumps(reg["lista"], ensure_ascii=False, indent=2).encode("utf-8"),
                       "registro_modelos.json", "application/json")

    proc = get_root_dir() / "data" / "processed"
    st.markdown("#### Conferência dos totais")
    conc = json.loads((proc / "sc_conciliacao_disque100.json").read_text(encoding="utf-8"))
    funil = pd.DataFrame(conc["funil_pericial"])
    rotulos = {"base_bruta": "Denúncias de SC desde 2021", "territorial": "Com município identificado",
               "pericial": "Com indício de crime que pede perícia", "rotulado": "Com grupo vulnerável identificado",
               "criancas_idosos": "De crianças, adolescentes ou idosos"}
    funil = funil[funil["etapa"].isin(rotulos)]
    st.dataframe(pd.DataFrame({"Etapa": funil["etapa"].map(rotulos), "Denúncias no pipeline": funil["denuncias"],
                               "Análise preliminar": funil["denuncias_n2"], "Diferença": funil["diferenca_denuncias"]}),
                 hide_index=True, width="stretch")
    st.caption("O pipeline reproduz, a partir dos arquivos oficiais, a contagem da análise preliminar do projeto. Os balanços do MDHC "
               "disponíveis no projeto (`data/raw/balancos-gerais`) vão até 2019, então para 2021 em diante a conferência "
               "é contra a contagem anterior e contra o total de cada arquivo semestral.")
    with st.expander("Validação da extração contra o balanço do MDHC (2011 a 2019, fora do período do painel)"):
        aud = json.loads((proc / "sc_relatorio_auditoria_dados.json").read_text(encoding="utf-8"))
        mdhc = aud.get("validacao_externa_mdhc", {})
        if mdhc.get("disponivel"):
            st.caption(f"{mdhc['fonte']}. Confirma que a leitura dos microdados reproduz o volume oficial nos anos em "
                       "que o balanço existe.")
            st.dataframe(pd.DataFrame({"Ano": list(mdhc["denuncias_sc_por_ano"]),
                                       "Denúncias em SC (MDHC)": list(mdhc["denuncias_sc_por_ano"].values())}),
                         hide_index=True)

    st.markdown("#### Limitações")
    cen = carregar_cenarios()
    aud = json.loads((proc / "sc_relatorio_auditoria_dados.json").read_text(encoding="utf-8"))
    limites = [
        "**Subnotificação.** Crianças e idosos dependem de terceiros para denunciar; o registro é um piso da violência. "
        "O trabalho não estima o que não chega: usa o que chega para planejar o atendimento.",
        "**Mudanças no registro do Disque 100.** O volume cresceu cerca de 3,6 vezes de 2021 a 2025; parte disso pode "
        "vir de divulgação e de mudanças na forma de registro, que a base não separa do aumento real. A previsão "
        "acompanha o patamar recente, mas não antecipa uma mudança de regra.",
        "**Granularidade municipal.** O município é o da denúncia, não necessariamente o da ocorrência; dentro de um "
        "município grande o tempo até a perícia varia.",
        "**Denúncia não é exame.** A base mede demanda notificada, não laudos realizados.",
    ] + [f"{x}." if not x.endswith(".") else x for x in aud.get("limitacoes_conhecidas", [])[:3]]
    if not cen.get("erro"):
        # a primeira ressalva dos cenários (denúncia não é exame) já está acima
        limites += [x if x.endswith(".") else x + "." for x in cen["metricas"]["ressalvas"][1:]]
    for item in limites:
        st.markdown(f"- {item}")
