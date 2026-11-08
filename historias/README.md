# Histórias que Ninguém Conta — esteira de produção

Pipeline em Python que transforma um arquétipo em vídeos prontos para postar.

```
bible.md             -> regras do canal (lido pelo gerador de roteiro)
config.yaml          -> modo de animação (atual | lipsync), teto em US$ por história, alvo de falas em cena, lip-sync
src/gerar_roteiro.py -> etapa 1: roteiro em 2 partes com ironia dramática (Claude Opus 5.5 + Gemini Flash)
src/gerar_imagens.py -> etapa 2: uma imagem por cena + hook, rosto fixo por referência (PAGO)
src/animar_cenas.py  -> etapa 2b (opcional): clipes curtos image-to-video (PAGO; WaveSpeed ~US$ 0,07 por clipe de 4 s)
src/lipsync_cenas.py -> etapa 2c (modo lipsync): boca sincronizada nas falas em cena (PAGO; InfiniteTalk 480p US$ 0,03/s)
src/gerar_voz.py     -> etapa 3: voz pt-BR (narração: edge-tts; diálogo: Gemini TTS por personagem; grátis)
src/montar_video.py  -> etapa 4: enquadramentos, cortes, trilha, efeitos, legendas e cartela (ffmpeg)
src/run.py           -> etapa 5: roda tudo em sequência (roteiro -> voz -> imagens -> [animar | lipsync] -> vídeo)
src/relatorio_custos.py -> relatório por história: custo por etapa, falas por tipo, lip-sync ok/cache/falha
src/gerar_trilhas.py -> uma vez: biblioteca de trilhas por clima com Lyria (PAGO, ~US$ 0,08 cada)
output/<data>-<slug>/ -> tudo que a esteira produz para uma história
docs/                -> histórico (historico.md), movimento nas cenas e alternativas de vídeo
```

## Setup (uma vez)

### macOS

```bash
brew install python@3.13 ffmpeg            # ffmpeg é necessário para voz (diálogo) e montagem
git clone https://github.com/juli4n03/novelinhas.git && cd novelinhas/historias
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                       # e preencha as chaves (ver abaixo)
```

Sem Homebrew (ou sem senha de administrador): baixe o build estático arm64 assinado de `ffmpeg` e `ffprobe`
em https://ffmpeg.martin-riedl.de e coloque os dois em `~/.local/bin` (precisa estar no `PATH`); a esteira
exige ffmpeg 7 ou mais novo e o `ffprobe` na mesma pasta. A legenda usa a fonte Arial Black, que já vem no macOS. As histórias geradas (`output/`) não vão para o git:
estão no Google Drive em `Meu Drive/Projetos/Novelinhas/historias/` (no Mac, dentro de
`~/Library/CloudStorage/GoogleDrive-<sua conta>/`). Para continuar uma história, copie a pasta dela
para `historias/output/`.

### Windows

PowerShell, dentro de `historias/`:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env           # e preencha as chaves (ver abaixo)
winget install Gyan.FFmpeg
```

### Chaves (`.env`, nunca vai para o git)

- `GEMINI_API_KEY`: chave de um projeto **sem** faturamento (texto, voz do diálogo e checagens ficam grátis).
- `GEMINI_API_KEY_IMAGEM`: chave do projeto **com** faturamento (imagens e trilhas, pagos).
- Crie/copie as duas em https://aistudio.google.com/api-keys.
- Limite medido do Gemini TTS (voz do diálogo): **100 chamadas por dia**, zera à meia-noite do Pacífico (\~4–5 h
  em Brasília). Uma história de diálogo gasta \~54 falas + refações. Se acabar, `gerar_voz.py` avisa quanto falta
  e as falas prontas ficam em `voz/falas/`; rode de novo com `--sobrescrever` para continuar.

## Rodar

```powershell
python src/gerar_roteiro.py --arquetipo sogra            # gera com a API
python src/gerar_roteiro.py --arquetipo heranca --cta B  # testa o CTA alternativo
python src/gerar_roteiro.py --arquetipo segredo --dry-run
python src/gerar_roteiro.py --arquetipo sogra --tema frutas --inspiracao docs/inspiracoes/a-vergonha-da-sogra.md

