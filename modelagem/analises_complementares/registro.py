"""Registro único dos modelos do projeto: o que cada um responde, como foi validado e o selo.

Lê só o que cada pacote já publicou em `data/processed` (nenhum número é digitado aqui) e as métricas das
análises complementares. Selos:

- sustenta a decisão: vence a referência na validação e o resultado entra numa recomendação do painel;
- pouco conclusivo: foi usado ou testado, mas a validação não separa o resultado do acaso ou da referência;
- descartado: testado e trocado por outro, com o motivo registrado;
- referência: a base de comparação dos outros (não é um modelo de decisão).
"""

from __future__ import annotations

import json

import pandas as pd

from ..comparacao_publicos.constantes import DIMENSOES
from ..subnotificacao.constantes import DIFERENCA
from .constantes import ALFA, PROPHET_PUBLICADO


def _n(valor, casas=2):
    """Número no formato brasileiro (vírgula decimal), para as anotações exibidas no painel."""
    return f"{valor:,.{casas}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _ler(processados, nome):
    return json.loads((processados / nome).read_text(encoding="utf-8"))


def _modelo(**campos):
    obrigatorios = {"id", "modelo", "proposta", "etapa", "pergunta", "tipo", "validacao", "metrica", "referencia",
                    "resultado", "selo", "nota_auditoria", "fonte"}
    faltam = obrigatorios - set(campos)
    if faltam:
        raise ValueError(f"Registro incompleto: {faltam}")
    return campos


