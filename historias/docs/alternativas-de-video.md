# Alternativas para movimento e boca sincronizada

Pesquisa de 2026-10-24 (fóruns, comparativos e páginas oficiais). Pergunta do dono: "existem diversos canais que
fazem essas animações, impossível eles pagarem esse preço". Preços de comparativos variam entre fontes: confira a
página oficial antes de gastar. Contas "por história" são minhas, com \~225 s de vídeo por história (3 × 75 s).

## O que os canais de novelinha de frutas usam

- Fluxo típico: imagem do personagem (Midjourney ou Nano Banana) → **image-to-video** (Kling, Veo) → voz
  (ElevenLabs) → montagem e legenda no CapCut. Custo citado: \~US$ 40–80 por mês.
- Quase todos usam **assinatura com créditos**, não API: Kling (\~US$ 10/mês, \~20 clipes), Hailuo (\~US$ 10–15),
  Vidu (US$ 10; "ilimitado" fora do pico por US$ 79), Dreamina/CapCut, Google AI Pro (US$ 19,99/mês, \~100 clipes
  Veo Lite de 8 s por mês no Flow).
- Os créditos grátis diários vêm com marca d'água e em geral sem uso comercial: não servem para canal monetizado.
- Boca sincronizada só aparece quando o próprio modelo gera a fala (Veo/Flow com áudio), com a voz do modelo.

## Por API (cabe na esteira em Python)

| Para quê | Opção | Preço encontrado | Por história | Observação |
| --- | --- | --- | --- | --- |
| Movimento | **`gemini-omni-1.1-flash`** (em uso) | \~US$ 0,10/s (720p) | híbrido \~US$ 8–9; tudo \~US$ 25 | mesma chave e faturamento; clipe sempre \~10 s |
| Movimento | **Vidu Q2 Pro Fast pela WaveSpeed** (**padrão desde 2026-10-24**) | US$ 0,04 por clipe + 0,01/s além do 1º (720p) | híbrido \~US$ 0,61; tudo US$ 1,65 (medido na fazenda) | clipes de 1–8 s; cadastro simples, crédito pré-pago |
| Movimento | `vidu/viduq2-pro-fast_img2video` (Model Studio, Singapura; em espera: 403 na conta) | US$ 0,016/s (720p), 0,032/s (1080p) | híbrido \~US$ 0,93; tudo \~US$ 2,88 | clipe de 1–10 s; imagem por upload temporário `oss://`; sem marca d'água |
| Movimento | Wan i2v-flash (Alibaba Model Studio) | US$ 0,015/s (480p) a 0,025/s (720p), mudo | \~US$ 3–6 com tudo animado | `wan2.6-i2v-flash` não liberado em Singapura na conta do dono (403) |
| Movimento | Seedance 1.5 Pro | \~US$ 0,012/s (480p, mudo) | \~US$ 3 | via fal.ai/Runware |
| Movimento | Kling 3.0 / Hailuo | \~US$ 0,05–0,11/s | \~US$ 11–25 | |
| Boca seguindo o **nosso** áudio | InfiniteTalk (open source, base Wan) via WaveSpeed/RunPod | \~US$ 1,80/min (480p), US$ 3,60/min (720p) | \~US$ 7 com todas as falas | sem prova em cabeça de fruta |
| Boca | Sync lipsync-2, HeyGen, OmniHuman | \~US$ 0,03–0,16/s | \~US$ 7–36 | treinados em rosto humano |

## O que não serve aqui

- **Rodar localmente**: o Mac é M3 com 16 GB; Wan, LTX e HunyuanVideo pedem GPU NVIDIA de 12–24 GB.
  Alternativa sem custo é GPU alugada/gratuita (Kaggle \~30 h/semana, RunPod a partir de \~US$ 0,34/h), com setup pesado.
- **Veo pela Gemini API**: desligado em 2026-10-22; só pelo Vertex/Agent Platform (projeto GCP próprio).

## Recomendação registrada

1. Manter o Omni (já integrado) enquanto o volume for baixo e o canal não tiver dados de retenção.
2. Se o custo pesar: testar Wan i2v-flash (\~US$ 0,40 por 3 clipes) e trocar o modelo em `animar_cenas.py`.
3. Lip-sync (InfiniteTalk, \~US$ 0,50 por um teste de 10 s) só se o formato diálogo for o escolhido; na narração
   em primeira pessoa ninguém precisa mexer a boca.

## Fontes

- [Tutorial de vídeos de frutas 2026 (Medium)](https://medium.com/@mrhotfix/making-ai-fruit-drama-videos-in-2026-the-complete-practical-tutorial-tools-workflow-b2e68e60c4b7)
- [Guia de novela de frutas (Flashloop)](https://www.flashloop.app/blog/how-to-make-ai-fruit-drama-videos)
- [Dreamina: fruit drama](https://dreamina.capcut.com/ai-video/ai-fruit-drama)
- [Geradores de vídeo baratos (Higgsfield)](https://higgsfield.ai/blog/best-affordable-ai-video-generators)
- [Planos "ilimitados" (Higgsfield)](https://higgsfield.ai/blog/best-unlimited-ai-video-generators)
- [Preço de vídeo por API, out/2026 (Developers Digest)](https://www.developersdigest.tech/blog/image-video-generation-api-pricing-2026)
- [APIs de vídeo mais baratas (Atlas Cloud)](https://www.atlascloud.ai/blog/tips/cheapest-ai-video-generation-api-2026)
- [Image-to-video comparado (OpenRouter)](https://openrouter.ai/blog/insights/image-to-video-models-compared/)
- [InfiniteTalk no RunPod](https://docs.runpod.io/public-endpoints/models/infinitetalk)
- [InfiniteTalk Multi (WaveSpeed)](https://wavespeed.ai/models/wavespeed-ai/infinitetalk/multi)
- [APIs de lip-sync (Versely)](https://www.versely.studio/blog/best-lip-sync-api-2026)
- [Lip-sync comparado (Crazyrouter)](https://crazyrouter.com/en/blog/ai-lip-sync-tools-comparison-may-2026-apis-avatars-dubbing)
- [Modelos de vídeo open source (Thunder Compute)](https://www.thundercompute.com/blog/best-open-source-ai-video-generation-models)
- [Créditos do Flow por plano (veopricing)](https://www.veopricing.com/veo-flow-credits-calculator/)
- [Preços da Gemini API](https://ai.google.dev/gemini-api/docs/pricing) · [Veo na Gemini API](https://ai.google.dev/gemini-api/docs/veo) · [Gemini Omni Flash](https://ai.google.dev/gemini-api/docs/omni)
