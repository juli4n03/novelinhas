# Histórico da esteira

O que mudou, por quê e quanto custou. Mais novo primeiro. Datas em horário de Brasília.
Decisões vigentes e armadilhas ficam no `CLAUDE.md`; comandos no `README.md`.

## 2026-11-22 — Modo flow, etapa 3: montagem dos clipes (branch `flow-etapa3-montagem`)

- `src/montar_flow.py` (novo; o `montar_video.py` não mudou, só empresta funções): lê `flow/tomadas.json` e
  `flow/clipes/p{parte}_t{NN}.mp4` na ordem; `--clipe P:T=arquivo` aceita um .mp4 com outro nome.
- Corta o silêncio antes da 1ª fala e depois da última de cada clipe (`silencedetect` do ffmpeg), deixando as margens
  de `flow:` no `config.yaml` (`margem_inicio_s` 0,15, `margem_fim_s` 0,30, `limiar_silencio_db` -35,
  `silencio_min_s` 0,25). Pausa no meio da tomada não é cortada.
- Áudio do clipe (voz e ambiente do Flow) mantido; trilha por clima do bloco da cena com ducking, impacto na cartela
  final, -14 LUFS com limitador (os mesmos valores do preset da bíblia).
- `cartela_antes` vira tela de passagem de tempo (`dur_cartela_s` 1,5): o 1º quadro da tomada seguinte escurecido e
  desfocado, com o texto no centro. Cartela final: último quadro em preto e branco + "CONTINUA..." ou "FIM".
- Saída `video/parte_N.mp4` em 1080x1920 (o Flow entrega 720x1280) e os textos do post; não sobrescreve sem
  `--sobrescrever`. Tomada faltando: AVISO com a lista e a parte não é montada. `--dry-run` só analisa o áudio dos
  clipes e lista tomadas, cortes, cartelas e durações.
- Testes sem rede em `src/test_montar_flow.py` (13): leitura do silencedetect, corte, ordem, cartela, tomada faltando,
  dry-run e não sobrescrever, com clipes falsos do ffmpeg (cor + tom com silêncio no começo e no fim).
- Ainda sem legendas no modo flow (não há tempo por palavra). Gasto: US$ 0, nenhum crédito do Flow.
- Plano (`plano_flow.py`): fala que não cabe no maior clipe vira pedaços seguidos, quebrados entre frases, cada um
  numa tomada (pedido do dono para o aparte de abertura da Nem Um Pingo: 30 palavras → 8 + 8 + 4 s; 2 tomadas não
  cabem a 2,3 palavras/s). O roteiro não muda; o pedaço aparece como "pedaço 1/3" no ROTEIRO_FLOW.md.
- Primeiro teste com clipes reais (Parte 1 da Nem Um Pingo, 19 tomadas): o ambiente do Flow fica entre -35 e -30 dB
  e o corte não pegava (138,9 s). Limiar padrão passou a -30 dB, ruído de até 0,35 s colado na ponta do clipe não
  conta como fala e silêncios separados por estalo de < 0,15 s se juntam: a parte foi para 119,7 s.
- A mistura final travou o ffmpeg 9 (0% de CPU por 2h30) com vídeo e áudio no mesmo comando; agora são duas
  passadas (áudio com trilha e loudness → arquivo; vídeo com cartelas + esse áudio): Parte 1 em 63 s, 1080x1920,
  -14,7 LUFS. Saída em `video_flow/` (o `video/` guarda a montagem zoom/pan).

## 2026-11-21 — Modo flow: vídeo gerado à mão no Google Flow (branches `flow-etapa1-biblia`, `flow-etapa2-plano`)

