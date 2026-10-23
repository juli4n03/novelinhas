# CLAUDE.md — Histórias que Ninguém Conta

Esteira de produção de "novelinhas" em 3 partes, geradas por IA, para TikTok e Facebook (Reels), em português do Brasil. Objetivo: atingir os requisitos de monetização das plataformas e gerar renda.

Responda sempre em português do Brasil. O dono do projeto é analista de dados (Python, pipelines) e está aprendendo as APIs de IA generativa do zero; explique decisões de API, mas não explique Python básico.

## Fonte da verdade

- `bible.md` — regras editoriais do canal (protagonista, arquétipos, estrutura por tempo, hooks, CTA, identidade visual, proibições). **Leia antes de mexer em qualquer prompt.** Mudanças editoriais vão em `bible.md`, nunca hardcoded no código.
- `README.md` — setup e comandos.
- `output/<data>-<slug>/roteiro.json` — a história gerada. Todas as etapas seguintes leem esse arquivo; nunca regenere o roteiro para "consertar" uma etapa posterior.
  - `partes[].segmentos` é o contrato com voz e montagem: lista ordenada `{tipo, texto, cena}` (`cena: 0` = imagem própria do hook, de `prompt_imagem_hook`; cliffhanger/CTA/pergunta na última cena). Gere áudio e legendas por segmento e mostre a imagem de `cena`. No formato diálogo cada segmento é `tipo: "fala"` com `falante`, `emocao` e `cartela`; `cena` já aponta para a imagem reusada.
  - `formato` (`narracao` | `dialogo`) e `tema` (`realista` | `frutas`) ficam no `roteiro.json`; as etapas seguintes leem de lá.
  - `correcoes` registra edições manuais de prompts feitas depois da geração (ex.: texto legível na imagem).
  - Roteiros de `--dry-run` têm `"dry_run": true` e ficam fora da comparação de similaridade.

## Estado atual

| Etapa | Arquivo | Status |
|---|---|---|
| 1. Roteiro (Gemini, structured output) | `src/gerar_roteiro.py` | pronto; formatos narração e diálogo; temas realista e frutas |
| 2. Imagens (uma por cena + hook) | `src/gerar_imagens.py` | pronto; referências realistas em `assets/personagens/`, frutas em `assets/personagens/frutas/`; confere texto legível em cada imagem |
| 3. Voz pt-BR | `src/gerar_voz.py` | pronto: narração com edge-tts; diálogo com Gemini TTS por personagem, cache por fala e checagem de troca de voz |
| 4. Montagem (FFmpeg) | `src/montar_video.py` | pronto (v2, 2026-10-23): enquadramentos ~3s com close no rosto, cortes/flash, trilha por clima com ducking, efeitos, -14 LUFS, cartela final |
| 5. Orquestrador | `src/run.py` | pronto; ordem roteiro → voz → imagens → vídeo |
| 6. Trilhas | `src/gerar_trilhas.py` | 3 trilhas Lyria em `assets/trilha/` (tristeza, tensão, redenção) |
| 7. Upload para Drive | — | manual (cópia de `output/<história>/` para o Drive) |

Postagem nas plataformas é **manual** por decisão do dono (TikTok exige auditoria de app para postar público via API). Não implemente upload automático sem ser pedido.

## Decisões já tomadas (não reabra sem motivo)

