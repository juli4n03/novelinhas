# CLAUDE.md — Histórias que Ninguém Conta

Esteira de produção de "novelinhas" em 3 partes, geradas por IA, para TikTok e Facebook (Reels), em português do Brasil. Objetivo: atingir os requisitos de monetização das plataformas e gerar renda.

Responda sempre em português do Brasil. O dono do projeto é analista de dados (Python, pipelines) e está aprendendo as APIs de IA generativa do zero; explique decisões de API, mas não explique Python básico.

## Fonte da verdade

- `bible.md` — regras editoriais do canal (protagonista, arquétipos, estrutura por tempo, hooks, CTA, identidade visual, proibições). **Leia antes de mexer em qualquer prompt.** Mudanças editoriais vão em `bible.md`, nunca hardcoded no código.
- `README.md` — setup e comandos.
- `output/<data>-<slug>/roteiro.json` — a história gerada. Todas as etapas seguintes leem esse arquivo; nunca regenere o roteiro para "consertar" uma etapa posterior.
  - `partes[].segmentos` é o contrato com voz e montagem: lista ordenada `{tipo, texto, cena}` (`cena: 0` = imagem própria do hook, de `prompt_imagem_hook`; cliffhanger/CTA/pergunta na última cena). Gere áudio e legendas por segmento e mostre a imagem de `cena`.
  - Roteiros de `--dry-run` têm `"dry_run": true` e ficam fora da comparação de similaridade.

## Estado atual

| Etapa | Arquivo | Status |
|---|---|---|
| 1. Roteiro (Gemini, structured output) | `src/gerar_roteiro.py` | pronto (2026-10-23), formato com fichas; em validação com roteiros reais |
| 2. Imagens (uma por cena + hook) | `src/gerar_imagens.py` | pronto: 8 referências em `assets/personagens/*.jpg`; 1ª história completa (24 imagens) |
| 3. Voz pt-BR (edge-tts) | `src/gerar_voz.py` | pronto (2026-10-23): `voz/parte_N.mp3` + `voz/tempos.json` com início/fim por segmento e por palavra |
| 4. Montagem (FFmpeg: Ken Burns + legendas + trilha) | `src/montar_video.py` | pronto (2026-10-23): 1º vídeo completo em `output/2026-10-23-o-golpe-das-joias-no-almoco-de-domingo/video/`; trilha ainda sem música escolhida |
| 5. Orquestrador (`run.py` que encadeia tudo) | `src/run.py` | pronto (2026-10-23); ordem roteiro → voz → imagens → vídeo |
| 6. Upload para Drive | — | a fazer |

Postagem nas plataformas é **manual** por decisão do dono (TikTok exige auditoria de app para postar público via API). Não implemente upload automático sem ser pedido.

## Decisões já tomadas (não reabra sem motivo)

- **V1 = imagem + movimento (Ken Burns via FFmpeg)**, não vídeo gerado. Veo/Wan 2.2 ficam para a V2, quando houver tração.
- Texto: Gemini API, free tier, modelo em `GEMINI_MODEL` (padrão `gemini-3.8-flash`; o `gemini-2.5-flash` deu 404 "no longer available to new users" em 2026-10-23). Saída sempre em JSON via `response_schema`.
- Imagens: Gemini image (Nano Banana). **Não há free tier na API para imagem** (página oficial de preços, 2026-10-23); padrão `IMAGEM_MODEL=gemini-3.1-flash-lite-image` (~US$ 0,034/imagem 1K). Rosto fixo via imagem de referência por personagem em `assets/personagens/`. Toda chamada imprime custo e pede confirmação; nunca refaz imagem existente.
- Fichas visuais e tipos de justiça vivem na `bible.md` no formato `` - `id` — ... `` e são lidos pelo código (enums do esquema, referências de imagem). Não duplique essas listas no código.
- Voz: `edge-tts`, voz feminina pt-BR, narração em primeira pessoa.
- Cada história tem **3 partes de 60–90s** (170–230 palavras). Menos de 60s não monetiza no TikTok.
- Partes 1 e 2 postadas no mesmo dia; Parte 3 no dia seguinte.
- CTA tem duas variantes (A: "já está no perfil"; B: "comenta JUSTIÇA"). Ambas ficam no código para teste A/B.
- Conteúdo é rotulado como gerado por IA nas plataformas. Nunca usar rosto, voz ou nome de pessoa real; nunca copiar enredo reconhecível.
- Infra: roda no PC do dono. Nada de serviço pago sem perguntar.

## Convenções

- Python 3.11+, um script por etapa em `src/`, cada um com `argparse` e `--dry-run` que não chama API.
- Cada etapa lê e escreve dentro de `output/<slug>/`; nunca sobrescreva artefatos de outra etapa.
- Chaves só em `.env` (gitignored). Nunca escreva uma chave em código, log, commit ou mensagem.
- `output/` é gitignored; resultados vão para o Drive: `G:\Meu Drive\Projetos\Novelinhas\historias\<data>-<slug>\` (cópia da pasta inteira; `video/` tem o que se posta). O `LEIAME.md` de lá lista as histórias prontas e o status de postagem — atualize ao subir uma história nova. Nunca coloque o repositório git dentro do G:.
- Código: GitHub `juli4n03/novelinhas` (privado). Commits em português, no imperativo.
- Prompts de imagem são em inglês; tudo que o público vê (narração, legendas, hashtags) é em pt-BR.
- Validações imprimem `AVISO:` e não interrompem a esteira, exceto erro de API.
- Mensagens de commit em português, no imperativo ("adiciona etapa de voz").

## Riscos que moldam o código

- TikTok e Meta rebaixam e desmonetizam conteúdo "não original" / produzido em massa. Por isso: 3 arquétipos (não 1), roteiro autoral com virada obrigatória, protagonista e antagonistas com ficha visual fixa (consistência = cara de canal, não de spam). Quando houver mais de um roteiro em `output/`, avise se o novo ficou parecido demais com os anteriores.
- Vídeo gerado por API custa por segundo; qualquer etapa que chame Veo deve ter custo estimado impresso antes de rodar e exigir confirmação.

## Próximos passos (em ordem)

1. Validar roteiros no formato com fichas (hook ≤ 9 palavras, justiça variada, sem criança em imagem). Fichas/câmera/regras aprovadas e na `bible.md` desde 2026-10-23.
2. Com autorização de gasto do dono: gerar as referências (`--referencias`), revisar, testar `--limite 3`, depois a história inteira.
3. `montar_video.py` + checklist pré-publicação no README (instalar ffmpeg). Movimento Ken Burns pelo `bloco` da cena.