Decisão do dono depois de 3 testes no Flow (Omni 1.2 Flash, 720p, 9:16): fala em pt-BR exata, voz natural e igual
entre clipes, sem música, boca certa numa cena com dois personagens (modo Elementos, uma referência por personagem),
gesto pedido. Custo: 3 créditos por segundo (12 em 4 s, 24 em 8 s); a assinatura dá 1.000 créditos por mês. Não há
API do Flow (o plano AI Pro não cobre a API; serviços de terceiros automatizam o site e arriscam a conta): o dono gera
à mão e a esteira faz o resto. Gasto da esteira: US$ 0.

- Etapa 1: bíblia com "Formato Flow" (tomada de 4 ou 8 s, até 2 falas e 2 personagens; contraplano vira plano com os
  dois; aparte sozinho; cartela abre tomada nova) e as seções lidas pelo código ("Flow: quem é quem", "Flow: vozes",
  "Flow: molde do prompt"); `modo_animacao: flow` e bloco `flow:` no `config.yaml`; o `run.py` recusa o modo por ora.
- Etapa 2: `src/plano_flow.py` lê o `roteiro.json` (diálogo) e grava `flow/ROTEIRO_FLOW.md` (prompt pronto por
  tomada, referências, nome do arquivo e créditos), `flow/tomadas.json`, `flow/referencias/` e `flow/clipes/`.
  No roteiro de exemplo (`--dry-run`, 2 x 18 falas): 28 tomadas, 648 créditos sem refação. Testes:
  `src/test_plano_flow.py`.
- Próximas etapas: montagem dos clipes do Flow, conferência automática (transcrição e quadros), `run.py` no modo flow.

## 2026-11-08 — Ironia dramática no roteiro e modo lipsync (branch `ironia-e-lipsync`)

- **Testes isolados de vídeo** (branches `teste-modelos-video` e `teste-lipsync`, não mescladas; resultados no Drive
  em `testes_modelos_video/` e `testes_lipsync/`): 4 modelos com áudio nativo e 2 rotas de lip-sync. Escolhida a
  **rota G**: InfiniteTalk 480p na WaveSpeed (US$ 0,03/s, mínimo 3 s), ~US$ 6 por história em clipes (~US$ 7 com
  imagens).
- **Bíblia antiga versionada** na tag `biblia-misterio-v1` (main 091e54e). Motor novo: **ironia dramática** — o público
  sabe o segredo nos primeiros ~10 s por um aparte; escada de 3 humilhações; fala-cova; sem revide; gatilho anunciado;
  aparte falado fecha a Parte 1; a Parte 2 paga cada vilão com a própria fala. **2 partes de 75–100 s**, 20–28 falas por
  parte (4–15 palavras), ≤ 4 personagens falando, ≤ 1 valor em dinheiro. Tipos de fala em cena / contraplano / aparte
  (~60% em cena, configurável). Exemplo de ritmo novo na bíblia (Chuchu dona do restaurante).
- Código, um commit por passo: limites e constantes; esqueleto novo (segredo do público, escada, fala-cova, gatilho,
  pagamentos) e texto com linhas tipadas; revisão com checklist e avisos de texto; `tipo`/`reage` no JSON (esquema
  aceito pelo Gemini Flash); `config.yaml` (`modo_animacao`, teto, alvo); aviso de falante sem voz fixa;
  `lipsync_cenas.py` (grupos, cache por hash, estimativa, polling com tempo-limite e tentativas, fallback);
  montagem usando os clipes; `relatorio_custos.py`; `run.py` com estimativa única contra o teto.
- Corrigidos de passagem na montagem: `--dry-run` quebrado desde o plano a plano e grafo de áudio sem trilha.
- Validação: 2 roteiros novos só em texto (sogra/frutas e herança/frutas) em `roteiros_teste/` para o dono revisar
  antes de qualquer render. Gasto da fase: US$ 0 (os pilotos pagos esperam o aval do dono).

## 2026-10-26 (noite) — A/B do modelo de escrita: Gemini Pro × Claude Opus 5.5

