# Teste de modelos de vídeo com áudio nativo

Experimento isolado (fora da esteira) para comparar a **fala em PT-BR e a sincronia labial** de modelos
image-to-video com áudio nativo, todos via WaveSpeed, antes de decidir se a esteira troca de modelo.

Mesma imagem, mesmo prompt e mesma fala em todos; 2 tentativas por modelo; 6 s, 9:16, 720p (768p no H3).
Tudo editável em `config.yaml` (imagem, fala, tom, modelos, preços com a fonte, teto).

| Modelo | ID na WaveSpeed | Áudio | US$/s usado na estimativa |
|---|---|---|---|
| Veo 3.1 Lite | `google/veo3.1-lite/image-to-video` | sempre ligado | 0,05 (720p) |
| Kling 3.0 std | `kwaivgi/kling-v3.0-std/image-to-video` | `sound=true` (×1,5) | 0,126 |
| Seedance 2.0 Fast | `bytedance/seedance-2.0-fast/image-to-video` | `generate_audio=true` | 0,20 (720p; maior valor da página) |
| MiniMax H3 open-weights | `wavespeed-ai/minimax-h3/image-to-video` | sempre ligado | 0,08 (768p) |

Preços lidos nas páginas dos modelos em 2026-11-07 (URL em `config.yaml`); a WaveSpeed avisa que podem mudar.

## Rodar (de dentro de `historias/`, com o `.venv` da esteira)

```bash
cd historias
.venv/bin/python ../experimentos/teste_modelos_video/testar_modelos.py --dry-run   # não gasta
.venv/bin/python ../experimentos/teste_modelos_video/testar_modelos.py             # pede confirmação
.venv/bin/python ../experimentos/teste_modelos_video/testar_modelos.py --drive     # e copia para o Drive
```

- `--dry-run`: recorta a imagem para 9:16 (720x1280) e confere a proporção, valida o config, mostra o prompt, os
  parâmetros de cada modelo e o custo; para se passar do teto. Não envia nada.
- Teste real: mostra o custo e pergunta antes de gastar (`--sim` pula a pergunta; o teto continua valendo).
  As 8 tentativas rodam em paralelo (4 por vez); cada uma faz polling com timeout (`espera_max_min`) e uma falha
  não derruba as outras. Tentativa que já tem `.mp4` não é gerada de novo.
- Chave: `WAVESPEED_API_KEY` em `historias/.env` (fora do git). Numa worktree do Claude Code, o script também lê o
  `.env` do checkout principal.

## Saídas (`resultados/`, fora do git)

- `<modelo>_take<N>.mp4` — os clipes como vieram.
- `relatorio.csv` — modelo, take, duração pedida e real, resolução, custo estimado, tempo de geração, status/erro.
- `grade.mp4` — os clipes lado a lado (4 por linha) com o nome do modelo, **sem som** (8 vozes juntas não dão para
  julgar).
- `sequencia.mp4` — os mesmos clipes um depois do outro, **com som**, com o nome na tela: é este que mostra a boca.
- `log.txt` — o que aconteceu, com hora.
- `--drive`: a esteira não tem upload automático (o Drive é copiado pela pasta do Drive para Desktop); o script
  copia `resultados/` para `Novelinhas/testes_modelos_video/<data_hora>/`.
