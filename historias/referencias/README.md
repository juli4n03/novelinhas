# Referências — baixar vídeos para estudo

Ferramenta de pesquisa, **separada da esteira de produção** (não importa nada de `src/`). Baixa vídeos de
referência do TikTok, ou de qualquer site que o [yt-dlp](https://github.com/yt-dlp/yt-dlp) suporte, para estudar
ganchos, ritmo e estrutura. Os vídeos **nunca são repostados** e o acervo não vai para o GitHub (`.gitignore`).

É grátis: usa só o yt-dlp e o ffmpeg locais, sem API.

## Uso

Dentro de `historias/`, com o `.venv` ativo (`pip install -r requirements.txt` instala o yt-dlp):

```bash
python -m referencias.baixar "https://www.tiktok.com/@autor/video/7123456789"
python -m referencias.baixar links.txt                 # um link por linha; vazias e com # são ignoradas
python -m referencias.baixar links.txt --acervo /outra/pasta
```

No fim sai um resumo: quantos baixados, quantos pulados (já no acervo) e quantos falharam. O código de saída é 1
se algum falhou.

## O que sai

Uma pasta por vídeo em `referencias/acervo/<data>_<autor>_<id>/`:

| Arquivo | Conteúdo |
|---|---|
| `video.mp4` | melhor qualidade disponível em mp4 |
| `metadados.json` | link, autor, legenda, hashtags, duração, visualizações, curtidas, comentários, compartilhamentos, data de publicação, música (o que o site informar; o resto fica `null`) |
| `frames_gancho/` | 4 quadros por segundo dos 3 primeiros segundos (12 quadros) |
| `frames_geral/` | 1 quadro por segundo do vídeo inteiro |
| `audio.mp3` | áudio extraído, para transcrição futura (não sai se o vídeo não tiver som) |

- **Não baixa de novo:** um vídeo cujo id já tem pasta completa no acervo é pulado (só os metadados são consultados).
- **Erro não para o lote:** o link com problema vai para `acervo/erros.log` (com o traceback) e o próximo segue.
  O download acontece numa pasta temporária `.parcial_<id>`, renomeada só no fim; um download interrompido não
  deixa pasta "pela metade" que seria pulada depois.

## Teste

Sem rede: o download é simulado com um vídeo sintético gerado pelo ffmpeg.

```bash
python -m unittest referencias.test_baixar -v
```

## Problemas comuns

- **TikTok parou de baixar:** o site muda com frequência; atualize o yt-dlp (`pip install -U yt-dlp`).
- **Vídeo privado, removido ou com restrição de idade:** cai em `erros.log`; o lote segue.
- **ffmpeg não encontrado:** `brew install ffmpeg` (Mac), `winget install Gyan.FFmpeg` (Windows) ou defina `FFMPEG`.

Próximo passo (fora deste módulo): transcrição do `audio.mp3` e análise com IA.