- **Motor Claude no roteiro em etapas**: `--modelo-escrita claude-opus-5-5` roda esqueleto, texto e revisão no
  Claude Code sem interface (`claude -p`, esforço `high`) com o login da assinatura Claude Max do dono — sem custo de
  API, gasta a cota do Max. Pasta vazia, sem ferramentas, sem CLAUDE.md (`CLAUDE_CODE_DISABLE_CLAUDE_MDS`; o `--bare`
  ignora o CLAUDE.md, mas só aceita chave de API) e sem `ANTHROPIC_API_KEY` no ambiente. Esqueleto por `--json-schema`
  (o esquema perde o `propertyOrdering` do Gemini). A conversão continua no Gemini Flash.
- **A/B**: os 3 arquétipos em diálogo/frutas, cada um com `gemini-pro-latest` e `claude-opus-5-5`, mesmo prompt,
  bíblia, histórico e conversão; todos os 6 sem erro. Opus: 10–14 min por história (Gemini: 3–4 min), 210 mil tokens
  de saída nas 3 (US$ 5,25 em preço de API, ~US$ 1,75 por história; na assinatura, sem cobrança).
- Comparação cega (A/B sorteado por história, ordem variada) no Drive: `roteiros_teste/2026-10-26-ab-modelo-de-escrita.md`;
  chave, avisos e palavras em `…-CHAVE.md`; os 6 roteiros completos com logs em `roteiros_teste/2026-10-26-ab-modelo-de-escrita/`.
- **Resultado: Opus 5.5 venceu as 3** (Claude Fable 5.1 às cegas, confiança alta nas 3: viradas plantadas e pagas,
  vilã com motivo, natureza da fruta como prova; o Gemini teve furos de lógica, justiça por acaso e 13–15 falas por
  parte). Dono aprovou: **Opus 5.5 vira o padrão de escrita**, com reserva automática no Gemini.
- **Correções da avaliação** (valiam para os dois modelos), na bíblia e nos prompts de texto/revisão/conversão: emoção
  só de voz (sem gesto); cartela só tempo ou lugar, nunca duas seguidas; 1ª linha de cada parte é fala; Parte 1 sem
  rebobinar ("UMA HORA ANTES" — o próprio exemplo de ritmo em diálogo fazia isso e foi reescrito); no máximo 2 valores
  em dinheiro; característica da fruta sentida, não explicada; confissão com resistência; criança só mencionada (o
  Segredo do Opus pôs "baby" em 10 imagens). Avisos novos no código para as 5 primeiras (nos 6 roteiros do A/B pegaram
  o que o Fable apontou).
- **Histórias anteriores apagadas** a pedido do dono (Mac `output/`, Drive `historias/` e `validacao/`; lixeira do Drive
  por 30 dias): Dona Pimenta (nunca postada), Falso Fogo da Biquinho e Leite do Chuchu. Ficam `roteiros_teste/`,
  `validacao/vozes_amostras/` e `validacao/teste_lipsync/`. Recomeço com o roteiro do Opus 5.5.
- **Primeiro roteiro com as regras novas**: "O Chuchuzeiro do Meu Pai" (herança, diálogo, frutas), escrita no Opus 5.5
  (~81 mil tokens de saída, US$ 2,02 se fosse API; ~15 min), conversão no `gemini-3.8-flash`. 21 / 21 / 22 falas,
  149 / 150 / 150 palavras; nenhum aviso de escrita (cartela, rebobinar, emoção, dinheiro: 2 valores); 2 avisos de
  imagem (prompt cita o marido sem a ficha). Drive: `historias/2026-10-26-o-chuchuzeiro-do-meu-pai/`.
