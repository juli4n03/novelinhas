# CLAUDE.md — Histórias que Ninguém Conta

Esteira de produção de "novelinhas" em 3 partes, geradas por IA, para TikTok e Facebook (Reels), em português do Brasil. Objetivo: atingir os requisitos de monetização das plataformas e gerar renda.

Responda sempre em português do Brasil. O dono do projeto é analista de dados (Python, pipelines) e está aprendendo as APIs de IA generativa do zero; explique decisões de API, mas não explique Python básico.

## Fonte da verdade

- `bible.md` — regras editoriais do canal (protagonista, arquétipos, estrutura por tempo, hooks, CTA, identidade visual, proibições). **Leia antes de mexer em qualquer prompt.** Mudanças editoriais vão em `bible.md`, nunca hardcoded no código.
- `README.md` — setup e comandos.
- `docs/historico.md` — o que mudou por data e PR, histórias feitas e gasto. Acrescente uma entrada ao fechar um trabalho.
- `docs/movimento-nas-cenas.md` (plano e resultado da animação) e `docs/alternativas-de-video.md` (preços e opções pesquisadas).
- `output/<data>-<slug>/roteiro.json` — a história gerada. Todas as etapas seguintes leem esse arquivo; nunca regenere o roteiro para "consertar" uma etapa posterior.
  - `partes[].segmentos` é o contrato com voz e montagem: lista ordenada `{tipo, texto, cena}` (`cena: 0` = imagem própria do hook, de `prompt_imagem_hook`; cliffhanger/CTA/pergunta na última cena). Gere áudio e legendas por segmento e mostre a imagem de `cena`. Todo segmento tem `falante` (id da ficha; padrão `protagonista`). Na narração, as falas dos outros personagens são segmentos `tipo: "fala"` (o roteiro traz `falas` por cena, convertido de "papel: texto || ..." e posicionado pelas marcas `[FALA]` da narração; hook e cliffhanger podem ter `falante_hook`/`falante_cliffhanger`); voz, legendas e montagem só olham `segmentos`. No formato diálogo cada segmento é `tipo: "fala"` com `falante`, `emocao` e `cartela`; `cena` já aponta para a imagem reusada.
  - `formato` (`narracao` | `dialogo`), `tema` (`realista` | `frutas`) e `estilo_render` (sufixo de render usado nos prompts) ficam no `roteiro.json`; as etapas seguintes leem de lá.
  - `correcoes` registra edições manuais de prompts feitas depois da geração (ex.: texto legível na imagem).
  - Roteiros de `--dry-run` têm `"dry_run": true` e ficam fora da comparação de similaridade.

## Estado atual

| Etapa | Arquivo | Status |
|---|---|---|
| 1. Roteiro (escrita no Claude Opus 5.5, conversão no Gemini Flash) | `src/gerar_roteiro.py` + `src/roteiro_etapas.py` | pronto; **em etapas** desde 2026-10-26 (esqueleto → texto → revisão no Claude Opus 5.5 pelo `claude -p` da assinatura, reserva Gemini Pro → conversão no Flash; régua: "Regras de escrita" da bíblia); formatos narração e diálogo; temas realista e frutas |
| 2. Imagens (uma por cena + hook) | `src/gerar_imagens.py` | pronto; referências do elenco humano em `assets/personagens/` (ainda fotorrealistas: migração 3D pendente), frutas em `assets/personagens/frutas/`; confere texto legível em cada imagem |
| 3. Voz pt-BR | `src/gerar_voz.py` | pronto: narração com edge-tts e falas com Gemini TTS (silêncio do TTS cortado, pausas fixas, checagem de F0); diálogo com Gemini TTS por personagem, cache por fala e checagem de troca de voz |
| 1b. Plano a plano (experimental) | `src/gerar_planos.py` | teste (2026-10-25): história derivada `<pasta>-planos` com um plano gerado por frase (enquadramento, ação e movimento dirigidos pelo Gemini); `animar_cenas` usa o movimento do plano e `fichas_elenco`; `montar_video` não recorta planos gerados. Dono decide se vira o padrão |
| 2b. Animar cenas (image-to-video, opcional, pago) | `src/animar_cenas.py` | pronto (2026-10-24); padrão **WaveSpeed** `vidu/q2-pro/image-to-video-fast` (US$ 0,04 + 0,01/s; clipes curtos, teto `ANIMAR_MAX_SEG`=5 s); `ANIMAR_PROVIDER` (wavespeed, dashscope, veo, omni) e `ANIMAR_MODEL`; modos híbrido/tudo (tudo sem contexto), `--boomerang` |
| 4. Montagem (FFmpeg) | `src/montar_video.py` | pronto (v3, 2026-10-25): planos de 1,5–4 s cortados na pausa entre palavras e na troca de falante, close no rosto, clipe tocado na hora da fala, trilha por clima com ducking, efeitos, -14 LUFS com limitador, etiqueta do falante, cartela final; preset na seção "Preset de edição" da bíblia |
| 5. Orquestrador | `src/run.py` | pronto; ordem roteiro → voz → imagens → [animar, com `--animar`] → vídeo |
| 6. Trilhas | `src/gerar_trilhas.py` | 3 trilhas Lyria em `assets/trilha/` (tristeza, tensão, redenção) |
| 7. Upload para Drive | — | manual (cópia de `output/<história>/` para o Drive); vídeos para o dono assistir vão também em `Novelinhas/validacao/<história>/` (LEIAME com checklist e coluna "Aprovado?") |