def montar(processados, series, espacial, associacao):
    p31 = _ler(processados, "sc_previsao_pericial_metricas.json")
    p32 = _ler(processados, "sc_zonas_prioritarias_metricas.json")
    p33 = _ler(processados, "sc_grupo_vulneravel_xgboost_relatorio.json")
    p10 = _ler(processados, "sc_cenarios_metricas.json")
    modelos = []

    # --- #31 e séries propostas
    s = series["total"]
    fase = lambda m: ", ".join(f"{k} {_n(v)}" for k, v in s[m]["por_fase"].items())
    for metodo, selo, nota in (
            ("conjunto", "sustenta a decisão", "Desenho escolhido olhando 2025 e 2026; a confirmação independente exige os meses seguintes a 06/2026."),
            ("nivel_dia_util", "sustenta a decisão", "Componente do conjunto."),
            ("xgboost", "pouco conclusivo", "Sozinho fica atrás do nível por dia útil; só ajuda dentro do conjunto."),
            ("sarima", None, "Ordem fixa (1,1,1)(0,1,1)12 sobre log(1 + y); o histórico curto (36 a 54 meses) não comporta busca de ordem."),
            ("ets", None, "Holt-Winters com tendência amortecida e sazonalidade multiplicativa."),
            ("theta", None, "Theta clássico com dessazonalização multiplicativa.")):
        r = s[metodo]
        if selo is None:
            selo = "sustenta a decisão" if r["vence_nas_tres_fases"] else "pouco conclusivo"
            if selo == "pouco conclusivo":
                nota = (f"Não vence a ingênua em todas as fases (razão por fase: {fase(metodo)}). " + nota)
        modelos.append(_modelo(
            id=f"serie_{metodo}", modelo=r["rotulo"], proposta="#18 (séries temporais)" if metodo in ("sarima", "ets", "theta") else "#31",
            etapa="Previsibilidade", pergunta="Quantas denúncias periciais esperar por região nos próximos 6 meses?",
            tipo="Regressão de série temporal (contagem mensal)",
            validacao="Retroteste em 25 origens móveis, horizonte de 6 meses, 7 regiões; fases A (crescimento), B e C",
            metrica="Razão do MAE ao da ingênua (menor é melhor; 1 = igual)", referencia="Ingênua: mesmo mês do ano anterior",
            resultado={"razao": r["razao"], "mae": r["mae"], "por_fase": r["por_fase"],
                       "origens_em_que_vence": r["origens_em_que_vence"]},
            selo=selo, nota_auditoria=nota, fonte="sc_complementares_metricas.json (séries)"))
    modelos.append(_modelo(
        id="serie_prophet", modelo="Prophet", proposta="N2 (#18)", etapa="Previsibilidade",
        pergunta="Quantas denúncias periciais esperar por região nos próximos 6 meses?",
        tipo="Regressão de série temporal (tendência + sazonalidade)",
        validacao="Benchmark da #31 (mesmo retroteste)", metrica="Razão do MAE ao da ingênua",
        referencia="Ingênua: mesmo mês do ano anterior",
        resultado={"razao": PROPHET_PUBLICADO["razao_mae_ingenua_alvo_principal"]},
        selo="pouco conclusivo", nota_auditoria=f"{PROPHET_PUBLICADO['leitura'][0].upper()}{PROPHET_PUBLICADO['leitura'][1:]}. Número publicado em "
        f"{PROPHET_PUBLICADO['fonte']}; a biblioteca saiu do projeto e não é reexecutada aqui.",
        fonte=PROPHET_PUBLICADO["fonte"]))
    modelos.append(_modelo(
        id="serie_ingenua", modelo="Ingênua sazonal", proposta="#31", etapa="Previsibilidade",
        pergunta="Referência de comparação", tipo="Regra (repete o mesmo mês do ano anterior)",
        validacao="Mesmo retroteste", metrica="MAE", referencia="—", resultado={"mae": s["ingenua"]["mae"]},
        selo="referência", nota_auditoria="É o que se faria sem modelo: planejar com o ano anterior.",
        fonte="sc_complementares_metricas.json (séries)"))

    # --- #32
    m = p32["metricas"]
    modelos.append(_modelo(
        id="zonas_kmeans", modelo="K-Means espacial ponderado pela taxa", proposta="#18 (agrupamento)", etapa="Zonas prioritárias",
        pergunta="Que municípios formam zonas de demanda para as rotas das Unidades Móveis?",
        tipo="Agrupamento não supervisionado", validacao="Silhouette; ARI entre os anos de 2021 a 2025 e em 200 reamostragens",
        metrica="Silhouette e ARI", referencia="Estrutura aleatória (ARI 0) e Kaufman-Rousseeuw para a silhouette",
        resultado={"k": m["k"], "silhouette": m["silhouette"], "ari_min_anos": m["ari_min_anos"],
                   "ari_bootstrap": m["ari_bootstrap"],
                   "correlacao_taxa_entre_anos": m["correlacao_spearman_taxa_municipal_entre_anos"]},
        selo="sustenta a decisão",
        nota_auditoria=(f"As zonas se repetem entre anos (ARI mínimo {_n(m['ari_min_anos'], 2)}), mas a separação é fraca "
                        f"(silhouette {_n(m['silhouette'], 2)}, faixa 0,26 a 0,50) e a taxa de cada município oscila entre anos "
                        f"(Spearman {_n(m['correlacao_spearman_taxa_municipal_entre_anos'], 2)}). Use as zonas, não o ranking municipal."),
        fonte="sc_zonas_prioritarias_metricas.json"))
    modelos.append(_modelo(
        id="zonas_densidade", modelo="DBSCAN ponderado e HDBSCAN", proposta="N2 (#18)", etapa="Zonas prioritárias",
        pergunta="Os mesmos agrupamentos por densidade", tipo="Agrupamento por densidade",
        validacao="Grade de parâmetros comparada ao K-Means com o mesmo número de grupos",
        metrica="Silhouette com todos os municípios e ARI entre anos", referencia="K-Means ponderado",
        resultado=p32["comparacao_metodos"].get("configuracoes", {}), selo="pouco conclusivo",
        nota_auditoria="Com o mesmo número de grupos, nenhuma configuração supera o K-Means; muitos municípios viram ruído. "
                       "Detalhe em sc_zonas_prioritarias_comparacao_metodos.parquet.",
        fonte="sc_zonas_prioritarias_metricas.json"))

    # --- #33
    mod = p33["comparacao_modelos"]["modelos"]
    teste = mod["enriquecido"]["metricas_completas"]
    classes = teste["por_classe"]
    modelos.append(_modelo(
        id="classificacao_xgboost", modelo="XGBoost multiclasse do grupo vulnerável", proposta="N2 (#18)",
        etapa="Vítimas e perfil", pergunta="A que grupo pertencem os registros sem rótulo?",
        tipo="Classificação multiclasse", validacao="Treino até 2024, teste em 2025",
        metrica="F1 por classe e F1 macro", referencia="Modelo base (três variáveis)",
        resultado={"f1_macro": teste["f1_macro"], "f1_macro_base": mod["base"]["metricas_completas"]["f1_macro"],
                   "acuracia": teste["acuracia"], "f1_criancas": classes["CRIANCAS_E_ADOLESCENTES"]["f1"],
                   "f1_idosos": classes["PESSOAS_IDOSAS"]["f1"]},
        selo="sustenta a decisão",
        nota_auditoria=(f"Confiável para o público do projeto (F1 {_n(classes['CRIANCAS_E_ADOLESCENTES']['f1'], 2)} em crianças "
                        f"e {_n(classes['PESSOAS_IDOSAS']['f1'], 2)} em idosos); fraco nos outros grupos (F1 macro "
                        f"{_n(teste['f1_macro'], 2)}). Os registros classificados são estimativas, não rótulos."),
        fonte="sc_grupo_vulneravel_xgboost_relatorio.json"))

    # --- #10
    md = p10["modelo_demanda"]
    val = md["validacao"]
    tempo = next(c for c in md["coeficientes"] if c["termo"] == "minutos_10")
    modelos.append(_modelo(
        id="demanda_binomial_negativa", modelo="Binomial negativa com Bayes empírico", proposta="#18 (Poisson / binomial negativa)",
        etapa="Cenários", pergunta="Quanta demanda cada município terá em 2026?", tipo="Regressão de contagem",
        validacao=val["desenho"], metrica="MAE municipal em 2025", referencia="Participação média de cada município",
        resultado={"mae": val["modelo"]["mae"], "mae_referencia": val["participacao_media"]["mae"],
                   "mae_so_estrutural": val["modelo_so_estrutural"]["mae"], "spearman": val["modelo"]["spearman"]},
        selo="pouco conclusivo",
        nota_auditoria=(f"Empata com a participação histórica (MAE {_n(val['modelo']['mae'], 2)} contra "
                        f"{_n(val['participacao_media']['mae'], 2)}); só com as variáveis erra mais "
                        f"({_n(val['modelo_so_estrutural']['mae'], 2)}). Serve para distribuir a projeção, não para prever melhor."),
        fonte="sc_cenarios_metricas.json"))
    modelos.append(_modelo(
        id="efeito_distancia", modelo="Efeito do tempo de estrada na demanda registrada", proposta="#18 (Poisson / binomial negativa)",
        etapa="Acesso à perícia", pergunta="Municípios mais longes da perícia registram menos denúncias?",
        tipo="Coeficiente da regressão de contagem (associação, não causa)", validacao="IC 95% e teste de Wald",
        metrica="Razão de taxas (IRR) por 10 min", referencia="IRR = 1 (sem efeito)",
        resultado={"irr": tempo["irr"], "ic95": [tempo["irr_ic95_inf"], tempo["irr_ic95_sup"]], "p_valor": tempo["p_valor"]},
        selo="sustenta a decisão" if tempo["p_valor"] < ALFA else "pouco conclusivo",
        nota_auditoria=(f"Cerca de {_n(abs(1 - tempo['irr']) * 100, 1)}% a menos por 10 min, mas o IC 95% vai de "
                        f"{_n(tempo['irr_ic95_inf'], 3)} a {_n(tempo['irr_ic95_sup'], 4)} (p = {_n(tempo['p_valor'], 3)}): "
                        "indício de demanda reprimida pela distância, no limite da significância."),
        fonte="sc_cenarios_metricas.json"))
    modelos.append(_modelo(
        id="localizacao", modelo="Otimização de localização (excesso acima do limiar)", proposta="#18 (p-mediana / cobertura)",
        etapa="Cenários", pergunta="Onde pôr núcleos novos ou paradas das Unidades Móveis?", tipo="Prescritivo",
        validacao="Ótimo conferido por busca exaustiva; estabilidade dos locais entre anos",
        metrica="Casos por ano a mais de 60 min", referencia="Rede atual (30 postos)",
        resultado={"frase": p10["recomendacao"]["frase"], "estabilidade_jaccard_medio": p10.get("estabilidade_jaccard_medio")},
        selo="sustenta a decisão",
        nota_auditoria=(f"Custos de referência (R$ {_n(p10['hipoteses_custo']['custo_nucleo_anual_mi'])} mi/ano por núcleo e "
                        f"R$ {_n(p10['hipoteses_custo']['custo_movel_anual_mi'])} mi/ano por Unidade Móvel) montados com a "
                        "prestação de contas 2022 da Polícia Civil de SC e equipes hipotéticas; a recomendação só muda se a "
                        "Unidade Móvel custar mais de 1,7 vez o núcleo. Editáveis no painel."),
        fonte="sc_cenarios_metricas.json"))
    modelos.append(_modelo(
        id="p_mediana", modelo="p-mediana (tempo médio)", proposta="#18", etapa="Cenários",
        pergunta="Onde pôr núcleos para reduzir o tempo médio?", tipo="Prescritivo", validacao="Comparação com o objetivo de excesso",
        metrica="Casos a mais de 60 min", referencia="Objetivo de excesso acima do limiar", resultado={},
        selo="descartado", nota_auditoria=p10["metodo"]["objetivo"], fonte="sc_cenarios_metricas.json"))

    # --- complementares: espacial e associação
    g = espacial["total"]
    modelos.append(_modelo(
        id="moran_lisa", modelo="Moran global e LISA", proposta="#18 (análise espacial)", etapa="Acesso à perícia",
        pergunta="A taxa de casos se concentra em bolsões vizinhos?", tipo="Autocorrelação espacial",
        validacao=f"Permutação ({espacial['permutacoes']}×), contiguidade rainha da malha do IBGE",
        metrica="I de Moran e pseudo-p; LISA por município com e sem correção FDR", referencia="Distribuição aleatória no espaço",
        resultado={p: {k: v for k, v in espacial[p].items()} for p in ("total", "criancas", "idosos")},
        selo="sustenta a decisão" if g["p_valor"] < ALFA and g["alto_alto_apos_fdr"] > 0 else "pouco conclusivo",
        nota_auditoria=(f"I = {_n(g['moran_i'], 3)} (p = {_n(g['p_valor'], 3)}); {g['alto_alto']} municípios Alto-Alto a 5%, "
                        f"{g['alto_alto_apos_fdr']} depois da correção para múltiplos testes. Em pessoas idosas a concentração "
                        f"é mais clara (I = {_n(espacial['idosos']['moran_i'], 3)}, p = {_n(espacial['idosos']['p_valor'], 3)}), "
                        f"mas também sem bolsão que resista à correção; em crianças, I = {_n(espacial['criancas']['moran_i'], 3)}."),
        fonte="sc_complementares_metricas.json (espacial)"))
    modelos.append(_modelo(
        id="apriori", modelo="Regras de associação (Apriori)", proposta="#18", etapa="Vítimas e perfil",
        pergunta="Que perfis de ocorrência aparecem juntos?", tipo="Descritivo (padrões frequentes)",
        validacao="Suporte, confiança e lift; duas regras conferidas por contagem direta",
        metrica="Lift (1 = independência)", referencia="Independência entre os itens",
        resultado=associacao, selo="pouco conclusivo",
        nota_auditoria=("Descreve perfis (quem agride, onde), mas as regras repetem o que o próprio registro já define "
                        "(ex.: idoso e filho como suspeito) e não mudam onde nem quando alocar."),
        fonte="sc_complementares_metricas.json (associação)"))
    modelos += _comparacao_publicos(processados)
    modelos += _sus_disque100(processados)
    modelos += _subnotificacao(processados)
    return modelos


