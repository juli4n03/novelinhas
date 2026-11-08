# Teste de lip-sync em personagem-fruta 3D (voz e vídeo separados)

Experimento isolado (fora da esteira). O **mesmo áudio** da fala da sogra vai para todas as rotas, para comparar só
a boca. Tudo editável em `config.yaml`.

- **Áudio:** Gemini TTS da esteira (`gerar_voz.sintetizar_gemini`), voz fixa pelo nome — a da sogra na bíblia
  (`Gacrux`, seção "Vozes do diálogo (Gemini TTS)"). Grátis (free tier na chave de texto), gerado uma vez só.
- **Imagens (9:16, 720x1280):** img1 = a referência da Dona Pimenta do teste anterior, recortada; img2 = variação
  com a boca bem visível, gerada pela função de imagem da esteira (`gerar_imagens.gerar_imagem`, US$ 0,034).
- **Rota G:** `wavespeed-ai/infinitetalk` 480p (imagem + áudio → vídeo falando). US$ 0,03/s, mínimo 3 s.
- **Rota H:** `wavespeed-ai/wan-2.2/i2v-480p` sem áudio (5 ou 8 s; a menor que cubra a fala; US$ 0,15/0,24) →
  vídeo cortado na duração do áudio → `bytedance/latentsync` (US$ 0,03/s de áudio, mínimo 3 s). O Kling LipSync
  (`kwaivgi/kling-lipsync/audio-to-video`) fica como opção (`lipsync: kling`); ele só aceita vídeo de 720p a 1080p,
  então o vídeo do Wan é ampliado para 720x1280 antes.
- **Referência sem custo:** os 2 takes do MiniMax H3 do teste anterior (voz própria do modelo).

## Rodar (de dentro de `historias/`)

```bash
cd historias
.venv/bin/python ../experimentos/teste_lipsync/testar_lipsync.py --audio     # gera a fala uma vez (grátis)
.venv/bin/python ../experimentos/teste_lipsync/testar_lipsync.py --dry-run   # valida e mostra o custo
.venv/bin/python ../experimentos/teste_lipsync/testar_lipsync.py --drive     # pede confirmação, gera, copia ao Drive
```

Saídas em `resultados/` (fora do git): `fala.wav`, `img1_9x16.jpg`, `img2_9x16.jpg`, `G_img1.mp4`, `G_img2.mp4`,
`H_img1.mp4`, `H_img2.mp4` (e o vídeo do Wan sem áudio, em cache), `relatorio.csv`, `sequencia.mp4` (todos os clipes
e as referências H3, com som e rótulo), `log.txt`. `--drive` copia para `Novelinhas/testes_lipsync/<data_hora>/`.

## Resultado (2026-11-08)

Ver `resultados/LEIAME.md` (cópia no Drive em `testes_lipsync/2026-11-08_1226/`): 4/4 clipes, custo real US$ 1,35
(= estimativa), a boca segue o áudio nas duas rotas; G (InfiniteTalk) mais barato e estável, H (Wan + LatentSync)
permite dirigir a expressão pelo prompt; a medida automática de boca não serve para personagem 3D (dentes claros).
