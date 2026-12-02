"""Conclusão textual da #53, gerada das próprias saídas e gravada no JSON de métricas."""

from __future__ import annotations

from ..demanda_pericial.constantes import FIM_RETROTESTE, ORIGENS_AVALIACAO
from ..demanda_pericial.modelo import HORIZONTE
from .avaliacao import ANO_AVALIACAO, ANO_SEGUINTE
from .constantes import ATRASO_PRINCIPAL, ATRASOS, BLOCO_ORIGENS, DEFASAGENS, ROTULOS, ROTULOS_METODO

ROTULOS_JANELA = {"movel": "Retroteste móvel", ANO_AVALIACAO: f"{ANO_AVALIACAO} (origens semestrais)",
                  ANO_SEGUINTE: f"{ANO_SEGUINTE}/1"}


def _n(valor, casas=3, sinal=False):
    """Número no formato brasileiro: vírgula decimal e ponto de milhar."""
    texto = f"{float(valor):{'+' if sinal else ''},.{casas}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def _mes(data):
    return f"{data:%m/%Y}"


def conclusao(resumo, tabelas):
    linhas = ["# SINAN x Disque 100 no tempo (#53)", "",
              f"Anos completos em comum: {', '.join(map(str, resumo['anos_completos_comuns']))}.", "",
              "As duas fontes medem notificações diferentes: fichas de saúde por residência e denúncias periciais "
              "por local da violação. Os volumes não são somáveis nem representam casos vinculados entre fontes.", "",
              "## Correlação e defasagem por região e público", "",
              "Positivo = SINAN em t comparado ao Disque 100 em t+k; negativo = ordem inversa. "
              f"A defasagem abaixo maximiza |Pearson| entre −{abs(min(DEFASAGENS))} e +{max(DEFASAGENS)} após diferença "
              f"de 12 meses. É exploração de {len(DEFASAGENS)} defasagens, sem teste confirmatório de antecedência "
              "ou causalidade. Pearson em nível é mostrado para evidenciar a influência de tendência; todas as "
              "defasagens e o Spearman estão no Parquet.", "",
              "| Público | Região | r nível (k=0) | r diferença 12m (k=0) | k exploratório | r em k | n |",
              "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in resumo["correlacoes"]:
        linhas.append(f"| {ROTULOS[r['publico']]} | {r['regiao']} | {_n(r['pearson_nivel_sem_defasagem'])} | "
                      f"{_n(r['pearson_diferenca12_sem_defasagem'])} | {r['defasagem_exploratoria_meses']:+d} | "
                      f"{_n(r['pearson_diferenca12_na_defasagem'])} | {r['n_pares']} |")
    variam = len({r["defasagem_exploratoria_meses"] for r in resumo["correlacoes"]}) > 1
    linhas += ["", ("Os máximos variam por público e território; " if variam else "Os máximos encontrados coincidem; ")
               + "esta busca não estabelece que uma fonte antecipe "
               "a outra de forma generalizável. O retroteste abaixo avalia separadamente a utilidade preditiva.", "",
               "## Sazonalidade", "",
               "Índice = contagem do mês / média mensal do próprio ano; média entre anos completos com pesos iguais. "
               "1 representa a média anual. Quartis entre anos ficam no Parquet. Janeiro/julho/dezembro são apenas uma "
               "aproximação exploratória de férias, sem calendário oficial por município ou rede de ensino.", "",
               "| Público | Região | Fonte | Mês de maior índice | Índice máximo | Média jan/jul/dez | Demais meses |",
               "| --- | --- | --- | ---: | ---: | ---: | ---: |"]
    saz = tabelas["sazonalidade"]
    for (publico, regiao, fonte), df in saz[saz["publico"].isin(["criancas", "idosos"])].groupby(["publico", "regiao", "fonte"]):
        topo = df.sort_values(["indice", "mes_ano"], ascending=[False, True]).iloc[0]
        linhas.append(f"| {ROTULOS[publico]} | {regiao} | {'SINAN' if fonte == 'notificacoes_sinan' else 'Disque 100'} | "
                      f"{int(topo['mes_ano'])} | {_n(topo['indice'])} | {_n(df.loc[df['jan_jul_dez'], 'indice'].mean())} | "
                      f"{_n(df.loc[~df['jan_jul_dez'], 'indice'].mean())} |")
    sensibilidade = "/".join(str(a) for a in ATRASOS if a != ATRASO_PRINCIPAL)
    linhas += ["", "A comparação descreve padrões de registro. Diferenças entre crianças e idosos não isolam o efeito "
               "da escola, dos serviços de saúde ou das férias, nem demonstram mudança na ocorrência real da violência.", "",
               "## Retroteste pareado", "",
               f"Mesmas origens móveis e horizonte de {HORIZONTE} meses da #31; mesmos pesos 0,5/0,5 e parâmetros do "
               "XGBoost. A variante anual reproduz os nove MAEs publicados da #31 (três públicos × três janelas). "
               f"{ANO_AVALIACAO} usa as origens semestrais {' e '.join(map(_mes, ORIGENS_AVALIACAO))} e "
               f"{ANO_SEGUINTE}/1 usa a origem {_mes(FIM_RETROTESTE)}. "
               "A variante anual harmonizada usa a mesma coleta e os mesmos públicos da mensal. "
               "A mensal acrescenta crescimento, tendência e nível regional a esse controle, isolando a frequência "
               "das revisões da fonte e da composição etária. "
               f"O atraso principal de {ATRASO_PRINCIPAL} meses é hipótese fixada antes do teste, sem garantia de "
               f"disponibilidade histórica; {sensibilidade} meses são sensibilidade, não seleção pelo melhor erro.", "",
               "| Público | Janela | Variante | MAE | Razão à ingênua | Ganho vs sem SINAN | Ganho vs anual publicada | Ganho vs anual harmonizada |",
               "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    erros = tabelas["erros"]
    media = erros[erros["regiao"].eq("Média simples regional")]
    for r in media.itertuples(index=False):
        linhas.append(f"| {ROTULOS[r.publico]} | {ROTULOS_JANELA[r.janela]} | {ROTULOS_METODO[r.metodo]} | {_n(r.mae)} | "
                      f"{_n(r.razao_ingenua)} | {_n(r.ganho_vs_sem_sinan, sinal=True)} | "
                      f"{_n(r.ganho_vs_sinan_anual, sinal=True)} | {_n(r.ganho_vs_anual_harmonizado, sinal=True)} |")
    linhas += ["", "Ganho positivo significa redução do MAE. Métricas por região estão no Parquet; "
               f"as janelas de {ANO_AVALIACAO} e {ANO_SEGUINTE} se sobrepõem ao retroteste móvel e não são três "
               "amostras independentes.", "",
               "## Conclusão sobre a variável mensal", ""]
    principal = f"sinan_mensal_{ATRASO_PRINCIPAL}m"
    ganhos_consistentes = []
    for publico, lista in resumo["intervalos_ganho"].items():
        m = media[media["publico"].eq(publico) & media["janela"].eq("movel")].set_index("metodo")
        ic = next(i for i in lista if i["metodo"] == principal and i["referencia"] == "sinan_anual_harmonizado")
        ganha = m.loc[principal, "mae"] < m.loc["sinan_anual_harmonizado", "mae"]
        if ic["ic95_inferior"] > 0:
            ganhos_consistentes.append(ROTULOS[publico])
        linhas.append(f"- **{ROTULOS[publico]}:** a mensal {'reduziu' if ganha else 'não reduziu'} o MAE em relação à anual harmonizada "
                      f"({_n(m.loc[principal, 'mae'])} contra {_n(m.loc['sinan_anual_harmonizado', 'mae'])}). "
                      f"Ganho {_n(ic['ganho_mae'], sinal=True)}, IC95% [{_n(ic['ic95_inferior'], sinal=True)}; "
                      f"{_n(ic['ic95_superior'], sinal=True)}] por bootstrap em blocos de {BLOCO_ORIGENS} origens. "
                      + ("O intervalo inclui zero: o ganho não é consistente neste teste." if ic['ic95_inferior'] <= 0 <= ic['ic95_superior']
                         else "O intervalo deve ser lido junto das janelas, regiões e hipóteses de disponibilidade."))
    evidencia = ("Não houve ganho consistente no experimento principal. " if not ganhos_consistentes
                 else "Houve ganho retrospectivo com intervalo positivo em " + ", ".join(ganhos_consistentes) + ". ")
    quarentena = "; ".join(f"{ano}: {_n(n, 0)}" for ano, n in resumo["quarentena_sinan_por_ano"].items())
    linhas += ["", evidencia + "A mensal foi testada como variável, mas permanece **fora da previsão publicada**: "
               "as versões históricas e a data efetiva de publicação não estão disponíveis, e o período de avaliação "
               "já foi explorado pela #31. Os resultados acima registram melhora ou perda retrospectiva, não autorizam "
               "uma promoção automática do experimento. O SINAN anual já existente na #31 foi preservado.", "",
               "## Limitações e rastreabilidade", "",
               "- A consulta mensal usa o mês de notificação, não o de ocorrência. O Disque 100 usa cadastro.",
               "- O SINAN considera todas as notificações desses públicos; o alvo Disque 100 tem recorte pericial. "
               "Os tipos SINAN se sobrepõem e não foram somados.",
               "- A anual publicada do alvo total usa crianças 0–11 e idosos; a mensal total usa 0–17 e 60+. "
               "Os testes separados de crianças/adolescentes e idosos eliminam essa diferença de composição.",
               "- A coleta mensal atual pode conter revisões posteriores à base anual já publicada. "
               "A variante anual publicada mantém exatamente a base da #31 para permitir reprodução; "
               "a anual harmonizada controla versão e composição para a comparação com a mensal.",
               "- Zeros só são completados em anos/públicos consultados. Ano SINAN em curso fica fora "
               "da correlação e da sazonalidade; o semestre parcial do Disque 100 é rotulado no arquivo de séries.",
               "- A soma regional de denúncias pode contar a mesma denúncia em mais de uma região e os públicos "
               "podem se sobrepor; não apresentar suas somas como total estadual deduplicado.",
               "- Os atrasos são cenários, não uma reconstrução do que estava disponível em cada origem. "
               "Mesmo a variante anual usa dados retrospectivos.",
               f"- Casos excluídos por município não reconhecido (todos os três grupos): {quarentena}.",
               "- Datas de consulta, versões, parâmetros e hashes estão em sc_sus_disque100_metricas.json.", ""]
    return "\n".join(linhas)