def _comparacao_publicos(processados):
    """Crianças x idosos nas denúncias (#52): testes de hipóteses por dimensão."""
    s = _ler(processados, "sc_comparacao_publicos_metricas.json")
    todos = [h for h in s["hipoteses"] if h["recorte"] == "Todos os registros" and h["p_holm"] is not None]
    sustentadas = [h for h in todos if h["situacao"] == "Sustentada"]
    maior = max(todos, key=lambda h: h["v_cramer"])
    menor = min(todos, key=lambda h: h["v_cramer"])
    rotulo = lambda h: DIMENSOES[h["dimensao"]].lower()  # noqa: E731
    return [_modelo(
        id="comparacao_publicos", modelo="Qui-quadrado com Holm e V de Cramér (crianças x idosos)", proposta="#52",
        etapa="Vítimas e perfil", pergunta="Em que as denúncias de crianças e de idosos diferem?",
        tipo="Testes de hipóteses (qui-quadrado 2×k por dimensão)",
        validacao=f"Correção de Holm nos {s['totais']['testes_feitos']} testes; categorias raras agregadas para "
                  "valor esperado mínimo de 5",
        metrica="V de Cramér (tamanho do efeito)", referencia="Distribuição igual nos dois públicos",
        resultado={"v_cramer_maximo": maior["v_cramer"], "dimensao_maior_efeito": maior["dimensao"],
                   "hipoteses_sustentadas": len(sustentadas), "hipoteses_testadas": len(todos)},
        # Separa o resultado do acaso (Holm) e entra na página Vítimas e perfil; não define onde nem quando alocar.
        selo="sustenta a decisão" if len(sustentadas) == len(todos) else "pouco conclusivo",
        nota_auditoria=(f"{len(sustentadas)} de {len(todos)} hipóteses de diferença se sustentam depois de Holm. O maior "
                        f"efeito está em {rotulo(maior)} (V = {_n(maior['v_cramer'], 3)}) e o menor, em {rotulo(menor)} "
                        f"(V = {_n(menor['v_cramer'], 3)}): com 65 mil denúncias, o p-valor sozinho não mede a "
                        "relevância. Denúncia não é crime confirmado."),
        fonte="sc_comparacao_publicos_metricas.json")]