- **Vídeo do Chuchuzeiro** (2026-10-27, dono aprovou o roteiro): correções em `correcoes` ("maninho"; marido nas
  P3-3/20; prompts das imagens). Voz Gemini TTS: a cota do dia acabou no começo da Parte 2 (retomada às 04:13 pelo
  cache); depois o servidor derrubou conexões 6 vezes ("Server disconnected", inclusive o upload da checagem de timbre)
  — fechou com `--sem-checagem` num laço de retomadas. Voz 89,9 / 89,5 / 85,1 s; vídeo 91,9 / 91,5 / 87,1 s,
  -14,5 a -14,7 LUFS. Imagens: 42 + 8 refeitas (braços do irmão com espinhos fora da referência → "spines only on the
  head"; humanos no fundo → "nobody else in the scene"; recusa no figurante fora do padrão das fichas) = US$ 1,65.
  Clipes: 36 = US$ 2,71 (estimativa era ~US$ 1,70: mais cenas com personagem que o Falso Fogo); 3 descartados pela
  folha de quadros (humano de cabelo preto entrando com a mão: P1-17, P2-13, P3-04). **Total US$ 4,36.** Drive:
  `historias/…` e `validacao/…-DIALOGO/`.

## 2026-10-26 — roteiro em etapas

- **Lip-sync descartado**: InfiniteTalk video-to-video (WaveSpeed) numa fala da sogra, US$ 0,24; o dono não viu
  diferença e a correlação boca × voz empatou (+0,35 Vidu × +0,34). Comparação em `validacao/teste_lipsync/`.
- **Diagnóstico dos roteiros** (dono: "bem fracos"): referências transcritas inteiras (Gemini, pedaços de 60 s; chamadas
  longas caíam com "Server disconnected"). A Dona Pimenta esticava a única virada da referência original (2:18) por 3
  partes e enchia com frase de sentimento; revelação sem pista; gancho que anuncia; prompt quase todo de formato. As
  novelinhas de referência que mais performam são só diálogo; a do @novelinhafrute usa a natureza do legume (as folhas
  da coentro) como motor da história.
- Bíblia: "Regras de escrita", "Frases proibidas" e "Exemplo de ritmo" (a Parte 1 da Dona Pimenta reescrita nos dois
  formatos). Código: `roteiro_etapas.py` (esqueleto → texto → revisão no `gemini-pro-latest`; conversão no Flash),
  avisos de clichê, gancho que anuncia/narrado, nome fora do elenco e conversão infiel.
- Testes (free tier): "O Leite do Chuchu" (estrutura boa, mas jargão e processo demais → regras de clareza, conflito entre
  pessoas e justiça completa); "O Falso Fogo da Biquinho" em narração e, com o mesmo esqueleto, em diálogo (uma 1ª versão
  em diálogo trouxe o "Batata" do exemplo: aviso de nome e exemplo trocado). Comparação no Drive:
  `roteiros_teste/2026-10-26-teste-roteiro-em-etapas.md`.
- **Dono escolheu só diálogo** (vira o padrão). Vídeo de "O Falso Fogo da Biquinho" em diálogo, tudo animado: voz
  Gemini TTS 64,7 / 65,5 / 62,1 s (checagem acusou possível troca de timbre em 9 falas); 31 imagens + 12 refeitas
  (humanos na multidão, texto legível, mão humana; multidão só sumiu pedindo a personagem sozinha) = US$ 1,44;
  23 clipes = US$ 1,69. **Total US$ 3,13.** -13,8 a -14,7 LUFS. Drive: `historias/2026-10-26-o-falso-fogo-da-biquinho/`
  e `validacao/…-DIALOGO/`.

## 2026-10-25 (noite) — teste plano a plano

- Pergunta do dono: por que as referências parecem tão melhores? Medido (ffmpeg): têm **metade da nossa resolução**
  (576x1024) e cortam menos (10–14 cortes/min contra 27), mas cada plano é uma geração nova com ação; os nossos closes
  eram recortes da mesma imagem. Não é (só) modelo: é estrutura.
- Etapa experimental `gerar_planos.py`: um plano gerado por frase, numa história derivada `<pasta>-planos`.
- Teste na Parte 1 da Dona Pimenta (elenco antigo, fichas e referências do histórico do repositório): 18 planos;
  18 imagens + 2 refeitas (texto "SALT"; humana no fundo) = US$ 0,67; 17 clipes WaveSpeed, 70 s = US$ 1,21.
  **Total US$ 1,88.**
- Medido: 19,7 cortes/min, movimento médio 10,1 e 2% de quadros quase parados (referências: 9,6–14 cortes/min,
  10–11,5 e 2–3%; v3: 27,1, 8,0 e 6%). Drive: `validacao/…-P1-PLANO-A-PLANO/` e `historias/…-planos/`.
- Pendente: a Chuchu sai de camiseta cinza nos closes (a ficha não descreve o que aparece do ombro para cima);
  mãos da sogra esverdeadas na c06.

## 2026-10-25 (noite) — regras de hook pelo acervo de referências

- Ferramenta `referencias/baixar.py` (PR #13): 4 vídeos no acervo (@novelinhafrute, @storysanimateds,
  @stickerzeiros e @colorroyale, este só pelo gancho). Análise dos 0–3 s (quadros + transcrição do Gemini, free tier):
  os melhores têm ação no quadro 0, som antes ou junto da 1ª palavra, lacuna concreta em ~2 s e pergunta/placar na tela.
- Bíblia, "Regras de hook": lacuna concreta, imagem do hook em ação, `pergunta_tela` (até 6 palavras, "?"); "Preset
  de edição": `sfx_hook`, `corte_hook` 2,5 s, `palavras_legenda_hook` 2, `dur_pergunta_tela` 3 s, `topo_pergunta`.
- Roteiro: campo `pergunta_tela` por parte (os dois formatos) + aviso. O esquema estourou o limite de complexidade
  de novo (400); bisseção: tirar `minItems`/`maxItems` das cenas resolve. Corrigido o falso positivo "imagem com
  criança" causado pelo "no children" do sufixo das frutas.
- Montagem: impacto em 0 s, 1º corte para close até 2,5 s, legendas de até 2 palavras no hook (sem "DA" sozinho),
  pergunta no alto de 0 a 3 s.
- Dona Pimenta: `pergunta_tela` acrescentada à mão (registrada em `correcoes`; backup `roteiro_v2.json`) e
  `video_v3/` renderizada: corte do hook aos 2,06 s (P1) e 2,01 s (P2); P3 troca de imagem aos 2,7 s; -14,0 a
  -14,6 LUFS, -1,9 dBTP (iguais à v2). Sem gasto.

## 2026-10-25 (noite) — primeira história oficial

- PR #11 mesclado na `main` (vozes por personagem + 9 correções do diagnóstico).
- A pedido do dono, "A Vergonha de Dona Pimenta" passa a ser a **primeira história oficial**; os vídeos de teste que
  restavam em `validacao/` (joias, pasta preta, falsa venda, mercearia e as três versões da fazenda) foram apagados
  (lixeira do Drive, 30 dias). Ficam as duas versões da Dona Pimenta e `vozes_amostras/`.

## 2026-10-25 (tarde) — diagnóstico da esteira: 9 correções

Diagnóstico do dono sobre "A Vergonha de Dona Pimenta"; todas aplicadas no PR #11.

| # | Correção | Onde |
| --- | --- | --- |
| 1 | Silêncio do TTS cortado; pausas fixas (0,25 / 0,35 / 0,6 s) | `gerar_voz.py` |
| 2 | Clipe parado no 1º quadro até 0,2 s antes da fala; `animar_cenas` pede fala + 0,4 s | `montar_video.py`, `animar_cenas.py` |
| 3 | Planos de 1,5–4 s, corte na pausa entre palavras e na troca de falante, também em cena animada | `montar_video.py` |
| 4 | Sem humanos no tema frutas (sufixo + conferência do Gemini) | bíblia, `gerar_imagens.py` |
| 5 | Elenco por família + validação que bloqueia | bíblia, `gerar_roteiro.py`, `gerar_imagens.py` |
| 6 | Falas no Gemini TTS + checagem de F0 contra a narradora | `gerar_voz.py` |
| 7 | Preset de edição: legenda 100/contorno 9, etiqueta do falante, limitador -1,5 dBTP, ducking 250 ms | bíblia, `montar_video.py` |
| 8 | Final enxuto (CTA curto, pergunta no post e no comentário fixado) | bíblia, `gerar_roteiro.py`, `montar_video.py` |
| 9 | Conferência visual contra as referências; referências das frutas refeitas (US$ 0,27) | `gerar_imagens.py`, `assets/personagens/frutas/` |

Medido na Dona Pimenta (voz refeita de graça, imagens e clipes reaproveitados, `video_v2/`):

| | v1 | v2 |
| --- | --- | --- |
| Duração das partes | 85 / 79 / 75 s | 73 / 68 / 65 s |
| Silêncio > 0,4 s na voz (por parte) | 16–18 s, máx 1,36 s | 8 s, máx 0,88 s |
| Pico real | -1,3 / -1,4 dBTP | -1,9 dBTP |
| Loudness | -13,7 a -14,2 LUFS | -14,0 a -14,6 LUFS |
| Planos | ~3 s fixos, cena animada inteira | mediana 2,8 s (1,8–4,0 s) |

- Bug achado no caminho: as pausas novas ficam fora dos segmentos e a montagem deixava buracos entre tomadas (imagem
  adiantada ~1 s aos 20 s). Corrigido emendando as tomadas.
- F0: a aliada (Gemini) e a sogra gritando ficam a menos de 15% do tom da narradora (AVISO, sem bloquear).
- A Dona Pimenta continua com o elenco antigo (Batata); o elenco por família vale para as próximas histórias.

## 2026-10-25 — recomeço com vozes por personagem

- **Limpeza:** a pedido do dono, todas as histórias anteriores foram apagadas no Mac (`output/`) e em `historias/`
  do Drive (lixeira, 30 dias). Os vídeos prontos continuam em `validacao/`.
- **Vozes por personagem** (handoff do dono): a protagonista narra; os outros personagens têm falas curtas com a
  própria voz (edge-tts: Francisca, Thalita, Antonio + rate/pitch). Bíblia: "Vozes (elenco fixo)", regras de fala e
  "Cores das falas". Roteiro com `falas` por cena e `[FALA]` na narração; segmentos com `falante`; voz por falante
  com 150/250 ms em volta das falas; legenda colorida com o nome; boca em movimento nos clipes de fala (sem
  sincronia). Amostras aprovadas pelo dono (`validacao/vozes_amostras/`).
- **Armadilha nova:** o campo `falas` passou o esquema do limite de complexidade da API (400 genérico); tirar os
  limites das hashtags resolveu (bisseção).
- **Primeiro roteiro** ("O Triciclo da Discórdia") descartado: 1–2 falas por parte, fala entre aspas na narração e
  partes de 91–93 s. Gerador ajustado (3 a 5 falas, hook/cliffhanger da vilã, avisos de citação e de poucas falas,
  2,6 palavras/s).
- **História:** "A Vergonha de Dona Pimenta" (A Sogra, frutas; batidas de "A vergonha da sogra…", com uma carretinha
  de carga no lugar da geladeira). 4/4/3 falas, partes de 85 / 79 / 75 s. Imagens: 24 + 5 refeitas (humanos e uma
  criança na multidão; documento legível), US$ 0,98. Clipes WaveSpeed modo tudo: 18 + 1 refeito, US$ 1,49; P2 c03
  cortado em 2,0 s e P2 c02 descartado (mão humana inventada nas duas tentativas). Drive:
  `historias/2026-10-25-a-vergonha-de-dona-pimenta/` e `validacao/…-VOZES-tudo/`. Título ainda a trocar (ecoa a
  referência).

## 2026-10-24 (noite) — clipes curtos e WaveSpeed

Mudança de rumo pedida pelo dono: o custo da animação tem de cair **gerando menos segundos**.

- `animar_cenas.py`: fornecedor em `ANIMAR_PROVIDER` (wavespeed | dashscope | veo | omni), modelo em `ANIMAR_MODEL`,
  teto `ANIMAR_MAX_SEG` (5 s): clipe = min(tempo na tela, teto), na menor duração aceita que cubra. `--modo tudo`
  deixa as cenas de contexto só com imagem; `--boomerang` em escalada/contexto. Dry-run com tabela por modo.
  `clipes.json` com duração pedida, real e custo.
- `montar_video.py`: o Ken Burns do bloco corre por cima do clipe e do último quadro segurado (sem corte visível).
- **Veo 3.1 Lite**: `models.get` responde, mas gerar dá 404 "no longer available". **Alibaba**: 403 em todo modelo
  de vídeo (conta sem liberação). Os dois ficam no código, fora do padrão.
- **WaveSpeed** (Vidu Q2 Pro Fast) virou o padrão: conta criada pelo dono, `WAVESPEED_API_KEY` no `.env`.
- Fazenda animada no modo tudo: **21 clipes, US$ 1,65** (estimado US$ 1,65). A P1 cena 03 foi cortada em 2,5 s: depois
  disso o modelo revelava o rosto de uma mulher humana a partir do ombro desfocado da borda da imagem (original
  guardado). Versão em `video_wavespeed/`, ao lado de `video/` (parada) e `video_animado/` (Omni, US$ 10,19).

## 2026-10-24 (noite) — Model Studio: Wan e Vidu

| PR | O que fez | Por quê |
| --- | --- | --- |
| #8 | Wan i2v-flash como provedor (`--modelo`, `--saida`; `montar_video.py --clipes/--saida`) | Alternativa \~4× mais barata que o Omni, pedida pelo dono |
| #9 | Endereço do Model Studio aceita o `/api/v1` do console; **Vidu `viduq2-pro-fast` vira o modelo padrão** (configurável por `VIDEO_MODEL`), com upload temporário `oss://` para a imagem | No teste real: 404 pelo `/api/v1` duplicado e `403 AccessDenied.Unpurchased` no Wan, que não está disponível em Singapura na conta do dono |

- Conta Alibaba Cloud criada pelo dono (Model Studio, Singapura, API key `sk-…` no `.env`).
- Vidu: US$ 0,016/s em 720p; duração 1–10 s; proporção segue a imagem; sem marca d'água (`watermark: false`; não
  muda o preço). Fazenda: híbrido 58 s ≈ US$ 0,93, tudo 180 s ≈ US$ 2,88 (Omni: US$ 8,12 / \~24).
