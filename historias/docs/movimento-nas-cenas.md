# Movimento nas cenas: o que falta para chegar às referências

Oct 24, 2026 · @Juliano

## Diagnóstico

As cenas da pasta `validacao` ficam paradas porque a esteira gera **uma imagem por cena** e só a câmera se move (zoom e pan do Ken Burns). As referências passam uma imagem equivalente por um **segundo modelo, de image-to-video**, que devolve um clipe de 5–8 s em que os personagens piscam, viram a cabeça, gesticulam e andam.

A migração para 3D (Mudança 1) foi feita e está correta; o que falta é a Mudança 2, o movimento. Não é um modelo de imagem melhor: é uma etapa a mais. A esteira já está preparada para ela, porque a imagem de cada cena vira o primeiro quadro do clipe, o que preserva o rosto fixo das referências de personagem.

## Nossas cenas vs. referências

|  | Nossas cenas (hoje) | Referências |
| --- | --- | --- |
| O que o modelo gera | 1 imagem por cena | 1 clipe de vídeo por cena (5–8 s) |
| O que se move | Só a câmera (zoom/pan sobre a imagem) | Os personagens: piscam, viram a cabeça, gesticulam, andam; roupa e cabelo reagem |
| Modelo | Gemini image (Nano Banana) | Image-to-video (Veo 3.1, Kling, Hailuo, Seedance…) partindo de uma imagem igual à nossa |
| Custo por história (3 partes) | \~US$ 0,81 | \~US$ 4 a 10, conforme o modelo e quantas cenas animar |