- **V1 = imagem + movimento (Ken Burns via FFmpeg)**, não vídeo gerado. Veo/Wan 2.2 ficam para a V2, quando houver tração.
- Texto: Gemini API, free tier, modelo em `GEMINI_MODEL` (padrão `gemini-3.8-flash`; o `gemini-2.5-flash` deu 404 "no longer available to new users" em 2026-10-23). Saída sempre em JSON via `response_schema`.
- Imagens: Gemini image (Nano Banana). **Não há free tier na API para imagem** (página oficial de preços, 2026-10-23); padrão `IMAGEM_MODEL=gemini-3.1-flash-lite-image` (~US$ 0,034/imagem 1K). Rosto fixo via imagem de referência por personagem em `assets/personagens/`. Toda chamada imprime custo e pede confirmação; nunca refaz imagem existente.
- Fichas visuais e tipos de justiça vivem na `bible.md` no formato `` - `id` — ... `` e são lidos pelo código (enums do esquema, referências de imagem). Não duplique essas listas no código.
- Voz: narração com `edge-tts` (Francisca); diálogo com Gemini TTS (`gemini-3.8-flash-tts`, free tier na chave de texto), voz por papel na seção "Vozes" da bíblia. O Gemini TTS fala devagar com emoção (~1,5–2 palavras/s) e às vezes troca o timbre entre falas: por isso o cache por fala e a checagem automática pelo Gemini.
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
- O dono usa Windows e macOS. No Mac o Drive fica em `~/Library/CloudStorage/GoogleDrive-<conta>/Meu Drive/` (no Windows, `G:\Meu Drive\`); ffmpeg via `brew install ffmpeg`.
- `output/` é gitignored; resultados vão para o Drive: `G:\Meu Drive\Projetos\Novelinhas\historias\<data>-<slug>\` (cópia da pasta inteira; `video/` tem o que se posta). O `LEIAME.md` de lá lista as histórias prontas e o status de postagem — atualize ao subir uma história nova. Nunca coloque o repositório git dentro do G:.
- Código: GitHub `juli4n03/novelinhas` (privado). Commits em português, no imperativo.
- Prompts de imagem são em inglês; tudo que o público vê (narração, legendas, hashtags) é em pt-BR.
- Validações imprimem `AVISO:` e não interrompem a esteira, exceto erro de API.
- Mensagens de commit em português, no imperativo ("adiciona etapa de voz").

## Riscos que moldam o código

- TikTok e Meta rebaixam e desmonetizam conteúdo "não original" / produzido em massa. Por isso: 3 arquétipos (não 1), roteiro autoral com virada obrigatória, protagonista e antagonistas com ficha visual fixa (consistência = cara de canal, não de spam). Quando houver mais de um roteiro em `output/`, avise se o novo ficou parecido demais com os anteriores.
- Vídeo gerado por API custa por segundo; qualquer etapa que chame Veo deve ter custo estimado impresso antes de rodar e exigir confirmação.
- O modelo de imagem escreve palavras reais em documentos, telas, placas e rótulos, mesmo com "no text". Documento como assunto: dobrado/virado com selo em foco; veículos sem emblema. O `gerar_imagens.py` avisa quando sai texto.

## Armadilhas da API (descobertas por bisseção, 2026-10-23)

- `response_schema`: a API recusa com `400 INVALID_ARGUMENT` genérico (a) qualquer lista dentro de cada cena (partes → cenas → lista) e (b) `minItems`/`maxItems` em listas grandes combinados com enums nos itens. Por isso `personagens` da cena é texto ("protagonista, sogra") e a lista de cenas do diálogo não tem limites — a quantidade vai no prompt e na validação.
- `-filter_complex_script` saiu no ffmpeg 9: use `-/filter_complex arquivo`. `xfade` de 1 quadro encerra a cadeia antes da hora: corte seco é `concat`, `xfade` só para transição de verdade.
- Upload de arquivo com acento no nome quebra (cabeçalho HTTP é ASCII): envie `io.BytesIO(bytes)`.
- Este repositório fica sob `.claude/worktrees/` quando a sessão roda isolada: `output/` é uma junção para o `output/` do checkout principal; nunca use `relative_to(RAIZ)` em caminho de `output/`.

## Próximos passos (em ordem)

1. Dono assiste às 4 histórias (3 realistas + 1 diálogo com frutas) e decide o formato principal do canal.
2. Sons de ambiente/foley por cena (pedido recorrente nas avaliações do Gemini).
3. Medir resultado real das postagens (retenção, comentários) antes de escalar a produção.
