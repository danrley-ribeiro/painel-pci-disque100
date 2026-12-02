# Apresentação e demo da N3 (#37, #51)

A apresentação mostra o painel funcionando. Tem 19 slides em quatro partes, uma por pessoa, e cerca de 20 minutos,
contando as demos. Cada parte abre com um slide de divisão, passa pelos seus resultados e termina com a demo ao vivo
das suas páginas. O deck em PPTX e PDF, o roteiro com a fala de cada slide, os clipes da demo e as imagens ficam na
pasta `Grupo03_Apresentacao_Final` do Drive do grupo.

## Partes

| Parte | Slides | Conteúdo | Demo ao vivo (páginas do painel) |
| :--- | :--- | :--- | :--- |
| Abertura | 1 | Painel de perícia para crianças e idosos | — |
| 1. O painel | 2 a 5 | O que ele entrega (onde, quando e com que meio), como funciona, visão geral | Visão geral: troca o público na barra lateral |
| 2. Onde atender | 6 a 9 | Acesso à perícia, zonas prioritárias, ficha municipal | Acesso (camada 4G/5G e ficha de Santa Terezinha), Zonas (bolsões) |
| 3. Quando e com que meio | 10 a 13 | Previsibilidade, previsão e calendário, cenários | Previsibilidade, Previsão (troca a região), Cenários (custo da Unidade Móvel a R$ 3,5 mi muda a recomendação) |
| 4. Como foi feito | 14 a 18 | Modelos e validação, custos de referência, CRISP-DM, limites e próximos passos | Modelos (filtro dos indicativos), Metodologia |
| Encerramento | 19 | Muito obrigado e dúvidas | — |

## Antes de apresentar

- Abrir o painel (`streamlit run streamlit_app/app.py`) na Visão geral, com Santa Catarina, todos os municípios e o
  público "crianças, adolescentes e idosos".
- Se o painel não abrir, cada slide indica no canto o clipe da demo (até 30 s, sem áudio, com legendas). O vídeo
  completo junta todas as páginas em cerca de 3 minutos.

## Perguntas prováveis

| Pergunta | Resposta curta | Slide |
| :--- | :--- | :---: |
| Por que Unidades Móveis e não núcleos? | Tiram mais casos a mais de 1 h por menos custo; os urgentes só caem com posto fixo | 13 |
| Os custos são reais? | São ordem de grandeza a partir da prestação de contas da Polícia Civil, editáveis no painel; a recomendação só muda acima de 1,7× o custo do núcleo | 16 |
| A previsão é confiável? | Erra cerca de 7% ao mês, contra 15% de repetir o ano anterior; a faixa de 80% mostra a incerteza | 11 |
| Por que há modelos "indicativos"? | Foram testados e não venceram a referência; ficam visíveis, com anotação, para auditoria | 15 |
| E quem não denuncia? | O registro depende de alguém denunciar, então é um piso; o painel planeja o atendimento do que chega | 18 |