Postagem nas plataformas é **manual** por decisão do dono (TikTok exige auditoria de app para postar público via API). Não implemente upload automático sem ser pedido.

## Decisões já tomadas (não reabra sem motivo)

- **V1 = imagem + movimento (Ken Burns via FFmpeg)**; desde 2026-10-24 há a etapa opcional de **image-to-video** (`animar_cenas.py`, caminho A do doc "Movimento nas cenas"). Narração é nossa: clipes mudos, sem lip-sync. **O custo cai gerando menos segundos**: clipe curto (até 5 s) e a montagem segura o último quadro sob o Ken Burns do bloco; nunca clipe do tamanho da cena inteira. Fornecedor padrão: WaveSpeed (Vidu Q2 Pro Fast); Alibaba (403) e Veo (404) em espera, código mantido.
- **Roteiro em etapas** (2026-10-26, pedido do dono: "os roteiros estão bem fracos"): o prompt único gastava quase tudo em formato e o Flash escrevia no piloto automático (sentimento narrado, uma virada esticada por 3 partes, revelação sem pista). Agora a escrita (esqueleto, texto, revisão crítica) roda no `gemini-pro-latest` (free tier na chave de texto) e só a conversão para JSON no Flash; as regras de ofício ficam na seção "Regras de escrita" da bíblia (com "Frases proibidas" lidas pelo código). Referências transcritas (Gemini, pedaços de 60 s) em `referencias/acervo/*/transcricao.md`: as novelinhas que mais performam são **só diálogo**. **Formato padrão: só diálogo** (escolha do dono em 2026-10-26, lendo "O Falso Fogo da Biquinho" nos dois formatos em `Novelinhas/roteiros_teste/`); a narração com falas continua com `--formato narracao`. Diálogo gasta ~48 chamadas de Gemini TTS por história (limite de 100/dia).
- **Boca sincronizada (lip-sync) fica de fora**: InfiniteTalk video-to-video (WaveSpeed, US$ 0,06/s em 720p) testado numa fala em 2026-10-26; o dono não viu diferença perceptível e a medida de sincronia empatou com o clipe do Vidu.
- **Escrita do roteiro: Claude Opus 5.5** (decidido em 2026-10-26: A/B cego de 3 histórias contra o `gemini-pro-latest`, julgado pelo Claude Fable 5.1, 3 a 0 com confiança alta; o Opus também teve menos avisos de escrita). Roda no Claude Code sem interface (`claude -p`, esforço `high`) **com o login da assinatura Claude Max do dono, nunca com chave de API** (o código tira `ANTHROPIC_API_KEY` do ambiente): sem custo, gasta a cota do Max, ~10–14 min e ~60–77 mil tokens de saída por história (US$ 1,40–1,95 se fosse API). Pasta vazia, sem ferramentas e com `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` (sem isso o CLAUDE.md global do dono vaza no prompt; o `--bare` resolveria, mas só aceita chave de API). Reserva automática no Gemini (`GEMINI_MODEL_ESCRITA`, padrão `gemini-pro-latest`) quando o `claude` não está logado ou falha no meio; o `roteiro.json` grava `modelos_escrita` quando mistura. Outro modelo: `--modelo-escrita` ou `MODELO_ESCRITA`.
- Texto (conversão para JSON e o resto): Gemini API, free tier, modelo em `GEMINI_MODEL` (padrão `gemini-3.8-flash`; o `gemini-2.5-flash` deu 404 "no longer available to new users" em 2026-10-23). Saída sempre em JSON via `response_schema`.
- Imagens: Gemini image (Nano Banana). **Não há free tier na API para imagem** (página oficial de preços, 2026-10-23); padrão `IMAGEM_MODEL=gemini-3.1-flash-lite-image` (~US$ 0,034/imagem 1K). Rosto fixo via imagem de referência por personagem em `assets/personagens/`. Toda chamada imprime custo e pede confirmação; nunca refaz imagem existente.
- Fichas visuais, tipos de justiça e **estilo de render** vivem na `bible.md` no formato `` - `id` — ... `` e são lidos pelo código (enums do esquema, referências de imagem, sufixo dos prompts). Não duplique essas listas no código.
- **Estilo visual: animação 3D estilizada** em todos os temas (decidido 2026-10-23, para ficar no nível dos canais de referência). Sufixos `cena`/`referencia` (elenco humano; o id do tema continua `realista` por compatibilidade) e `cena_frutas`/`referencia_frutas` na seção "Estilo de render" da `bible.md`; nunca escreva "photorealistic"/"realistic photo" em prompt. `roteiro.json` grava `estilo_render`; `estilo.txt` na pasta de referências de cada tema grava o estilo das referências; os scripts avisam quando divergem da bíblia. Movimento real: `animar_cenas.py` (ver acima), com fallback para Ken Burns.
- **Vozes por personagem na narração** (decidido 2026-10-25): a protagonista continua narrando em primeira pessoa, e os outros personagens têm **falas curtas com a própria voz** (efeito de novela; a vilã com voz própria é o que gera comentário). Falas no Gemini TTS (vozes de "Vozes do diálogo (Gemini TTS)"; diagnóstico de 2026-10-25: o edge-tts com rate/pitch soava igual à narradora); elenco edge-tts de "Vozes (elenco fixo)" fica de reserva (`--falas-edge`, cota esgotada). Cor da etiqueta do falante em "Cores das falas" (texto da fala branco). Regras: fala ≤ 12 palavras, nunca duas seguidas, ≤ 30% das palavras da parte, CTA/pergunta sempre da narradora (validadas como AVISO). Silêncio do TTS cortado e pausas fixas (0,25 s entre frases, 0,35 s na troca de voz, 0,6 s antes do cliffhanger); patriarca com efeito `gravacao` (eco + passa-baixa na montagem). Clipes de cenas com fala pedem boca em movimento sem sincronia (nível A); lip-sync por áudio (wan2.7-i2v) só preparado, não ligado. Amostras do elenco: `gerar_voz.py --amostras` → `assets/vozes/`.
- **Diagnóstico de 2026-10-25** (9 correções, todas aplicadas): elenco frutas **por família** (cabeçalho "(família X; ...)" das fichas + seção "Parentescos"; `validar_familias` bloqueia as imagens se o roteiro disser que alguém é parente de outra família, salvo `--forcar`); tema frutas **sem humanos** (sufixo `cena_frutas` + conferência do Gemini em cada imagem, junto com texto legível e divergência das referências; `gerar_imagens.py --conferir`); **final enxuto** (CTA curto: "Parte 2 no perfil."; pergunta só no post e no comentário fixado; Parte 3 termina no desfecho). Referências das frutas refeitas sem cabelo humano.
- Voz: narração com `edge-tts` (Francisca); diálogo com Gemini TTS (`gemini-3.8-flash-tts`, free tier na chave de texto), voz por papel na seção "Vozes" da bíblia. O Gemini TTS fala devagar com emoção (~1,5–2 palavras/s) e às vezes troca o timbre entre falas: por isso o cache por fala e a checagem automática pelo Gemini. Limite: **100 chamadas de TTS por dia** (medido em 2026-10-24; zera à meia-noite do Pacífico) — uma história de diálogo gasta ~54 falas + refações, então no máximo 1 por dia; quando acaba, `gerar_voz.py` avisa e o cache deixa continuar depois.
- Trilha: Lyria (`lyria-3.5`, ~US$ 0,08/música, sem free tier), gerada uma vez por clima (seção "Trilhas" da bíblia) e reaproveitada.
- Formato diálogo e tema frutas foram escolhidos pelo dono em 2026-10-23 a partir de 6 vídeos de referência (`G:\Meu Drive\Projetos\Novelinhas\referencias\analises\`); estão em teste ao lado do formato narração/realista.
- Cada história tem **3 partes de 60–90s** (170–230 palavras). Menos de 60s não monetiza no TikTok.
- Partes 1 e 2 postadas no mesmo dia; Parte 3 no dia seguinte.
- CTA tem duas variantes (A: "já está no perfil"; B: "comenta JUSTIÇA"). Ambas ficam no código para teste A/B.
- Conteúdo é rotulado como gerado por IA nas plataformas. Nunca usar rosto, voz ou nome de pessoa real; nunca copiar enredo reconhecível.
- Infra: roda no PC do dono. Nada de serviço pago sem perguntar.

## Convenções

- Python 3.11+, um script por etapa em `src/`, cada um com `argparse` e `--dry-run` que não chama API.
- Cada etapa lê e escreve dentro de `output/<slug>/`; nunca sobrescreva artefatos de outra etapa.
- Chaves só em `.env` (gitignored). Nunca escreva uma chave em código, log, commit ou mensagem.
- O dono usa Windows e macOS. No Mac o Drive fica em `~/Library/CloudStorage/GoogleDrive-<conta>/Meu Drive/` (no Windows, `G:\Meu Drive\`); ffmpeg via `brew install ffmpeg`; sem Homebrew, o build estático arm64 assinado de ffmpeg.martin-riedl.de (`ffmpeg` + `ffprobe`) em `~/.local/bin` funciona (é o que está no Mac desde 2026-10-24).
- `output/` é gitignored; resultados vão para o Drive: `G:\Meu Drive\Projetos\Novelinhas\historias\<data>-<slug>\` (cópia da pasta inteira; `video/` tem o que se posta). O `LEIAME.md` de lá lista as histórias prontas e o status de postagem — atualize ao subir uma história nova. Nunca coloque o repositório git dentro do G:.
- Código: GitHub `juli4n03/novelinhas` (privado). Commits em português, no imperativo.
- Prompts de imagem são em inglês; tudo que o público vê (narração, legendas, hashtags) é em pt-BR.
- Validações imprimem `AVISO:` e não interrompem a esteira, exceto erro de API.
- Mensagens de commit em português, no imperativo ("adiciona etapa de voz").

## Riscos que moldam o código

- TikTok e Meta rebaixam e desmonetizam conteúdo "não original" / produzido em massa. Por isso: 3 arquétipos (não 1), roteiro autoral com virada obrigatória, protagonista e antagonistas com ficha visual fixa (consistência = cara de canal, não de spam). Quando houver mais de um roteiro em `output/`, avise se o novo ficou parecido demais com os anteriores.
- Vídeo gerado por API custa por segundo; qualquer etapa que gere vídeo deve ter custo estimado impresso antes de rodar e exigir confirmação.
- Image-to-video "humaniza" personagem fruta e inventa gente em close de objeto: por isso só cenas com personagem são animadas e o tema frutas leva a regra `frutas` da seção "Movimento por bloco" da bíblia. Confira a folha de quadros de cada clipe; clipe ruim se apaga (a cena volta ao Ken Burns) e se marca `descartado` em `clipes/clipes.json`.
- O modelo de imagem escreve palavras reais em documentos, telas, placas e rótulos, mesmo com "no text". Documento como assunto: dobrado/virado com selo em foco; veículos sem emblema. O `gerar_imagens.py` avisa quando sai texto.

## Armadilhas da API (descobertas por bisseção, 2026-10-23)

- `response_schema`: a API recusa com `400 INVALID_ARGUMENT` genérico (a) qualquer lista dentro de cada cena (partes → cenas → lista), (b) `minItems`/`maxItems` em listas grandes combinados com enums nos itens e (c) esquema grande demais: com o campo `falas` (5ª propriedade da cena) passou do limite, e tirar `minItems`/`maxItems` de qualquer lista resolveu (escolhidas as hashtags; bisseção de 2026-10-25). Com `pergunta_tela` (campo da parte) estourou de novo e saiu o limite da lista de cenas da narração (6–9 vai no prompt e em `validar`). Por isso `personagens` da cena é texto ("protagonista, sogra") e a lista de cenas do diálogo não tem limites — a quantidade vai no prompt e na validação.
- A voz nova deixa as pausas **fora** dos segmentos do `tempos.json`: a montagem emenda cada tomada até a seguinte (com buracos a imagem adiantava ~1 s a cada 20 s).
- `-filter_complex_script` saiu no ffmpeg 9: use `-/filter_complex arquivo`. `xfade` de 1 quadro encerra a cadeia antes da hora: corte seco é `concat`, `xfade` só para transição de verdade.
- Upload de arquivo com acento no nome quebra (cabeçalho HTTP é ASCII): envie `io.BytesIO(bytes)`.
- WaveSpeed: imagem por `/api/v3/media/upload/binary` (`download_url`); `bgm` (música) vem ligado por padrão, mandamos `false`; duração 1–8 s; respostas embrulhadas em `data`; resultado em `/predictions/{id}/result` (`completed` → `outputs[0]`). Clipe de 4 s ficou em 4,08 s, 718×1286, 24 fps, sem som nem marca d'água (2026-10-24).
- Veo 3.1 Lite: `models.get("veo-3.1-lite-generate-preview")` responde, mas gerar dá 404 "no longer available" (2026-10-24). Não é sinal de que o modelo funciona.
- Model Studio (Alibaba, Singapura): o Vidu (`viduq2-pro-fast`) só aceita a imagem por URL → upload temporário (`getPolicy`, `oss://`, cabeçalho `X-DashScope-OssResourceResolve: enable`; a credencial é por modelo). Duração máxima 10 s; proporção segue a imagem; `watermark` padrão `false` (mandamos explícito; não muda o preço). O `wan2.6-i2v-flash` dá `403 AccessDenied.Unpurchased` na conta do dono (não disponível em Singapura). `DASHSCOPE_BASE_URL` copiado do console termina em `/api/v1` e a esteira remove.
- Veo saiu da Gemini API (preview desligado em 2026-10-22; a chave só lista `gemini-omni-1.1-flash`). O Omni não tem parâmetro de duração (sempre ~10 s) nem desliga o áudio (a montagem descarta); 720p 9:16 deu 57.920 tokens de vídeo = ~US$ 1,02 por clipe, ~40 s por chamada.
- Interactions API (TTS, Lyria, Omni): o SDK refaz 429 sozinho e dorme o `Retry-After` inteiro, sem teto (3 h quando a cota diária acaba; parecia travamento). Use `http_options=HTTP_INTERACTIONS` (SDK só refaz 500/503). Os erros dela não herdam de `google.genai.errors.APIError` (têm `status_code`, não `code`): use `codigo_http(e)`/`erro_transitorio(e)`.
- Este repositório fica sob `.claude/worktrees/` quando a sessão roda isolada: `output/` é uma junção para o `output/` do checkout principal; nunca use `relative_to(RAIZ)` em caminho de `output/`.

## Próximos passos (em ordem)

Todas as histórias foram apagadas de novo em 2026-10-26 (Mac, `historias/` e `validacao/` do Drive), inclusive a Dona Pimenta, que não chegou a ser postada. A primeira oficial passa a ser a primeira feita com o roteiro do Claude Opus 5.5 (só diálogo, frutas 3D).

1. Dono lê o roteiro novo, aprova, e a esteira segue: voz → imagens → animar → vídeo (custo pago só com o aval dele); validação em `validacao/`.
2. Postar a primeira história oficial (rótulo IA; Partes 1 e 2 no mesmo dia, Parte 3 no dia seguinte; pergunta no comentário fixado) e anotar views, retenção, % até o fim e comentários por parte, antes de escalar a produção.
3. Dono decide o padrão de produção da animação (híbrido \~US$ 0,73 ou tudo \~US$ 1,31–1,69 por história, WaveSpeed; o Falso Fogo da Biquinho em diálogo, modo tudo, custou US$ 1,69 em clipes).
4. Próxima história já com o elenco frutas por família (referências refeitas em 2026-10-25) e conferir com `gerar_imagens.py --conferir`.
5. Migrar o elenco humano para 3D: apagar `assets/personagens/*.jpg` (não a subpasta `frutas/`), rodar `--referencias` (~US$ 0,27, pede confirmação), revisar os 8 retratos (assinaturas de cor preservadas? rostos distintos? nada parecido com personagem de estúdio?), gerar 1 história nova e assistir no celular. Comandos na seção de imagens do `README.md`.
6. Cauda silenciosa (< 61 s): mostrar a pergunta de engajamento na tela em vez de imagem parada.
7. `--placeholder` em `gerar_imagens.py` (imagens sólidas) para testar a montagem sem gastar; `criado_em` ISO no `roteiro.json` e ordenar o histórico por ele (mtime quebra ao copiar do Drive).
8. Sons de ambiente/foley por cena (pedido recorrente nas avaliações do Gemini).
9. Animação: Alibaba volta a ser opção se o dono liberar a conta (403); Veo pela Vertex AI só com projeto GCP. Lip-sync (InfiniteTalk, também na WaveSpeed) só se o formato diálogo for o escolhido.