def _sus_disque100(processados):
    """SINAN mensal no retroteste pareado da #31 (#53)."""
    s = _ler(processados, "sc_sus_disque100_metricas.json")
    erros = pd.read_parquet(processados / "sc_sus_disque100_erros.parquet")
    principal = f"sinan_mensal_{s['parametros']['atraso_principal_meses']}m"
    media = erros[erros["regiao"].eq("Média simples regional") & erros["janela"].eq("movel")].set_index(
        ["publico", "metodo"])["mae"]
    ics = {p: next(i for i in lista if i["metodo"] == principal and i["referencia"] == "sinan_anual_harmonizado")
           for p, lista in s["intervalos_ganho"].items()}
    positivos = [p for p, i in ics.items() if i["ic95_inferior"] > 0]
    nomes = {"total": "total", "criancas": "crianças", "idosos": "idosos"}
    partes = "; ".join(f"{nomes[p]} {_n(i['ganho_mae'], 3)} (IC {_n(i['ic95_inferior'], 3)} a {_n(i['ic95_superior'], 3)})"
                       for p, i in ics.items())
    return [_modelo(
        id="sinan_mensal_previsao", modelo="SINAN mensal na previsão da #31 (ablação pareada)", proposta="#53",
        etapa="Previsibilidade", pergunta="O SINAN mensal melhora a previsão da demanda pericial?",
        tipo="Variável de série temporal testada em retroteste",
        validacao="Retroteste pareado da #31 (mesmas origens, pesos e parâmetros); IC 95% do ganho por bootstrap "
                  f"em blocos de {s['parametros']['bloco_origens']} origens",
        metrica=f"Ganho de MAE contra o SINAN anual harmonizado (atraso de {s['parametros']['atraso_principal_meses']} meses)",
        referencia="SINAN anual harmonizado (a #31 publicada usa o SINAN anual)",
        resultado={"mae": float(media[("total", principal)]),
                   "mae_referencia": float(media[("total", "sinan_anual_harmonizado")]),
                   "ganho_mae": {p: i["ganho_mae"] for p, i in ics.items()},
                   "ic95_ganho": {p: [i["ic95_inferior"], i["ic95_superior"]] for p, i in ics.items()}},
        # Testado e mantido fora da previsão quando nenhum público tem ganho com intervalo acima de zero.
        selo="pouco conclusivo" if positivos else "descartado",
        nota_auditoria=(f"Ganho de MAE do SINAN mensal sobre o anual harmonizado: {partes}. "
                        + ("Nenhum intervalo fica acima de zero: a variável ficou fora da previsão publicada, que "
                           "mantém o SINAN anual." if not positivos else
                           "Ganho com intervalo acima de zero em " + ", ".join(nomes[p] for p in positivos)
                           + "; a promoção depende de dados históricos de publicação.")),
        fonte="sc_sus_disque100_metricas.json")]


