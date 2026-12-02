"""Metodologia: o que foi feito em cada fase do CRISP-DM (por fase, não por pessoa)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from streamlit_app import consultas
from streamlit_app.components import narrativa as nv
from streamlit_app.data_loader import carregar_registro_modelos
from streamlit_app.utils.formatters import formatar_numero


def _fases(n_fontes: int, linhas: int, n_modelos: int, sustentam: int, pouco: int):
    return [
        ("1. Entendimento do negócio", "Qual é a decisão a apoiar?",
         ["Pergunta: como alocar melhor a perícia da Polícia Científica de SC para crianças, adolescentes e idosos, "
          "sobretudo nos municípios longe das unidades.",
          "Decisão da banca e do grupo: os 30 postos ficam; a resposta é otimizar o deslocamento com Unidades Móveis "
          "e escalas itinerantes. A decisão final é da direção da Polícia Científica.",
          "Meta: reduzir os casos a mais de 1 hora da perícia e antecipar os picos de demanda.",
          "Separação entre demanda pericial (crime contra a integridade física ou sexual) e demanda da rede de "
          "proteção social, para não contar como perícia o que é assistência."],
         "Páginas 1 e 7"),
        ("2. Entendimento dos dados", "O que os dados medem, e o que não medem?",
         ["Microdados do Disque 100 (MDHC): cada linha é uma combinação de violação, vítima e suspeito, não uma "
          "denúncia; contar linhas multiplica o volume por cerca de 6,5.",
          "Só de 2021 em diante os arquivos trazem o identificador da denúncia: esse é o período do painel.",
          "Três eras de esquema dos arquivos, um semestre (2023/1) sem a coluna de grupo vulnerável.",
          "Fontes de contexto: Censo e estimativas do IBGE, notificações de violência da saúde (DIVE/SC), unidades da "
          "Polícia Científica, rede viária (OSRM), cobertura de celular (Anatel) e antenas (Conexis)."],
         "Páginas 1, 2 e 10"),
        ("3. Preparação dos dados", "Como os dados viraram uma base confiável?",
         [f"Pipeline em camadas (bronze, silver e gold) para **{n_fontes} fontes**, com coleta automática, controle de "
          "versão por hash e portões de qualidade que bloqueiam a carga quando algo não fecha.",
          f"Base comum em DuckDB (`grupo3.duckdb`) com **{formatar_numero(linhas)} linhas** em tabelas documentadas "
          "(dicionário gerado do próprio catálogo).",
          "Triagem penal por taxonomia, contagem de denúncias únicas, tempo de carro de cada município até cada unidade "
          "(OSRM) e entre os municípios.",
          "Conferência do funil contra a contagem da análise preliminar (diferença de 1 denúncia em 68 mil)."],
         "Páginas 8 e 10"),
        ("4. Modelagem", "Que modelos respondem a cada pergunta?",
         ["Previsão mensal por região (nível por dia útil + XGBoost), comparada a SARIMA, ETS, Theta, Prophet e à "
          "previsão ingênua.",
          "Zonas de demanda por K-Means espacial ponderado, comparado a DBSCAN e HDBSCAN; autocorrelação espacial "
          "(Moran e LISA).",
          "Classificação do grupo vulnerável dos registros sem rótulo (XGBoost multiclasse).",
          "Regressão de contagem (binomial negativa) da demanda municipal e otimização de localização de núcleos e "
          "paradas das Unidades Móveis; regras de associação (Apriori) do perfil das ocorrências."],
         "Páginas 2 a 7"),
        ("5. Avaliação", "Os modelos se sustentam?",
         [f"**{n_modelos}** modelos e métodos no mesmo registro: **{sustentam}** sustentam a decisão e **{pouco}** "
          "ficaram pouco conclusivos, com anotação de auditoria.",
          "Validação temporal sem vazamento: retroteste em 25 origens móveis para as séries; treino até 2024 e teste "
          "em 2025 para a classificação e a demanda municipal.",
          "Estabilidade entre anos e em reamostragem para as zonas; ótimo da localização conferido por busca exaustiva.",
          "Limitações registradas: subnotificação, mudanças no registro do Disque 100, granularidade municipal."],
         "Página 8"),
        ("6. Implantação", "Como o resultado chega a quem decide?",
         ["Este painel, que lê só as saídas publicadas dos modelos e a base comum (não treina nada ao abrir).",
          "Reprodução local em poucos comandos (README), com os hashes SHA-256 das saídas.",
          "Calendário de picos e cenários exportáveis em CSV para o planejamento."],
         "Páginas 5, 7 e 10"),
    ]


def render() -> None:
    nv.cabecalho("Metodologia", "O que foi feito em cada fase do CRISP-DM.")
    st.caption("Esta página não depende do público nem do território escolhidos.")
    fontes = consultas.fontes()
    reg = carregar_registro_modelos()
    lista = pd.DataFrame(reg["lista"]) if not reg.get("erro") else pd.DataFrame(columns=["selo"])
    contagem = lista["selo"].value_counts()
    for titulo, pergunta, itens, paginas in _fases(len(fontes), int(fontes["linhas"].sum()), len(lista),
                                                   int(contagem.get("sustenta a decisão", 0)),
                                                   int(contagem.get("pouco conclusivo", 0))):
        with st.container(border=True):
            st.markdown(f"**{titulo}** · {pergunta}")
            st.markdown("\n".join(f"- {i}" for i in itens))
            st.caption(f"No painel: {paginas}.")