- Ainda sem clipe real do Model Studio: só testes contra servidor simulado.

## 2026-10-24 — Mac, 3D, cota do TTS e cenas animadas

### Código (PRs mesclados na `main`)

| PR | O que fez | Por quê |
| --- | --- | --- |
| #2 | Estilo visual passa a ser **animação 3D estilizada**; sufixos de render (`cena`, `referencia`, `cena_frutas`, `referencia_frutas`) saem do código para a seção "Estilo de render" da bíblia; `roteiro.json` grava `estilo_render`; `estilo.txt` nas referências | Decisão do dono (canais de referência são 3D). O `estilo-3d.patch` original tinha sido escrito sobre o commit inicial e foi portado à mão |
| #3 | Timeout no cliente do Gemini TTS; mensagem de ffmpeg com `brew` no Mac; `voz/` só é criada depois de checar o ffmpeg | A voz do diálogo parecia travada (a causa real veio no #5) |
| #4 | Prompt da narração passa a usar as fichas e os nomes do tema | Narração + tema frutas saía com fichas humanas e nomes humanos (32 avisos) |
| #5 | Interactions API: SDK só refaz 500/503 (`HTTP_INTERACTIONS`); `codigo_http()` e `cota_diaria_esgotada()`; `gerar_voz` avisa cota diária | "Trava na fala 7": era a cota de **100 chamadas/dia** do `gemini-3.8-flash-tts`, e o SDK dormia o `Retry-After` (3 h) em silêncio |
| #6 | Etapa `animar_cenas.py` (image-to-video, `gemini-omni-1.1-flash`), seção "Movimento por bloco" na bíblia, montagem usa `clipes/`, `run.py --animar` | Caminho A do doc `movimento-nas-cenas.md`: personagens se mexendo como nas referências |