def _efeito_10min(r, sujeito, medida, plural=True):
    """Frase da direção de um efeito por 10 min, só quando o IC 95% exclui 1."""
    if not r["significativo"]:
        return f"{sujeito} não {'variam' if plural else 'varia'} de forma significativa ({medida} {_n(r['estimativa'], 3)}, IC {_ic(r)})"
    direcao = "mais" if r["estimativa"] > 1 else "menos"
    return (f"{sujeito}: cada 10 min a mais até a PCI vem com {_n(abs(r['estimativa'] - 1) * 100, 1)}% {direcao} "
            f"({medida} {_n(r['estimativa'], 3)}, IC {_ic(r)})")


def _ic(r):
    return f"{_n(r['ic95'][0], 3)} a {_n(r['ic95'][1], 3)}"


def _subnotificacao(processados):
    """Indício de subnotificação (SINAN x Disque 100) e o teste por público (#54).

    O pacote `modelagem.subnotificacao` precisa ter rodado antes: sem o JSON o registro falha, em vez de sair
    com dois modelos a menos. Todas as frases saem dos intervalos e p-valores publicados.
    """
    s = _ler(processados, "sc_subnotificacao_metricas.json")
    par, rp = s["parametros_por_publico"], s["resultados_principais"]
    prop, d100, saude = rp["proporcao_sinan"]["minutos_10"], rp["canal_disque100"]["minutos_10"], rp["canal_sinan"]["minutos_10"]
    cri, ido, dif = prop["criancas"], prop["idosos"], prop[DIFERENCA]
    cruz = s["cruzamento_zonas"]
    fisher = {p: cruz[p]["qualquer_indicio"]["p_fisher"] for p in ("criancas", "idosos")}
    associados = [nome for p, nome in (("criancas", "crianças"), ("idosos", "idosos")) if fisher[p] < ALFA]
    zonas = (f"Associação com as zonas de prioridade Alta em {' e '.join(associados)}" if associados
             else "Sem associação com as zonas de prioridade Alta")
    zonas += f" (Fisher p = {_n(fisher['criancas'], 2)} em crianças e {_n(fisher['idosos'], 2)} em idosos)."
    criancas_algum = any(r["criancas"]["significativo"] for r in (prop, d100, saude))
    nota_publicos = []
    for nome, chave in (("Idosos", "idosos"), ("Crianças", "criancas")):
        if chave == "criancas" and not criancas_algum:
            nota_publicos.append(f"Em crianças nenhum dos três efeitos é significativo (OR da proporção "
                                 f"{_n(cri['estimativa'], 3)}, IC {_ic(cri)}).")
            continue
        nota_publicos.append(f"{nome}: " + "; ".join((
            _efeito_10min(d100[chave], "denúncias no Disque 100", "IRR"),
            _efeito_10min(saude[chave], "notificações da Saúde", "IRR"),
            _efeito_10min(prop[chave], "proporção SINAN", "OR", plural=False))) + ".")
    nota_publicos.append(("A diferença entre os públicos se sustenta" if dif["p_valor"] < ALFA
                          else "A diferença entre os públicos não se sustenta")
                         + f" (p da interação {_n(dif['p_valor'], 2)}).")
    return [
        _modelo(
            id="indicio_subnotificacao", modelo="Razão SINAN / Disque 100 com Bayes empírico (beta-binomial)",
            proposta="#54 (banca na #34, item 2)", etapa="Acesso à perícia",
            pergunta="Onde a Saúde e o Disque 100 registram a violência em proporções muito diferentes?",
            tipo="Indicador por município (Bayes empírico)",
            validacao="Probabilidade a posteriori >= 0,90 de a razão ficar abaixo da metade ou acima do dobro da do município típico",
            metrica="Municípios com indício", referencia="Município típico (média do prior)",
            resultado={p: {"municipios_com_indicio": par[p]["municipios_com_indicio"],
                           "por_indicio": par[p]["municipios_por_indicio"],
                           "razao_referencia": par[p]["razao_referencia"]} for p in par},
            # Não há casos reais de subnotificação para validar o indicador contra uma referência: pela regra dos
            # selos (vencer a referência na validação), ele fica sempre como pouco conclusivo.
            selo="pouco conclusivo",
            nota_auditoria=(f"Crianças: {par['criancas']['municipios_com_indicio']} municípios com indício; idosos: "
                            f"{par['idosos']['municipios_com_indicio']}. Os dois canais são piso e contam coisas "
                            "diferentes (residência x local do fato; notificação x denúncia): o indício aponta onde "
                            "olhar, não quantos casos faltam. Não há validação contra casos reais. " + zonas),
            fonte="sc_subnotificacao_metricas.json"),
        _modelo(
            id="subnotificacao_distancia_publico", modelo="Tempo de estrada e telefonia na razão SINAN / Disque 100, por público",
            proposta="#54 (banca na #34, item 3)", etapa="Acesso à perícia",
            pergunta="A distância até a PCI pesa diferente no registro de crianças e de idosos?",
            tipo="Coeficiente de regressão binomial e binomial negativa (associação, não causa)",
            validacao="IC 95% com erro agrupado por município; Wald da interação público x tempo",
            metrica="Odds ratio da proporção SINAN por 10 min", referencia="OR = 1 e efeito igual nos dois públicos",
            resultado={"or_idosos": ido["estimativa"], "ic95_idosos": ido["ic95"], "p_idosos": ido["p_valor"],
                       "or_criancas": cri["estimativa"], "ic95_criancas": cri["ic95"], "p_criancas": cri["p_valor"],
                       "razao_or": dif["estimativa"], "p_interacao": dif["p_valor"]},
            selo="sustenta a decisão" if dif["p_valor"] < ALFA else "pouco conclusivo",
            nota_auditoria=" ".join(nota_publicos),
            fonte="sc_subnotificacao_metricas.json"),
    ]
