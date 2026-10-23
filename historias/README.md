# Histórias que Ninguém Conta — esteira de produção

Pipeline em Python que transforma um arquétipo em vídeos prontos para postar.

```
bible.md             -> regras do canal (lido pelo gerador de roteiro)
src/gerar_roteiro.py -> etapa 1: roteiro em 3 partes (Gemini, structured output)
src/gerar_imagens.py -> etapa 2: uma imagem por cena + hook, rosto fixo por referência (PAGO)
src/gerar_voz.py     -> etapa 3: narração pt-BR (edge-tts, grátis, sem chave)
src/montar_video.py  -> etapa 4: Ken Burns + legendas + trilha (ffmpeg)
src/run.py           -> etapa 5: roda tudo em sequência (roteiro -> voz -> imagens -> vídeo)
output/<data>-<slug>/ -> tudo que a esteira produz para uma história
```

## Setup (uma vez)

PowerShell, dentro de `historias/`:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env           # e cole a chave do Gemini no .env
```

Chave gratuita: https://aistudio.google.com/apikey

## Rodar

```powershell
python src/gerar_roteiro.py --arquetipo sogra            # gera com a API
python src/gerar_roteiro.py --arquetipo heranca --cta B  # testa o CTA alternativo
python src/gerar_roteiro.py --arquetipo segredo --dry-run

python src/gerar_voz.py                                   # voz do roteiro mais recente
python src/gerar_voz.py --pasta output/<data>-<slug>      # de uma história específica
python src/gerar_voz.py --voz pt-BR-ThalitaMultilingualNeural --velocidade +5%
```

Voz padrão e velocidade ficam em `TTS_VOZ` / `TTS_VELOCIDADE` no `.env`. Se mudar, remeça as
palavras por segundo (o `tempos.json` traz `palavras_por_segundo`) e atualize `PALAVRAS_POR_SEGUNDO`
em `gerar_roteiro.py` — os limites de duração dependem dele.

## Etapa 2 — imagens (custa dinheiro)

A API do Gemini não tem free tier para modelos de imagem; precisa de faturamento ativo no AI Studio.
Modelo em `IMAGEM_MODEL` (padrão `gemini-3.1-flash-lite-image`, ~US$ 0,034 por imagem 1K em 2026-10-23).
Uma história tem ~24 imagens (~US$ 0,81). Todo comando imprime o custo e pede confirmação.

```powershell
python src/gerar_imagens.py --referencias --dry-run   # plano e custo das referências (8 personagens)
python src/gerar_imagens.py --referencias             # gera uma vez em assets/personagens/ — revise antes de seguir
python src/gerar_imagens.py --dry-run                 # plano e custo da história mais recente
python src/gerar_imagens.py --limite 3                # testa a qualidade com 3 imagens
python src/gerar_imagens.py                           # completa o resto (nunca refaz o que já existe)
```

- Rosto fixo: cada personagem da cena vai junto como imagem de referência (`assets/personagens/<papel>.png`).
  Se não gostar de uma referência, apague o arquivo e rode `--referencias` de novo antes de gerar histórias.
- Saída: `imagens/parte_N/cena_00.png` (hook), `cena_01.png`... e `imagens/imagens.json`.
- Roteiros anteriores às fichas (Testamento, Laudo) funcionam, mas só a protagonista ganha rosto fixo.

## O que a etapa 3 entrega

- `voz/parte_N.mp3`: narração completa da parte (MP3 24 kHz, 48 kbps).
- `voz/tempos.json`: para cada segmento, `inicio`/`fim` em segundos e a lista de `palavras` com
  `inicio`/`fim` — base das legendas e da troca de imagens na montagem.
- Avisos: parte fora de 60–90s e hook acima de 3s. Não sobrescreve `voz/` sem `--sobrescrever`.

## O que a etapa 1 entrega e confere

- `roteiro.json`: a história; cada parte tem `segmentos` (hook, cenas, cliffhanger, CTA, pergunta),
  cada um com a `cena` cuja imagem fica na tela enquanto ele é narrado (`0` = imagem própria do hook).
  Voz e montagem usam esse campo. `plano_da_virada` guarda os fatos da história (não é narrado).
- `parte_N.txt`: a narração final da parte (o que vai para o TTS), já com CTA.
- Avisos (`AVISO:`, também gravados em `roteiro.json` → `avisos`): palavras e duração estimada fora de
  170–230 / 60–90s, número de cenas, hook fraco, partes faltando, e similaridade com roteiros anteriores
  de `output/` (premissa, frases reaproveitadas, nome repetido da protagonista).
- As histórias anteriores (exceto dry-runs) entram no prompt para o modelo não repetir premissa e nomes.
- Nunca sobrescreve: mesmo título no mesmo dia vira `<data>-<slug>-2`.

## Etapa 4 — montagem (ffmpeg)

Precisa do ffmpeg (`winget install Gyan.FFmpeg`); o script acha sozinho na pasta do winget.

```powershell
python src/montar_video.py --dry-run                 # mostra as tomadas (imagem, bloco, início/fim)
python src/montar_video.py                           # monta as 3 partes da história mais recente
python src/montar_video.py --partes 1 --sobrescrever # refaz só a Parte 1
python src/montar_video.py --trilha assets/trilha/x.mp3
```

- Cada imagem fica na tela exatamente enquanto seus trechos são narrados (de `voz/tempos.json`).
- Movimento pelo `bloco` da cena (tabela de câmera da bíblia); no cliffhanger/CTA entra um punch-in
  na mesma imagem para a tomada final não ficar parada.
- Legendas de até 4 palavras, sincronizadas por palavra; o `.ass` fica em `video/` para correção à mão.
- Sem trilha por padrão. Ponha um `.mp3` livre de direitos em `assets/trilha/` ou use `--trilha`.
- Saída: `video/parte_N.mp4` (1080x1920, 30 fps) e `video/post_parte_N.txt` (legenda + hashtags do post).

## Etapa 5 — tudo de uma vez

```powershell
python src/run.py --arquetipo segredo --ate voz      # só as etapas grátis
python src/run.py --arquetipo heranca --cta B        # tudo; pergunta antes de gastar com imagem
python src/run.py --pasta output/<data>-<slug> --sim # continua uma história, gasto autorizado
```

## Checklist antes de postar

- [ ] Assistir as 3 partes inteiras **no celular**, com som: voz, legendas, rostos iguais entre cenas.
- [ ] Nenhuma imagem com texto legível, logotipo, criança ou rosto que pareça de pessoa famosa.
- [ ] `roteiro.json` → `avisos` vazio (ou cada aviso conferido e aceito).
- [ ] Ativar o rótulo de **conteúdo gerado por IA** no TikTok e no Facebook ao publicar.
- [ ] Legenda e hashtags: copiar de `video/post_parte_N.txt`.
- [ ] Música: só livre de direitos, ou adicionar um som da biblioteca do próprio app, com volume baixo.
- [ ] Parte 1 e Parte 2 no mesmo dia; Parte 3 no dia seguinte.
- [ ] Fixar um comentário com a pergunta de engajamento; anotar qual CTA (A/B) foi usado.