python src/gerar_voz.py --amostras                        # uma amostra por voz do elenco em assets/vozes/
python src/gerar_voz.py                                   # voz do roteiro mais recente
python src/gerar_voz.py --pasta output/<data>-<slug>      # de uma história específica
python src/gerar_voz.py --voz pt-BR-ThalitaMultilingualNeural --velocidade +5%   # troca só a narradora
```

- `--inspiracao`: um `.md` com as batidas de um vídeo de referência (em `docs/inspiracoes/`). O modelo usa a
  estrutura e o tipo de virada, com fatos, objetos e falas próprios (nada de enredo reconhecível).
- **Vozes por personagem** (formato narração): a protagonista narra e os outros personagens têm falas curtas com a
  própria voz. As falas saem no Gemini TTS (voz por papel em "Vozes do diálogo (Gemini TTS)", cache em
  `voz/falas/`; `--falas-edge` ou cota esgotada → elenco edge-tts de "Vozes (elenco fixo)"); a cor da etiqueta
  com o nome de quem fala, em "Cores das falas". Para ajustar um timbre, mude a bíblia e rode `--amostras` de novo:
  `assets/vozes/amostra_<papel>.mp3` (mesma frase em todas) e `amostras_todas.mp3` (as 9 em sequência).
- O roteiro marca com `[FALA]` onde cada fala entra na narração da cena; `roteiro.json` → `segmentos` traz
  `falante` em todos os trechos. Avisos: fala com mais de 12 palavras, duas falas seguidas, mais de 30% da parte em
  fala, falante sem voz ou fora do elenco, quem fala fora da imagem.
- Na voz: o silêncio que o TTS põe em volta de cada trecho é cortado (narração pelos tempos das palavras; fala
  pela energia) e as emendas têm pausa fixa: 0,25 s entre frases, 0,35 s na troca de voz, 0,6 s antes do
  cliffhanger. O patriarca sai marcado `efeito: "gravacao"` (eco e passa-baixa na montagem). `tempos.json` traz
  `falante`, palavras/s e F0 mediano por falante; AVISO quando o tom de uma fala fica a menos de 15% da narradora.

Voz da narradora e velocidade podem ir em `TTS_VOZ` / `TTS_VELOCIDADE` no `.env` (o padrão é a `protagonista` da
bíblia). Se mudar, remeça as palavras por segundo (o `tempos.json` traz `palavras_por_segundo`) e atualize
`PALAVRAS_POR_SEGUNDO` em `gerar_roteiro.py` — os limites de duração dependem dele.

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
- Estilo de render (animação 3D estilizada desde 2026-10-23) vive na `bible.md`, seção "Estilo de render": o sufixo
  `cena` fecha todo prompt de cena e o `referencia` fecha o das referências (tema frutas: `cena_frutas`,
  `referencia_frutas`). `--referencias` grava `estilo.txt` na pasta de referências do tema com o sufixo usado;
  se a bíblia mudar, o script avisa para apagar a pasta e gerar de novo (referência realista + cena 3D = elenco misto).
- Migração do elenco humano para 3D (Mac: `rm assets/personagens/*.jpg`; Windows: `del assets\personagens\*.jpg`)
  → `--referencias` (~US$ 0,27) → revisar os 8 retratos → roteiro novo. Histórias antigas guardam
  `estilo_render` no `roteiro.json` (as anteriores a ele não têm o campo) e saem no estilo em que foram escritas.
- Saída: `imagens/parte_N/cena_00.png` (hook), `cena_01.png`... e `imagens/imagens.json`.
- Roteiros anteriores às fichas (Testamento, Laudo) funcionam, mas só a protagonista ganha rosto fixo.

## Etapa 2b — animar cenas (opcional, custa dinheiro)

Image-to-video: a imagem da cena vira o primeiro quadro de um clipe **curto** em que os personagens se mexem. O custo
cai gerando menos segundos: clipe = min(tempo da cena na tela, `ANIMAR_MAX_SEG`, padrão 5 s), na menor duração que
o modelo aceita e que cubra esse alvo. Se a cena fica mais tempo na tela, a montagem segura o último quadro sob o
mesmo Ken Burns das imagens, sem corte visível.

- `--modo hibrido` (padrão): hook, 1ª virada com personagem e a cena do cliffhanger/desfecho de cada parte.
- `--modo tudo`: todas as cenas com personagem, **menos as de contexto** (plano de ambiente fica com imagem +
  Ken Burns). `--cenas P:C` escolhe cenas avulsas.
- `--boomerang`: em cenas de escalada/contexto, um clipe de metade do tempo tocado em vai-e-volta (4 s cobrem 8 s
  de tela, mesmo custo). Nunca em hook, virada ou cliffhanger. O clipe da API fica em `cena_XX_original.mp4`.
- Só cenas com personagem: no close de um objeto o modelo inventa uma pessoa (regra da bíblia).

Fornecedor em `ANIMAR_PROVIDER` e modelo em `ANIMAR_MODEL` no `.env` (ou `--provedor`/`--modelo`):

| `ANIMAR_PROVIDER` | Modelo padrão | Durações | Preço (720p) | Fazenda: híbrido / tudo | Estado (2026-10-24) |
|---|---|---|---|---|---|
| **`wavespeed`** (padrão) | `vidu/q2-pro/image-to-video-fast` | 1–8 s | US$ 0,04 por clipe + 0,01/s além do 1º | **US$ 0,61** / **1,65** (1,57 com `--boomerang`) | em uso: fazenda animada (21 clipes) |
| `dashscope` | `vidu/viduq2-pro-fast_img2video` | 1–10 s | US$ 0,016/s | 0,59 / 1,63 | em espera: 403 `AccessDenied.Unpurchased` |
| `veo` | `veo-3.1-lite-generate-preview` | 4, 6 ou 8 s | US$ 0,05/s | 2,10 / 6,00 (teto 4 s: 1,60 / 4,20) | fora: 404 "no longer available" |
| `omni` | `gemini-omni-1.1-flash` | sempre \~10 s | \~US$ 1,02/clipe | 8,12 / \~24 | funciona, mas caro |

```bash
python src/animar_cenas.py --pasta output/<data>-<slug> --dry-run             # plano, custo e tabela por modo
python src/animar_cenas.py --pasta output/<data>-<slug> --cenas 1:0 --sim    # um clipe de teste
python src/animar_cenas.py --pasta output/<data>-<slug> --modo tudo          # gera (pede confirmação)
python src/montar_video.py --pasta output/<data>-<slug> --sobrescrever        # remonta com os clipes
python src/run.py --pasta output/<data>-<slug> --animar tudo --sim           # dentro da esteira
```

- Prompt = `prompt_imagem` da cena + direção do bloco (seção "Movimento por bloco" da bíblia) + regra do tema
  (`frutas`: a cabeça é a fruta, sem humanos).
- Saída: `clipes/parte_N/cena_XX.mp4` e `clipes/clipes.json` (modelo, duração pedida, duração real, custo). Nunca
  refaz. `--saida` grava em outra pasta e `montar_video.py --clipes <pasta> --saida <pasta>` monta a partir dela,
  para comparar fornecedores sem apagar nada.
- Revise cada clipe (folha de quadros). Clipe ruim: apague o `.mp4` (a cena volta ao Ken Burns) e marque
  `descartado` no `clipes.json`; para tentar de novo, rode `--cenas PARTE:CENA`.
- Toda chamada imprime o custo estimado e pede confirmação (`--sim` pula).

### WaveSpeed (padrão)

1. Conta em https://wavespeed.ai, crédito pré-pago (Billing / Top up) e uma API key (API Keys).
2. No `.env`: `WAVESPEED_API_KEY=<chave>`.
3. A esteira sobe a imagem (`/api/v3/media/upload/binary`), cria a tarefa (`bgm: false`, sem música), consulta a cada
   3 s e baixa o MP4 sem mandar a chave. Clipe 9:16 de 720p, 24 fps, sem som e, no teste, sem marca d'água.

### Model Studio (Alibaba): Vidu e Wan (em espera)

1. Conta em https://www.alibabacloud.com (internacional), **Model Studio** na região **Singapura**, serviço ativado
   (pagamento por uso, com meio de pagamento) e uma **API key** (`sk-…`, do Model Studio; não é a AccessKey `LTAI…`).
2. No `.env`: `DASHSCOPE_API_KEY=<chave>`. Se o console mostrar um **Workspace ID**, coloque também
   `DASHSCOPE_WORKSPACE=<id>` (endereço `https://<id>.ap-southeast-1.maas.aliyuncs.com`); sem ele a esteira usa
   `https://dashscope-intl.aliyuncs.com`. `DASHSCOPE_BASE_URL` força outro endereço.
3. Para comparar modelos sem apagar nada, gere e monte em outras pastas:

```bash
python src/animar_cenas.py --pasta output/<data>-<slug> --saida clipes_vidu --dry-run
python src/animar_cenas.py --pasta output/<data>-<slug> --saida clipes_vidu
python src/montar_video.py --pasta output/<data>-<slug> --clipes clipes_vidu --saida video_vidu
```

- **Vidu** (`viduq2-pro-fast`): duração de 1 a 10 s (a cena final, de 17–20 s, segura o último quadro depois de
  10 s); proporção segue a imagem (as nossas são 9:16); `watermark: false` enviado explícito ("Generated by AI" só
  com `true`; a marca d'água não muda o preço, que depende só de duração e resolução); 24 fps; prompt até 5.000
  caracteres; sem prompt negativo documentado. A API só aceita a imagem por URL: a esteira faz o **upload
  temporário** do Model Studio (`/api/v1/uploads?action=getPolicy`, arquivo apagado em 48 h) e manda `oss://…` com o
  cabeçalho `X-DashScope-OssResourceResolve: enable`.
- **Wan** (`wan2.6-i2v-flash`): imagem como data URI, `audio: false`, prompt negativo (itens `negativo` e
  `negativo_frutas` da seção "Movimento por bloco" da bíblia).
- A chamada é assíncrona: cria a tarefa, consulta a cada 15 s e baixa o MP4 (o link vale 24 h).
- `DASHSCOPE_BASE_URL` pode ir como o console mostra (`https://dashscope-intl.aliyuncs.com/api/v1`): o `/api/v1`
  final é ignorado.
- `403 AccessDenied.Unpurchased` ("Access to model denied"): a chave vale, mas o modelo não está liberado na conta.
  No console do Model Studio (Singapura), ative o serviço (pagamento por uso, com meio de pagamento cadastrado) e
  confira se o modelo aparece liberado na lista. O `wan2.6-i2v-flash` não está disponível em Singapura na conta do
  dono (2026-10-24).
- Para usar: `ANIMAR_PROVIDER=dashscope` no `.env` (e `ANIMAR_MODEL`, se não for o Vidu).

## Etapa 1b — plano a plano (experimental)

Transforma partes prontas (roteiro + voz) num plano gerado por frase, no ritmo das referências: cada plano tem
enquadramento e ação próprios (o Gemini de texto dirige, free tier) e vira imagem + clipe. Sai uma história
derivada `output/<história>-planos/`; a original fica intacta.

```bash
python src/gerar_planos.py --pasta output/<história> --partes 1 --dry-run   # planos pelos tempos da voz
python src/gerar_planos.py --pasta output/<história> --partes 1             # direção dos planos (Gemini)
python src/gerar_imagens.py --pasta output/<história>-planos                 # 1 imagem por plano (pago)
python src/animar_cenas.py --pasta output/<história>-planos --cenas 1:0 1:1 ... --max-seg 8   # 1 clipe por plano
python src/montar_video.py --pasta output/<história>-planos --sem-rostos     # sem closes por recorte
```

- Frase de até 6 s = 1 plano; mais longa vira 2 (na pausa entre palavras); o hook vira ação + close aos 2,5 s; o CTA
  fica no plano do cliffhanger.
- História feita com elenco antigo: `--bible <bíblia daquela época>` (fichas) e as referências antigas no
  `gerar_imagens`. As fichas usadas ficam em `roteiro.json` → `fichas_elenco`.
- Teste na Parte 1 da Dona Pimenta (2026-10-25): 18 planos, 17 clipes, US$ 1,88; 2% de quadros parados (v3: 6%).

## O que a etapa 3 entrega

- `voz/parte_N.mp3`: narração completa da parte (MP3 24 kHz, 48 kbps).
- `voz/tempos.json`: para cada segmento, `inicio`/`fim` em segundos e a lista de `palavras` com
  `inicio`/`fim` — base das legendas e da troca de imagens na montagem.
- Avisos: parte fora de 60–90s e hook acima de 3s. Não sobrescreve `voz/` sem `--sobrescrever`.

## O que a etapa 1 entrega e confere

- **Motor: ironia dramática** (desde 2026-11-08; o motor de mistério anterior está na tag git `biblia-misterio-v1`).
  O público sabe o segredo da protagonista nos primeiros ~10 s por um aparte; a Parte 1 é uma escada de 3
  humilhações com uma "fala-cova" (a vilã zomba exatamente da verdade escondida) e termina num aparte falado com o
  gatilho anunciado; a Parte 2 paga cada vilão com a própria fala. **2 partes de 75–100 s**, 20–28 falas por parte,
  no máximo 4 personagens falando e 1 valor em dinheiro. Cada fala tem tipo: `[EM CENA]` (quem fala aparece; ~60%,
  `alvo_fala_em_cena` no `config.yaml`), `[CONTRAPLANO: QUEM_REAGE]` (a imagem mostra quem ouve) e `[APARTE]` (a
  protagonista fala com o público). Régua: seções "Motor da história", "Estrutura", "Simplicidade" e "Formato
  diálogo" da bíblia; os avisos de texto conferem contagem, tipos, apartes e falantes.
- **Roteiro em etapas** (padrão desde 2026-10-26): esqueleto (segredo do público, escada, fala-cova, gatilho,
  pagamentos) → texto puro → revisão crítica com reescrita, no modelo de escrita (padrão `claude-opus-5-5` pelo
  `claude -p` da assinatura; reserva `GEMINI_MODEL_ESCRITA`, padrão `gemini-pro-latest`) → conversão para o JSON da
  esteira no modelo rápido
  (`GEMINI_MODEL`). A régua é a seção "Regras de escrita" da bíblia. Os textos de cada etapa ficam em
  `roteiro_etapas/` (`esqueleto.json`, `texto_v1.md`, `revisao.md` = crítica do editor, `texto_final.md`).
  `--direto` gera num prompt só (como antes); `--esqueleto <pasta>/roteiro_etapas/esqueleto.json` reaproveita um
  esqueleto (ex.: a mesma história nos dois formatos).
  O Claude precisa do Claude Code instalado e logado (`claude auth login`) na máquina que roda a esteira; gasta a
  cota do Max, sem chave de API, ~10–14 min por história. Sem login (ou se a cota acabar no meio), a etapa segue no
  Gemini com `AVISO`. `--modelo-escrita gemini-pro-latest` (ou `MODELO_ESCRITA` no `.env`) força o Gemini.
  Avisos de escrita do diálogo: parte que abre com cartela, Parte 1 que rebobina, cartela que narra ação, emoção com
  gesto e mais de 2 valores em dinheiro na história.

- `roteiro.json`: a história; cada parte tem `segmentos` (hook, cenas, cliffhanger, CTA, pergunta),
  cada um com a `cena` cuja imagem fica na tela enquanto ele é narrado (`0` = imagem própria do hook).
  Voz e montagem usam esse campo. `plano_da_virada` guarda os fatos da história (não é narrado).
- `parte_N.txt`: a narração final da parte (o que vai para o TTS), já com CTA.
- Avisos (`AVISO:`, também gravados em `roteiro.json` → `avisos`): palavras e duração estimada fora de
  170–230 / 60–90s, número de cenas, hook fraco, partes faltando, e similaridade com roteiros anteriores
  de `output/` (premissa, frases reaproveitadas, nome repetido da protagonista). Escrita: frase proibida (clichê de
  sentimento, lista na bíblia), gancho final que anuncia ou que fica na voz da protagonista, nome fora do elenco do
  esqueleto e conversão que mudou o texto aprovado.
- As histórias anteriores (exceto dry-runs) entram no prompt para o modelo não repetir premissa e nomes.
- Nunca sobrescreve: mesmo título no mesmo dia vira `<data>-<slug>-2`.

## Formatos e temas

| | Opção | O que muda |
|---|---|---|
| `--formato narracao` (padrão) | 1ª pessoa, uma narradora (edge-tts) | CTA falado; ~9 imagens por parte |
| `--formato dialogo` | só falas, uma voz por personagem (Gemini TTS, free tier) | uma fala por cena; CTA vira cartela; plano e contraplano com reuso de imagem (~9-12 imagens por parte) |
| `--tema realista` (padrão) | fichas "Fichas visuais" da bíblia, refs em `assets/personagens/` | elenco humano em 3D estilizado (o id ficou `realista` por compatibilidade) |
| `--tema frutas` | fichas "Fichas visuais frutas" (Chuchu, Dona Pimenta...), refs em `assets/personagens/frutas/` | elenco fixo, nomes de fruta |

```powershell
python src/run.py --arquetipo sogra --formato dialogo --tema frutas --ate voz   # grátis: roteiro + vozes
python src/gerar_imagens.py --referencias --tema frutas                         # uma vez (~US$ 0,27)
python src/run.py --pasta output/<data>-<slug> --sim                             # imagens + vídeo
```

`formato` e `tema` ficam gravados no `roteiro.json`; as etapas seguintes leem de lá. Vozes por papel:
seção "Vozes" da bíblia. O Gemini TTS fala devagar com emoção (~1,5 palavra/s): por isso o diálogo
tem 110–150 palavras por parte.

## Etapa 2c — lip-sync (modo lipsync, custa dinheiro)

Liga com `modo_animacao: lipsync` no `config.yaml` (o padrão `atual` não muda nada). Só formato diálogo.

```powershell
python src/lipsync_cenas.py --pasta output/<data>-<slug> --dry-run            # grupos, custo e teto; não gasta
python src/lipsync_cenas.py --pasta output/<data>-<slug> --limite 1           # piloto: 1 grupo (pede confirmação)
python src/run.py --arquetipo sogra --tema frutas                              # esteira inteira no modo lipsync
python src/relatorio_custos.py --pasta output/<data>-<slug>                   # relatorio_custos.csv
```

- Falas `em_cena` e `aparte` viram clipe do InfiniteTalk (WaveSpeed, 480p, US$ 0,03/s, mínimo 3 s por clipe);
  falas seguidas do mesmo personagem na mesma imagem saem num clipe só. `contraplano` fica na imagem de quem reage
  com zoom/pan e a voz por cima; cartela e transição, zoom/pan.
- Cache: o clipe se chama pelo hash de imagem + áudio + parâmetros (`lipsync/<chave>.mp4`); clipe pronto nunca é
  refeito. Índice e custos (estimado e real, pela diferença do saldo) em `lipsync/lipsync.json`.
- Antes de gastar, o `run.py` mostra uma estimativa única (imagens + lip-sync) e para se passar do
  `teto_usd_historia` (padrão US$ 8); uma confirmação só, e `--sim` dispensa a pergunta (o teto continua valendo).
- Falha (tempo esgotado, erro depois de `tentativas`) não para a esteira: o grupo volta ao zoom/pan e entra na
  contagem do relatório. Saída final 1080x1920.
- `NOVELINHAS_CONFIG=<arquivo>` usa outro config (ex.: testar o modo lipsync sem mexer no padrão).

## Etapa 4 — montagem (ffmpeg)

Precisa do ffmpeg (`winget install Gyan.FFmpeg`); o script acha sozinho na pasta do winget.

```powershell
python src/montar_video.py --dry-run                 # mostra os enquadramentos (aberto/close, corte/flash)
python src/montar_video.py                           # monta as partes da história mais recente
python src/montar_video.py --partes 1 --sobrescrever # refaz só a Parte 1
python src/montar_video.py --sem-rostos              # não chama o Gemini (close no centro)
```

- Ritmo: planos de 1,5 a 4 s alternando aberto e close no rosto, também nas cenas animadas. Troca de falante
  sempre abre plano novo; os outros cortes caem na pausa entre palavras mais próxima; o plano em que começa uma
  fala fica aberto (quem fala está na imagem). Os rostos são localizados pelo Gemini (grátis) e guardados em
  `imagens/rostos.json`.
- Gancho (regras de hook da bíblia): efeito de impacto em 0 s, corte para o close até 2,5 s (na pausa entre
  palavras), legenda de no máximo 2 palavras no hook e a `pergunta_tela` do roteiro no alto da tela nos 3
  primeiros segundos. Valores na seção "Preset de edição" da bíblia.
- Cena animada com fala: o clipe fica parado no 1º quadro (com o Ken Burns) e anda 0,2 s antes da fala, para a
  boca mexer enquanto o personagem fala.
- Corte seco quando muda a imagem; flash branco curto quando muda o bloco da história.
- Movimento pelo `bloco` da cena (tabela de câmera da bíblia).
- Som: trilha por clima (`assets/trilha/`, troca conforme o bloco, abaixa sob a voz), whoosh na mudança
  de bloco e impacto na virada e no final (`assets/sfx/`, sintetizados), tudo normalizado em -14 LUFS com
  limitador de pico (-1,5 dBTP); a trilha volta em 250 ms depois da voz.
- Legendas de até 3 palavras em Arial Black 100 com contorno 9, sincronizadas por palavra; na fala, etiqueta
  pequena com o nome na cor do personagem acima da legenda. Valores na seção "Preset de edição" da bíblia; o
  `.ass` fica em `video/`.
- Cartela final: último quadro congelado em preto e branco + "CONTINUA... PARTE N NO PERFIL" (ou "FIM").
  Partes curtas ganham tempo na última imagem para passar de 61s (mínimo para monetizar).
- Saída: `video/parte_N.mp4` (1080x1920, 30 fps) e `video/post_parte_N.txt` (legenda + hashtags do post).

## Etapa 5 — tudo de uma vez

```powershell
python src/run.py --arquetipo segredo --ate voz      # só as etapas grátis
python src/run.py --arquetipo heranca --cta B        # tudo; pergunta antes de gastar com imagem
python src/run.py --pasta output/<data>-<slug> --sim # continua uma história, gasto autorizado
```

## Checklist antes de postar

- [ ] Assistir as partes inteiras **no celular**, com som: voz, legendas, rostos iguais entre cenas.
- [ ] Nenhuma imagem com texto legível, logotipo, criança ou rosto que pareça de pessoa famosa.
- [ ] `roteiro.json` → `avisos` vazio (ou cada aviso conferido e aceito).
- [ ] Ativar o rótulo de **conteúdo gerado por IA** no TikTok e no Facebook ao publicar.
- [ ] Legenda e hashtags: copiar de `video/post_parte_N.txt`.
- [ ] Música: a trilha já vem no vídeo (Lyria, gerada para o canal). Não somar som do app por cima.
- [ ] Histórias novas têm 2 partes (ironia dramática); as antigas, 3 (Parte 3 no dia seguinte).
- [ ] Fixar um comentário com a pergunta de engajamento; anotar qual CTA (A/B) foi usado.