Preços de referência (ago/2026, 720p): Veo 3.1 Lite US$ 0,05/s, Veo 3.1 Fast US$ 0,10/s, LTX-2.3 Fast US$ 0,06/s, Seedance Mini \~US$ 0,022/s. Fonte: [invideo, AI Video Model Pricing](https://invideo.io/blog/ai-video-model-pricing/).

## Três caminhos para fechar a lacuna

| Caminho | Como | O que entrega | Custo por história | Esforço |
| --- | --- | --- | --- | --- |
| A. Image-to-video por API | Veo 3.1 Lite na mesma API do Gemini onde já há faturamento ativo (mesma chave, mesma conta). Clipe mudo de 8 s, 9:16; a narração é nossa. Seedance Mini via fal.ai sai pela metade, mas é outra conta | Movimento real de personagem, qualidade das referências | Híbrido (hook + virada + cliffhanger, 3 clipes/parte): \~US$ 3,60. Tudo animado: \~US$ 10,50 | Baixo: uma etapa nova na esteira |
| B. Micro-movimento grátis, local | LivePortrait (open-source) anima o rosto da imagem parada: piscar, respirar, virar a cabeça. Parallax 2.5D (mapa de profundidade + camadas) dá câmera andando pela cena. Roda no Kaggle ou na máquina do dono | Cena “viva”, sem gesto nem ação de corpo | US$ 0 | Médio: horas de setup, GPU ajuda |
| C. Wan 2.2 image-to-video no Kaggle | Modelo open-source de vídeo, \~30 h de GPU gratuita por semana | Movimento real, como A | US$ 0 | Alto: setup pesado, minutos por clipe |

A é o que as referências fazem. B complementa A nas cenas não animadas. C é A sem a conta, pago em tempo.

## Recomendação: caminho A híbrido

Começar pelo caminho A no modo híbrido, pagando com os US$ 300 de crédito da conta nova do GCP (cobrem \~80 histórias). Depois do crédito, 1 história por dia custa \~US$ 110/mês.

Motivos:

- É o mesmo ecossistema que já funciona (chave, faturamento, SDK).
- O custo é previsível e cabe nas convenções da esteira: imprime o custo, pede confirmação, nunca refaz clipe existente.
- O híbrido coloca o movimento onde a retenção se decide: os 3 primeiros segundos (hook) e a virada.
- O caminho B fica como complemento barato para as cenas que não forem animadas.

O que muda na esteira:

1. Etapa nova `animar_cenas.py`, entre imagens e montagem: para cada cena marcada, envia a imagem + um prompt de movimento derivado do `bloco` (o mesmo campo que hoje escolhe o Ken Burns) e salva `clipes/parte_N/cena_XX.mp4` mudo.
2. `montar_video.py` usa o clipe quando existe e o Ken Burns quando não existe. Tudo que já está feito continua funcionando.
3. Como a narração é em primeira pessoa, os personagens não precisam falar: sem lip-sync e sem áudio nativo, que é a parte mais cara e mais frágil dos modelos de vídeo.

## Decisões pendentes

Para escrever o handoff de `animar_cenas.py` faltam três respostas do dono:

- [ ] Teto mensal aceito para a V2 depois que o crédito do GCP acabar (referência: híbrido \~US$ 110/mês com 1 história/dia). *Com o custo medido (abaixo), o híbrido sai \~US$ 8–9 por história: \~US$ 250/mês com 1 história/dia.*
- [x] Quais cenas animar primeiro: só hook + virada + cliffhanger, ou tudo. *Decidido em 2026-10-24: caminho A, híbrido, autorizado pelo dono.*
- [ ] Habilitar o conector do Google Drive na conversa (ou anexar um vídeo de referência e uma cena nossa), para comparar lado a lado e confirmar se as referências têm fala com boca sincronizada. Se tiverem, o modelo é Veo 3 com áudio nativo e a conta muda.

## Resultado do caminho A (2026-10-24)

Implementado em `src/animar_cenas.py` (PR #6) e aplicado em "O Golpe da Fazenda do Meu Pai" (narração, frutas 3D).
Resultado aprovado pelo dono ("excelente resultado"). Vídeo no Drive:
`Novelinhas/validacao/2026-10-24-o-golpe-da-fazenda-do-meu-pai-ANIMADO/`.

O que mudou em relação ao plano acima:

| Plano | O que aconteceu |
| --- | --- |
| Veo 3.1 Lite na API do Gemini, US$ 0,05/s, clipe de 8 s mudo | O Veo saiu da Gemini API (previews desligados em 2026-10-22). A mesma chave só lista o `gemini-omni-1.1-flash`, o substituto oficial |
| \~US$ 0,40 por clipe | Medido: clipe sempre de \~10 s (não há parâmetro de duração), 720p 9:16, 57.920 tokens de vídeo = **\~US$ 1,02 por clipe**, \~40 s por chamada. Vem com áudio, que a montagem descarta |
| Híbrido \~US$ 3,60 por história | Híbrido \~US$ 8–9 por história (8–9 clipes); tudo animado \~US$ 25 |
| Animar hook + virada + cliffhanger | Igual, mas a virada só se tiver personagem: no close de um objeto (a promissória) o modelo inventou uma pessoa com rosto humano |
| — | O modelo "humanizou" o Abacaxi no hook da Parte 3 (rosto humano com coroa de abacaxi). Corrigido com a regra `frutas` da bíblia ("a cabeça é a fruta, sem humanos"); refeito, ficou certo |

Na fazenda: 10 clipes gerados (\~US$ 10,19), 2 descartados, 8 usados (Parte 1: hook e cena final; Partes 2 e 3:
hook, virada e cena final). Cada clipe, com prompt e custo real, está em `clipes/clipes.json` da história.

Como a montagem usa o clipe: a cena animada vira uma tomada só, que toca o clipe sem o som dele a partir do ponto em
que a cena começa; o cliffhanger e a cartela final continuam o mesmo clipe; se a cena dura mais que 10 s, o último
quadro fica segurado sob um zoom lento. Cenas sem clipe continuam com Ken Burns.

Alternativas mais baratas pesquisadas (Wan i2v-flash, Seedance, lip-sync com InfiniteTalk): `alternativas-de-video.md`.