### Ambiente no Mac (M3, 16 GB)

- `historias/.venv` criado (Python 3.12).
- ffmpeg 9.0.2 + ffprobe estáticos em `~/.local/bin` (build assinado de ffmpeg.martin-riedl.de), sem Homebrew/sudo.
- `.env` criado pelo dono (o `.env.example` tinha sido renomeado; foi restaurado do git).
- Os 7 `roteiro.json` do Drive foram copiados para `output/`, para a checagem de similaridade ver o histórico todo.

### Histórias

| História | Formato / tema | Estado |
| --- | --- | --- |
| `2026-10-24-o-golpe-da-fazenda-do-meu-pai` | narração / frutas 3D | Pronta. `video/` (zoom) e `video_animado/` (8 cenas animadas). 3 imagens refeitas: logos Ford e Marshall, rosto humano no lugar da Chuchu. Aprovada pelo dono na versão animada |
| `2026-10-24-o-golpe-da-falsa-gravidez` | diálogo / frutas 3D | Roteiro e 34 imagens prontos (2 refeitas: certificado em inglês, plaquinha "Batata"); voz parada na fala 7 pela cota diária do TTS; só no Mac |
| `2026-10-24-o-golpe-na-colheita-do-pai` | narração / frutas | Descartada antes das imagens (fichas humanas, bug do #4) |

### Drive

- `Novelinhas/validacao/`: cópias dos vídeos prontos para assistir e aprovar, com `LEIAME.md` (checklist e coluna
  "Aprovado?"). Inclui a fazenda parada e a `-ANIMADO`.
- `historias/2026-10-24-o-golpe-da-fazenda-do-meu-pai/` com `clipes/` e `video_animado/`.

### Gasto do dia (pelos relatórios das etapas)

| Item | US$ |
| --- | --- |
| Imagens da fazenda (27 + 3 refeitas) | 1,01 |
| Imagens da falsa gravidez (34 + 2 refeitas) | 1,21 |
| Clipes da fazenda (10 gerados, 2 descartados) | 10,19 |
| **Total** | **12,41** |

Roteiros, vozes (edge-tts e Gemini TTS) e localização de rostos usaram free tier.

### Aprendido (medido)

- Veo saiu da Gemini API em 2026-10-22; o Omni gera sempre \~10 s, com áudio, \~US$ 1,02 por clipe 720p.
- Image-to-video inventa pessoas em close de objeto e humaniza cabeça de fruta → só animar cenas com personagem e
  usar a regra `frutas`.
- Gemini TTS: 100 chamadas/dia → no máximo 1 história de diálogo por dia.
- Modelo de imagem põe logos reais em carros e aparelhos e texto em documentos; quadro final em close apertado pode
  trocar a cara de fruta por rosto humano.

## 2026-10-23 — primeira versão completa (Windows)

- Esteira inicial: roteiro, imagens, voz, montagem e orquestrador (commit `73473b0`).
- PR #1: acabamento da montagem (enquadramentos \~3 s, closes, cortes/flash, trilhas Lyria por clima com ducking,
  efeitos, -14 LUFS, cartela final), formato diálogo com Gemini TTS e tema frutas 3D, checagem de troca de voz,
  regras contra texto em imagem.
- Histórias: joias no almoço, pasta preta, falsa venda (narração/realista) e falsa dívida da mercearia
  (diálogo/frutas, teste), todas no Drive.
