"""Execução ponta a ponta: demanda projetada, cenários (rede fixa e Unidades Móveis), métricas e gravação."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import demanda as dem
from .constantes import (ANOS, CUSTO_MOVEL_ANUAL_MI, CUSTO_NUCLEO_ANUAL_MI, K_MAXIMO, LIMIAR_PADRAO, LIMIARES,
                         ORIGEM_PADRAO, ORIGENS, PARADAS, PARADAS_PADRAO)
from .contrato import gravar_parquets, gravar_resumo, montar_resumo
from .dados import ler
from .localizacao import novos_nucleos, realocar, rede
from .moveis import escolher_paradas, planejar
from .recomendacao import avaliar, classificar, escolher, frase, tempo_efetivo

COMBINADOS = ((1, 1), (1, 2), (2, 1))


def _nome(tipo, nucleos, moveis, realocadas):
    plural = lambda n, s, p: f"{n} {s if n == 1 else p}"  # noqa: E731
    if tipo == "atual":
        return "Atual (30 unidades fixas)"
    if tipo == "realocacao":
        return f"Realocar {plural(realocadas, 'núcleo', 'núcleos')} (referência)"
    if tipo == "nucleos":
        return f"+{plural(nucleos, 'núcleo', 'núcleos')}"
    if tipo == "moveis":
        return plural(moveis, "Unidade Móvel", "Unidades Móveis")
    return f"+{plural(nucleos, 'núcleo', 'núcleos')} e {plural(moveis, 'Unidade Móvel', 'Unidades Móveis')}"


class Grade:
    """Acumula as linhas de cenários, locais e municípios de uma configuração (partida x limiar)."""

    def __init__(self, d, projecao, beta_minuto, origem, limiar):
        self.d, self.origem, self.limiar, self.beta = d, origem, limiar, beta_minuto
        self.pci = d["tempos"][origem]["pci"]
        self.mun = d["tempos"][origem]["municipios"]
        self.pci_sede = d["tempos"]["sede"]["pci"]
        self.municipios, self.unidades = d["municipios"], d["unidades"]
        self.urgente = projecao["urgentes_projetados"].to_numpy()
        self.agendavel = projecao["agendaveis_projetados"].to_numpy()
        self.total = self.urgente + self.agendavel
        self.alvo = self.municipios["populacao_alvo_2022"].to_numpy()
        self.todas = np.ones(self.pci.shape[1], bool)
        self.atual, self.atribuicao_atual = rede(self.pci, self.mun, self.todas, [])
        self.carga_atual = pd.Series(self.total).groupby(self.atribuicao_atual).sum().reindex(
            range(self.pci.shape[1]), fill_value=0).to_numpy()
        self.resumo, self.locais, self.linhas_mun = [], [], []

    def rotulos(self, ativas, novos):
        return [s for s, a in zip(self.unidades["sigla"], ativas) if a] + [
            f"Núcleo novo em {self.municipios['municipio'].iloc[i]}" for i in novos]

    def adicionar(self, tipo, *, nucleos=0, moveis=0, realocadas=0, paradas=None, ativas=None, novos=(),
                  plano=None, retiradas=()):
        ativas = self.todas if ativas is None else ativas
        fixo, atribuicao = rede(self.pci, self.mun, ativas, list(novos))
        n = len(fixo)
        tempo_ag = plano["tempos"] if plano else fixo
        fracao = plano["fracao_atendida"] if plano else np.zeros(n)
        metricas = avaliar(fixo=fixo, atribuicao=atribuicao, agendavel_tempo=tempo_ag, fracao=fracao,
                           urgente=self.urgente, agendavel=self.agendavel, alvo=self.alvo, limiar=self.limiar,
                           atual=self.atual, beta_minuto=self.beta)
        cid = f"{self.origem}|{self.limiar}|{paradas or '-'}|{tipo}|n{nucleos}|m{moveis}|r{realocadas}"
        nome = _nome(tipo, nucleos, moveis, realocadas)
        rotulos = self.rotulos(ativas, novos)
        locais = []
        destinos = {i for _, i in retiradas}
        for i in novos:
            if i not in destinos:
                locais.append(self._local(cid, "Núcleo novo", i))
        for j, i in retiradas:
            locais.append({**self._local(cid, "Núcleo realocado", i),
                           "unidade_retirada": self.unidades["sigla"].iloc[j],
                           "municipio_retirado": self.unidades["municipio"].iloc[j]})
        espera, utilizacao, usadas = np.nan, np.nan, 0
        if plano:
            planos = pd.DataFrame(plano["planos"])
            for p in plano["planos"]:
                locais.append({**self._local(cid, "Parada de Unidade Móvel", p["parada"]),
                               "unidade_movel": p["unidade_movel"],
                               "base": self.unidades["sigla"].iloc[p["base"]],
                               "base_municipio": self.unidades["municipio"].iloc[p["base"]],
                               "minutos_base": p["minutos_base"], "dias_mes": p["dias_mes"],
                               "espera_media_dias": p["espera_media_dias"], "agendaveis_ano": p["agendaveis_ano"]})
            if len(planos) and planos["agendaveis_ano"].sum():
                espera = float(np.average(planos["espera_media_dias"], weights=planos["agendaveis_ano"]))
            utilizacao = float(planos["utilizacao"].max()) if len(planos) else 0.0
            usadas = plano["unidades_usadas"]
        self.locais.extend(locais)
        self.resumo.append({"cenario_id": cid, "origem": self.origem, "limiar": self.limiar,
                            "paradas_por_unidade": paradas, "tipo": tipo, "cenario": nome,
                            "nucleos_novos": nucleos, "unidades_moveis": moveis, "unidades_realocadas": realocadas,
                            **metricas, "espera_media_dias": espera, "utilizacao_maxima_movel": utilizacao,
                            "unidades_moveis_com_parada": usadas,
                            "locais": "; ".join(
                                f"{l['municipio_retirado']} → {l['municipio']}" if l["papel"] == "Núcleo realocado"
                                else l["municipio"] for l in locais if l["papel"] != "Parada de Unidade Móvel") or None,
                            "paradas": "; ".join(l["municipio"] for l in locais if l["papel"] == "Parada de Unidade Móvel")
                            or None})
        classe = classificar(atual=self.atual, fixo=fixo, agendavel_tempo=tempo_ag, fracao=fracao,
                             carga_unidade=self.carga_atual, atribuicao_atual=self.atribuicao_atual,
                             limiar=self.limiar)
        parada = plano["atribuida"] if plano else np.full(n, -1)
        nomes_parada = np.array([None] + [self.municipios["municipio"].iloc[s] for s in plano["paradas"]] if plano
                                else [None], dtype=object)
        self.linhas_mun.append(pd.DataFrame({
            "cenario_id": cid, "cod_ibge": self.municipios["cod_ibge"], "minutos_atual": self.atual,
            "minutos_rede_fixa": fixo, "ponto_fixo": np.array(rotulos, dtype=object)[atribuicao],
            "minutos_agendavel": tempo_ag, "parada": nomes_parada[parada + 1], "fracao_agendavel_movel": fracao,
            "minutos_efetivo": tempo_efetivo(fixo, tempo_ag, fracao, self.urgente, self.agendavel),
            "fora_rede_fixa": fixo > self.limiar, "classe": classe}))
        return fixo

    def _local(self, cid, papel, i):
        m = self.municipios.iloc[i]
        return {"cenario_id": cid, "papel": papel, "cod_ibge": m["cod_ibge"], "municipio": m["municipio"],
                "regiao": m["regiao"], "lat": float(m["sede_lat"]), "lon": float(m["sede_lon"]),
                "cobertura": m["cobertura"], "moradores_4g5g_pct": float(m["moradores_4g5g_pct"])}

    def rodar(self):
        self.adicionar("atual")
        nucleos = novos_nucleos(self.atual, self.mun, self.total, self.limiar, K_MAXIMO)
        for k, novos in enumerate(nucleos, 1):
            self.adicionar("nucleos", nucleos=k, novos=novos)
        nucleos_regionais = [j for j, t in enumerate(self.unidades["tipo"]) if t == "Núcleo Regional"]
        for k, pares in enumerate(realocar(self.pci, self.mun, self.total, self.limiar, nucleos_regionais,
                                           K_MAXIMO), 1):
            ativas = self.todas.copy()
            ativas[[j for j, _ in pares]] = False
            self.adicionar("realocacao", realocadas=k, ativas=ativas, novos=[i for _, i in pares], retiradas=pares)
        for paradas in PARADAS:
            for u in range(1, K_MAXIMO + 1):
                plano = planejar(self.atual, self.mun, self.pci_sede, self.agendavel, self.limiar, u, paradas)
                self.adicionar("moveis", moveis=u, paradas=paradas, plano=plano)
            for k, u in COMBINADOS:
                fixo, _ = rede(self.pci, self.mun, self.todas, nucleos[k - 1])
                plano = planejar(fixo, self.mun, self.pci_sede, self.agendavel, self.limiar, u, paradas)
                self.adicionar("combinado", nucleos=k, moveis=u, paradas=paradas, novos=nucleos[k - 1], plano=plano)
        return nucleos


def _estabilidade(d, municipal, nucleos_ref, paradas_ref):
    """Refaz a escolha da configuração padrão com a demanda de cada ano: os locais se repetem?"""
    pci, mun = d["tempos"][ORIGEM_PADRAO]["pci"], d["tempos"][ORIGEM_PADRAO]["municipios"]
    atual, _ = rede(pci, mun, np.ones(pci.shape[1], bool), [])
    painel = d["painel"]
    proporcao = municipal["proporcao_urgente"].to_numpy()
    nomes = d["municipios"]["municipio"].to_numpy()
    linhas = []
    for ano in ANOS:
        casos = painel[painel["ano"].eq(ano)].set_index("cod_ibge")["casos"].reindex(d["codigos"]).to_numpy(float)
        escolhas = novos_nucleos(atual, mun, casos, LIMIAR_PADRAO, K_MAXIMO)
        paradas, _, _ = escolher_paradas(atual, mun, casos * (1 - proporcao), LIMIAR_PADRAO, 1, PARADAS_PADRAO,
                                         d["tempos"]["sede"]["pci"])
        for k, novos in enumerate(escolhas, 1):
            ref = set(nucleos_ref[k - 1])
            linhas.append({"ano": int(ano), "item": f"+{k} núcleo(s)", "locais": "; ".join(nomes[novos]),
                           "jaccard_referencia": len(ref & set(novos)) / len(ref | set(novos))})
        ref = set(paradas_ref)
        linhas.append({"ano": int(ano), "item": f"1 Unidade Móvel ({PARADAS_PADRAO} paradas)",
                       "locais": "; ".join(nomes[paradas]),
                       "jaccard_referencia": len(ref & set(paradas)) / len(ref | set(paradas)) if ref | set(paradas)
                       else 1.0})
    return pd.DataFrame(linhas)


def executar(banco, destino):
    d = ler(banco, destino)
    minutos = d["tempos"][ORIGEM_PADRAO]["pci"].min(1)
    painel = dem.montar_painel(d["municipios"], d["painel"], minutos)
    validacao = dem.validar(painel)
    modelo, projecao = dem.projetar(d["municipios"], painel, d["volume_referencia"])
    coef = dem.coeficientes(modelo)
    beta_minuto = float(coef.set_index("termo").loc["minutos_10", "coeficiente"]) / 10

    resumos, locais, municipais = [], [], []
    referencia = carga_padrao = None
    for origem in ORIGENS:
        for limiar in LIMIARES:
            grade = Grade(d, projecao, beta_minuto, origem, limiar)
            nucleos = grade.rodar()
            if origem == ORIGEM_PADRAO and limiar == LIMIAR_PADRAO:
                referencia, carga_padrao = nucleos, grade.carga_atual
            resumos.extend(grade.resumo)
            locais.extend(grade.locais)
            municipais.extend(grade.linhas_mun)
    resumo = pd.DataFrame(resumos)
    locais = pd.DataFrame(locais)
    municipios = pd.concat(municipais, ignore_index=True)

    # Recomendação por configuração, com os custos de referência (o painel refaz com os custos do usuário).
    resumo["custo_anual_mi"] = np.nan
    resumo["casos_retirados_ano"] = np.nan
    resumo["casos_retirados_por_mi"] = np.nan
    resumo["recomendado"] = False
    frases = {}
    for (origem, limiar), cfg in resumo.groupby(["origem", "limiar"]):
        for paradas in PARADAS:
            parte = cfg[cfg["paradas_por_unidade"].isna() | cfg["paradas_por_unidade"].eq(paradas)]
            escolhido, avaliados = escolher(parte, CUSTO_NUCLEO_ANUAL_MI, CUSTO_MOVEL_ANUAL_MI)
            resumo.loc[avaliados.index, ["custo_anual_mi", "casos_retirados_ano", "casos_retirados_por_mi"]] = \
                avaliados[["custo_anual_mi", "casos_retirados_ano", "casos_retirados_por_mi"]]
            if paradas == PARADAS_PADRAO:
                resumo.loc[escolhido.name, "recomendado"] = True
                base = parte[parte["tipo"].eq("atual")].iloc[0]
                fixos = parte[parte["tipo"].eq("nucleos")]
                melhor_urgente = fixos.loc[fixos["urgentes_fora_ano"].idxmin()] if len(fixos) else None
                frases[f"{origem}|{limiar}"] = frase(escolhido, base, melhor_urgente, limiar)
    padrao = resumo[resumo["origem"].eq(ORIGEM_PADRAO) & resumo["limiar"].eq(LIMIAR_PADRAO)]
    movel_ref = locais[locais["cenario_id"].eq(
        f"{ORIGEM_PADRAO}|{LIMIAR_PADRAO}|{PARADAS_PADRAO}|moveis|n0|m1|r0")]["cod_ibge"]
    codigos = list(d["codigos"])
    estabilidade = _estabilidade(d, projecao, referencia, [codigos.index(c) for c in movel_ref])

    if not municipios.groupby("cenario_id").size().eq(295).all():
        raise ValueError("Cada cenário deve ter os 295 municípios")
    serie = resumo[resumo["tipo"].eq("nucleos")].sort_values("nucleos_novos").groupby(["origem", "limiar"])[
        "casos_fora_ano"]
    if not serie.apply(lambda s: s.is_monotonic_decreasing).all():
        raise ValueError("Acrescentar núcleos não pode aumentar o vazio")

    demanda = projecao.merge(d["municipios"][["cod_ibge", "populacao_alvo_2022", "populacao_criancas_adolescentes",
                                              "populacao_idosos", "moradores_4g5g_pct", "cobertura", "zona",
                                              "zona_nome", "prioridade_zona", "municipio_foco", "sede_lat",
                                              "sede_lon"]], on="cod_ibge", validate="one_to_one")
    unidades = d["unidades"].assign(carga_atual_ano=carga_padrao)
    saidas = {"resumo": resumo, "locais": locais, "municipios": municipios, "demanda": demanda,
              "estabilidade": estabilidade, "unidades": unidades, "coeficientes": coef}
    hashes = gravar_parquets(saidas, destino)
    recomendado = resumo[resumo["recomendado"] & resumo["origem"].eq(ORIGEM_PADRAO)
                         & resumo["limiar"].eq(LIMIAR_PADRAO)].iloc[0]
    resumo_json = montar_resumo(
        fontes=d["fontes"], validacao=validacao, coeficientes=json.loads(coef.to_json(orient="records")),
        alpha=float(modelo.params["alpha"]), frases=frases, recomendado=recomendado,
        tabela_padrao=json.loads(padrao[padrao["paradas_por_unidade"].isna()
                                        | padrao["paradas_por_unidade"].eq(PARADAS_PADRAO)][
            ["cenario", "casos_fora_ano", "urgentes_fora_ano", "minutos_medio_caso", "municipios_sem_atendimento",
             "custo_anual_mi", "casos_retirados_ano", "recomendado"]].to_json(orient="records", force_ascii=False)),
        estabilidade=json.loads(estabilidade.groupby("item")["jaccard_referencia"].mean().to_json(force_ascii=False)),
        total_projetado=float(projecao["casos_projetados"].sum()), hashes=hashes)
    gravar_resumo(resumo_json, destino)
    print(frases[f"{ORIGEM_PADRAO}|{LIMIAR_PADRAO}"])
    print(padrao[padrao["paradas_por_unidade"].isna() | padrao["paradas_por_unidade"].eq(PARADAS_PADRAO)][
        ["cenario", "casos_fora_ano", "urgentes_fora_ano", "minutos_medio_caso", "municipios_sem_atendimento",
         "custo_anual_mi", "locais"]].round(1).to_string(index=False))
    return resumo_json
