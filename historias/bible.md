# Bíblia do canal — Histórias que Ninguém Conta

Este arquivo é lido pelo gerador de roteiros como contexto fixo. Tudo que mudar aqui muda o que a IA escreve.
As listas com `identificador` (fichas, tipos de justiça, estilo de render, trilhas) também são lidas pelo código: mantenha o formato
`- \`id\` — Nome (...):` e o prompt entre aspas na linha de baixo.

## Identidade

- Nome: Histórias que Ninguém Conta
- Plataformas: TikTok e Facebook (Reels), formato 9:16, 1080x1920
- Idioma: português do Brasil, coloquial, direto, sem gíria datada
- Formato `narracao`: primeira pessoa ("eu"), voz feminina, tom de confidência (como quem conta um segredo para uma amiga)
- Formato `dialogo`: sem narradora; a história é contada só pelas falas dos personagens, cada um com sua voz (seção "Formato diálogo")
- Público: mulheres 35+, interior e periferia do Brasil, consumidoras de novela

## Protagonista (fixa)

Mulher de 35 a 45 anos, do interior, trabalhadora, subestimada pela família pela aparência ou pela condição, mas com um valor ou poder escondido que o público conhece desde o primeiro segundo ("Motor da história"). Cabelo castanho preso, pele morena, expressão cansada mas firme. O nome muda a cada história; o rosto é sempre o mesmo. A ficha visual dela é a `protagonista`, abaixo.

## Estilo de render (fixo)

O canal é **animação 3D estilizada** (cara de filme de animação: personagens expressivos, proporções levemente caricatas, iluminação suave e volumétrica, texturas detalhadas). Nunca fotorrealista. Os sufixos abaixo são lidos pelo código: o de `cena` fecha todo prompt de imagem de cena (hook e cenas); o de `referencia` fecha o prompt das imagens de referência dos personagens. O tema `frutas` usa `cena_frutas` e `referencia_frutas`. Mudou um sufixo de referência? Apague as referências daquele tema (`assets/personagens/*` ou `assets/personagens/frutas/*`) e gere de novo, senão as cenas novas puxam o rosto antigo.

- `cena` — Sufixo de toda imagem de cena (tema realista, elenco humano):
  "vertical 9:16, 3D animated film still, stylized expressive characters in the style of a modern animated feature film, soft volumetric lighting, warm color grade, detailed textures, shallow depth of field, no text, no logos, no signs or banners"
- `referencia` — Sufixo das imagens de referência dos personagens (tema realista, elenco humano):
  "character reference portrait, waist-up, facing the camera, neutral pose, plain light gray background, soft even studio light, 3D animated film style, stylized expressive character in the style of a modern animated feature film, detailed textures, no text, no logos"
- `cena_frutas` — Sufixo de toda imagem de cena (tema frutas):
  "vertical 9:16, still from a high-quality 3D animated feature film, warm cinematic lighting, every character and background figure is an anthropomorphic fruit or vegetable, no human beings, no human hands, no human faces, no children, no text, no logos, no signs or banners"
- `referencia_frutas` — Sufixo das imagens de referência dos personagens (tema frutas):
  "character reference sheet portrait, waist-up, facing the camera, plain light gray background, soft even studio light, high-quality 3D animated feature film render, no text, no logos"

Motivos da escolha (2026-10-23): personagem 3D estilizado fica mais consistente entre cenas do que rosto fotorrealista, é inequivocamente sintético (menos risco com a política de "parece pessoa real") e é o visual dos canais de referência do nicho. O id do tema continua `realista` (elenco humano) para não quebrar roteiros antigos.

## Fichas visuais (personagens fixos)

Mesma lógica da protagonista: o nome de cada personagem muda a cada história, o rosto é sempre o mesmo. Cada um tem uma assinatura de cor/acessório para ser reconhecido em 1 segundo. As fichas descrevem a pessoa; o estilo 3D vem do sufixo de render, nunca da ficha.

Sempre que um personagem aparece numa imagem, o prompt da imagem começa com a ficha dele, copiada exatamente. No máximo 2 personagens com ficha na mesma imagem. Figurantes de autoridade (advogado, tabelião, delegado, médico) não têm ficha: descreva só pela roupa da função ("lawyer in a gray suit") e nunca em close no rosto.

- `protagonista` — Protagonista (todos os arquétipos; blusa azul desbotada, cabelo preso):
  "Brazilian woman, late 30s, brown skin, dark brown hair tied back, tired but determined expression, faded light-blue cotton blouse"
- `sogra` — Sogra (A Sogra; bordô, broche dourado, óculos na corrente):
  "Brazilian woman, late 60s, light brown skin, short stiff silver-gray hair, thin arched eyebrows, pursed lips, burgundy blouse with a gold brooch, reading glasses hanging on a chain"
- `marido` — Marido (A Sogra, O Segredo; camisa xadrez, barba por fazer):
  "Brazilian man, early 40s, tan skin, short black hair graying at the temples, light stubble, stocky build, plaid button-up work shirt, hesitant worried expression"
- `irmao` — Irmão ganancioso (A Herança; corrente de ouro, gel, bigode fino):
  "Brazilian man, mid 40s, light skin, slicked-back dark hair, thin mustache, thick gold chain, tight navy polo shirt, smug expression"
- `cunhada` — Cunhada (todos os arquétipos; loiro pintado, argolas, oncinha):
  "Brazilian woman, early 40s, light skin, long straight dyed blonde hair with dark roots, heavy makeup, large gold hoop earrings, leopard-print top, mocking smile"
- `outra` — A outra / golpista (O Segredo; vestido e batom vermelhos):
  "Brazilian woman, late 20s, light brown skin, long wavy auburn hair, red lipstick, fitted red dress, defiant look"
- `patriarca` — Patriarca falecido (A Herança; chapéu de palha; só em porta-retrato ou lembrança):
  "elderly Brazilian man, late 70s, dark brown skin, short white hair, white mustache, straw hat, simple button shirt, gentle smile, in an old framed photograph"
- `aliada` — Aliada / vizinha (todos os arquétipos; avental florido sobre blusa branca, coque grisalho):
  "Brazilian woman, mid 60s, dark skin, gray hair in a bun, plain white blouse under a floral apron, kind eyes"

Nomes: nenhum personagem (protagonista ou não) repete o nome usado em histórias recentes do canal.

## Fichas visuais frutas

Tema `frutas` (em teste): os mesmos papéis, mas cada personagem é uma fruta ou legume humanizado em 3D, estilo
filme de animação: cabeça da fruta/legume com rosto expressivo sobre corpo humano com roupa do dia a dia.
A fruta combina com a personalidade do papel. No tema frutas o personagem é chamado pelo nome da fruta
("Dona Pimenta", "Chuchu", "Seu Milho") e a regra de não repetir nomes não vale: o elenco é fixo, como numa série.
Mesmas regras de uso das fichas realistas (copiar a ficha exata, no máximo 2 por imagem).

Elenco por família (2026-10-25): parente tem a mesma espécie, cor e formato, para o parentesco ficar óbvio em 1
segundo. Ninguém tem cabelo humano: o topo da cabeça é sempre o da própria fruta/legume. O cabeçalho de cada ficha
diz a família (`família x`), lida pelo código junto com a seção "Parentescos".

- `protagonista` — Chuchu (família chuchu; a humilde subestimada, vestido azul-claro):
  "3D animated movie character, anthropomorphic pale-green chayote squash head with its natural wrinkled top and one short curly green tendril on top instead of hair, no human hair, big expressive brown eyes, soft eyebrows, tired but determined expression, adult woman body wearing a simple faded light-blue cotton dress"
- `sogra` — Dona Pimenta (família pimenta; malagueta ardida, 60+, bordô e broche):
  "3D animated movie character, anthropomorphic glossy red chili pepper head with a curled green stem on top like a bun, no human hair, round reading glasses always on, arched eyebrows, pursed lips, elderly woman body wearing a burgundy cardigan with a gold brooch"
- `marido` — Pimentão (família pimenta; o filho que não puxou o ardido da mãe, molenga):
  "3D animated movie character, anthropomorphic glossy green bell pepper head with a short curled green stem on top, no human hair, same glossy pepper skin as his mother, hesitant worried eyes, stocky man body wearing a plaid button-up work shirt"
- `cunhada` — Pimenta-Biquinho (família pimenta; vaidosa, debochada):
  "3D animated movie character, anthropomorphic small round glossy red biquinho pepper head with a tiny pointed tip and a curled green stem on top, no human hair, same glossy pepper skin as her mother, heavy makeup, long eyelashes, large gold hoop earrings, mocking smile, woman body wearing a leopard-print top"
- `irmao` — Chuchu-de-Espinho (família chuchu; o irmão ganancioso):
  "3D animated movie character, anthropomorphic pale-green chayote squash head covered in small soft spines, same chayote skin as his sister, no human hair, thin mustache, smug expression, man body wearing a tight navy polo shirt and a thick gold chain"
- `outra` — Morango (sem família no elenco; a golpista):
  "3D animated movie character, anthropomorphic strawberry head with seed freckles and a leafy green top, no human hair, red lipstick, defiant look, young woman body wearing a fitted red dress"
- `patriarca` — Seu Chuchu (família chuchu; o pai falecido, só em porta-retrato ou lembrança):
  "3D animated movie character, anthropomorphic old wrinkled pale-green chayote squash head with a white mustache, same chayote skin as his children, no human hair, gentle smile, straw hat, elderly man body wearing a simple button shirt, in an old framed photograph"
- `aliada` — Dona Abóbora (sem família no elenco; a vizinha acolhedora):
  "3D animated movie character, anthropomorphic round orange pumpkin head with a short green stem on top, no human hair, kind eyes, elderly woman body wearing a plain white blouse under a floral apron"

## Parentescos (fixos pelos papéis)

Quem é parente de quem, pelos papéis. O código confere com a família de cada ficha e **para** a geração de imagens
quando pai/mãe, filho ou irmão são de famílias diferentes (`--forcar` deixa passar). Formato: papel → papéis da
mesma família.

- `sogra` — mãe do marido e da cunhada:
  "marido, cunhada"
- `cunhada` — irmã do marido:
  "marido"
- `patriarca` — pai da protagonista e do irmão:
  "protagonista, irmao"
- `irmao` — irmão da protagonista:
  "protagonista"

## Vozes (elenco fixo)

Formato `narracao`. A narradora é sempre a `protagonista`, em primeira pessoa. Entram **falas curtas dos outros
personagens, cada um com a própria voz** (efeito de novela: a vilã humilha com a voz dela, a aliada consola com a
dela). Cada papel tem uma voz fixa do edge-tts (grátis); o nome do personagem muda por história, a voz não.
Formato lido pelo código: voz | rate | pitch.

- `protagonista` — Narradora e protagonista:
  "pt-BR-FranciscaNeural | +0% | +0Hz"
- `aliada` — Aliada / vizinha (grave, lenta, acolhedora):
  "pt-BR-FranciscaNeural | -8% | -10Hz"
- `cunhada` — Cunhada (aguda, rápida, debochada):
  "pt-BR-ThalitaMultilingualNeural | +8% | +4Hz"
- `sogra` — Sogra (seca, pausada):
  "pt-BR-ThalitaMultilingualNeural | -6% | -6Hz"
- `outra` — A outra (sedutora, mais lenta):
  "pt-BR-ThalitaMultilingualNeural | -4% | +0Hz"
- `marido` — Marido (hesitante):
  "pt-BR-AntonioNeural | -3% | +0Hz"
- `irmao` — Irmão ganancioso (grave, arrogante):
  "pt-BR-AntonioNeural | +3% | -10Hz"
- `patriarca` — Patriarca (só em lembrança/gravação; grave, lento, com eco na montagem):
  "pt-BR-AntonioNeural | -10% | -14Hz"
- `figurante` — Autoridades (advogado, tabelião, delegado):
  "pt-BR-AntonioNeural | +0% | -4Hz"

### Regras de fala

- De 3 a 5 falas por parte (cerca de 15% a 25% das palavras): menos que isso a novela some e vira só narração.
- Falas têm no máximo 12 palavras. Uma fala por vez; nunca duas falas seguidas sem pelo menos uma frase de
  narração entre elas.
- No máximo 30% das palavras de cada parte são falas. O resto é narração da protagonista.
- Na Parte 1, o gancho final é o gatilho anunciado ("Estrutura"); a vilã diz a fala-cova.
- O que um personagem diz é sempre fala, nunca citação entre aspas dentro da narração ("ele disse: '...'"): na
  narração, a frase sairia na voz da narradora.
- A narração não contradiz a fala: se a narradora diz que o marido ficou calado, ele não fala na mesma cena.
- A fala vem onde dói: humilhação, acusação, revelação. Contexto e transição são sempre narração.
- Hook e cliffhanger podem ser fala de outro personagem (ex.: a cunhada abrindo a parte com a frase cruel). CTA,
  pergunta e fechamento são sempre a narradora.
- A protagonista também pode ter fala direta ("Eu respondi: ..."); como `falante: protagonista` a voz é a mesma da
  narração e a legenda é que diferencia.
- Toda cena com fala mostra quem fala: o falante entra nos `personagens` da cena (de preferência em close).

## Cores das falas

Cor da etiqueta com o nome do personagem, numa caixinha acima da legenda da fala. O texto da fala fica branco,
como a narração (a cor no texto inteiro competia com a leitura). Formato `#RRGGBB`, lido pelo código.

- `protagonista` — Protagonista (Chuchu; fala direta; verde-chuchu):
  "#8FCB6B"
- `sogra` — Sogra (Dona Pimenta, vermelho):
  "#E8413A"
- `marido` — Marido (Pimentão, verde):
  "#3FA34D"
- `cunhada` — Cunhada (Pimenta-Biquinho, amarelo-ouro):
  "#E0A21B"
- `irmao` — Irmão (Chuchu-de-Espinho, azul):
  "#3D8BD9"
- `aliada` — Aliada (Dona Abóbora, laranja):
  "#F07F1F"
- `outra` — A outra (Morango, rosa):
  "#E8558F"
- `patriarca` — Patriarca (Seu Chuchu, mostarda):
  "#B8A030"
- `figurante` — Figurante (cinza):
  "#7A7A7A"

## Preset de edição

Lido por `montar_video.py`. Legenda grande e com contorno grosso (leitura no celular sem som); etiqueta do
falante pequena acima da legenda; áudio normalizado e com limitador de pico.

- `fonte` — Fonte da legenda e das cartelas:
  "Arial Black"
- `tamanho_legenda` — Tamanho da legenda (px, em 1080x1920):
  "100"
- `contorno_legenda` — Contorno preto da legenda (px):
  "9"
- `topo_legenda` — Topo da legenda (px a partir do alto; ela cresce para baixo se quebrar a linha):
  "1220"
- `tamanho_nome` — Tamanho da etiqueta do falante (px):
  "46"
- `lufs` — Loudness integrado (LUFS):
  "-14"
- `pico_real` — Teto de pico (dBTP), garantido por limitador depois do loudnorm:
  "-1.5"
- `release_ducking` — Volta da trilha depois da voz (ms):
  "250"
- `sfx_hook` — Efeito sonoro em 0 s, de `assets/sfx/` ("nenhum" = sem efeito):
  "impacto"
- `corte_hook` — Primeiro corte (para o close) até este segundo:
  "2.5"
- `palavras_legenda_hook` — Palavras por legenda no hook (o resto da parte usa 3):
  "2"
- `dur_pergunta_tela` — Quanto tempo a pergunta do hook fica no alto da tela (s):
  "3.0"
- `topo_pergunta` — Topo da pergunta na tela (px a partir do alto):
  "300"

## Vozes do diálogo (Gemini TTS)

Formato `dialogo`: voz fixa de cada papel no Gemini TTS (lista de vozes da API). `figurante` é a voz de
autoridades e personagens sem ficha.

- `protagonista` — Protagonista:
  "Sulafat"
- `sogra` — Sogra:
  "Gacrux"
- `marido` — Marido:
  "Umbriel"
- `irmao` — Irmão:
  "Algenib"
- `cunhada` — Cunhada:
  "Laomedeia"
- `outra` — A outra:
  "Despina"
- `patriarca` — Patriarca:
  "Schedar"
- `aliada` — Aliada:
  "Vindemiatrix"
- `figurante` — Figurante:
  "Charon"

## Formato diálogo

Formato padrão do canal. Vale quando o formato é `dialogo` e substitui, nesse formato, as regras de narração em
primeira pessoa.

- Sem narradora. Cada linha é UMA fala de um personagem, com uma imagem (ou o reuso da imagem de uma fala anterior).
  Troca de fala = troca de imagem: é o que dá o ritmo de 2 a 4 segundos.
- **Tipo de cada fala** (lido pelo código; decide a imagem e, no modo lipsync, se vira clipe com boca sincronizada):
  - `[EM CENA]` — mostra quem fala, de frente ou três-quartos. A maioria das falas: mire em ~60% (alvo configurável).
  - `[CONTRAPLANO: QUEM_REAGE]` — mostra quem ESCUTA reagindo (o deboche batendo no rosto de quem é humilhado; o
    choque do vilão na revelação). A voz de quem fala fica por cima.
  - `[APARTE]` — só a protagonista: ela fala para a câmera, em close, olhando para quem assiste. Só na abertura da
    Parte 1, no fecho da Parte 1 e, opcional, no fecho da Parte 2.
- Formato da linha: `PAPEL (emoção) [TIPO]: fala` — ex.: `SOGRA (smug) [EM CENA]: ...`,
  `CUNHADA (laughing) [CONTRAPLANO: PROTAGONISTA]: ...`, `PROTAGONISTA (calm) [APARTE]: ...`.
- 20 a 28 falas por parte, cada fala com 4 a 15 palavras e uma ideia só (a abertura em aparte tem 20 a 35). A voz com
  emoção fala devagar (~1,9 palavra/s medido): 150 a 190 palavras dão 75 a 100 s por parte.
- Cada fala tem a emoção de entrega em inglês curto, só como a voz soa, até 4 palavras ("mocking, condescending",
  "crying, voice breaking", "whispering urgently"). Nada de ação, gesto ou cenário no parêntese ("slapping a paper on
  the table", "holding bottle" estão errados): a voz não interpreta isso; a ação fica para a imagem.
  O texto pode ter, em inglês e com moderação, `<sigh>`, `<gasp>`, `<laugh>`, `<short pause>`.
- Cartela só marca tempo ou lugar ("NA PORTA DO RESTAURANTE", "NAQUELA NOITE"), nunca ação ("SOGRA ENTRA NA
  COZINHA" é narradora disfarçada), e nunca duas seguidas. A primeira linha de cada parte é fala, nunca cartela.
- Conte as falas antes de entregar: menos de 20 ou mais de 28 numa parte é erro, não detalhe.
- O espectador entende tudo pelas falas: quem é quem, o que está em jogo, a dívida de cada vilão.

## Formato Flow (vídeo gerado no Google Flow)

Seção de produção: não muda como o roteiro é escrito. Vale com `modo_animacao: flow` no `config.yaml` (decisão do dono em 2026-11-21, depois de 3 testes no Flow com o
Omni 1.2 Flash: fala em pt-BR exata, boca certa em cena com dois personagens, gesto pedido, mesma voz entre clipes).
O vídeo de cada tomada já sai com voz, boca e som de ambiente. Ele é gerado **à mão** no Google Flow
(labs.google/flow) com os créditos da assinatura (1.000 por mês, renovam todo mês). Não existe API do Flow e a esteira
nunca automatiza o site (risco de bloquear a conta Google). A esteira escreve o prompt de cada tomada
(`plano_flow.py`), confere os clipes e monta o vídeo.

- **Tomada = um clipe do Flow.** 1 ou 2 falas seguidas, no máximo 2 personagens no quadro, duração de 4 s ou 8 s
  (3 créditos por segundo; a esteira escolhe a menor que cabe). Medido nos testes: ~2,3 palavras/s e a primeira fala
  começa entre 0,7 e 1,3 s; por isso cabem ~5 palavras em 4 s e ~15 em 8 s. Parâmetros no `config.yaml` (`flow:`).
- **Toda fala sai da boca de quem está no quadro.** O contraplano vira plano com os dois (quem fala e quem reage),
  com a câmera favorecendo quem reage: voz de quem está fora do quadro não tem referência e muda de clipe para clipe.
- **Aparte** é tomada sozinha: a protagonista em close, olhando para a câmera.
- **Cartela** antes de uma fala abre tomada nova (a passagem de tempo é um corte).
- **Figurante** não tem referência: entra descrito pela roupa da função, e o plano avisa.
- O tamanho da história continua o da "Estrutura"; o plano imprime o total de créditos e quanto isso é do mês. O dono
  ajusta o tamanho conforme os créditos (decisão de 2026-11-21: tamanho variável).
- Configuração no Flow, igual para toda tomada: Vídeo → Elementos → 9:16 → Omni 1.2 Flash → 720p → x1. Em Elementos
  sobem as referências dos personagens da tomada (copiadas para `flow/referencias/`).

## Flow: quem é quem

Como o prompt aponta cada personagem entre as referências subidas no Flow. Curto, só o que distingue no quadro.

- `protagonista` — Chuchu:
  "the light-green chayote woman in a light-blue dress"
- `sogra` — Dona Pimenta:
  "the red chili pepper woman with round glasses and a burgundy cardigan"
- `marido` — Pimentão:
  "the green bell pepper man in a plaid work shirt"
- `cunhada` — Pimenta-Biquinho:
  "the small round red pepper woman with gold hoop earrings and a leopard-print top"
- `irmao` — Chuchu-de-Espinho:
  "the spiky chayote man with a thin mustache, a navy polo shirt and a gold chain"
- `outra` — Morango:
  "the strawberry woman in a fitted red dress"
- `patriarca` — Seu Chuchu:
  "the old wrinkled chayote man with a white mustache and a straw hat"
- `aliada` — Dona Abóbora:
  "the round orange pumpkin woman in a floral apron"

## Flow: vozes

Voz de cada papel no Flow, sempre a mesma descrição (é o que segura a voz igual entre clipes, junto com a referência).

- `protagonista` — Chuchu:
  "a soft, warm adult woman's voice"
- `sogra` — Dona Pimenta:
  "a sharp, sarcastic older woman's voice"
- `marido` — Pimentão:
  "a hesitant, soft-spoken adult man's voice"
- `cunhada` — Pimenta-Biquinho:
  "a nasal, mocking adult woman's voice"
- `irmao` — Chuchu-de-Espinho:
  "a smug, slick adult man's voice"
- `outra` — Morango:
  "a confident, seductive young woman's voice"
- `patriarca` — Seu Chuchu:
  "a gentle, deep elderly man's voice"
- `aliada` — Dona Abóbora:
  "a kind, raspy elderly woman's voice"
- `figurante` — Figurante:
  "a neutral, formal adult voice"

## Flow: molde do prompt

Peças do prompt de cada tomada, em inglês (o que se fala fica em pt-BR). `plano_flow.py` preenche os campos entre
chaves. `{cenario}` vem do prompt de imagem da cena no roteiro, sem as fichas e sem o sufixo de render.

- `abertura` — Abertura:
  "Vertical 9:16, {duracao} seconds, one continuous shot, no cuts. 3D animated feature film style, warm cinematic light, vivid saturated colors. Scene: {cenario}."
- `elenco` — Personagens:
  "Characters from the reference images, exactly as they look there: {quem}. Their heads are the fruits or vegetables themselves, never human faces, no human skin. No other characters appear, not even in the background."
- `fala` — Cada fala:
  "{ordem}{falante} says in Brazilian Portuguese, with {voz}, {emocao}: “{texto}” Only this character's mouth moves while speaking."
- `fim` — Fecho:
  "The first line starts within the first half second. Audio: only the voices and the natural room tone of the place. No music. No subtitles, no on-screen text, no captions. Camera: {camera}."
- `camera_um` — Câmera, um personagem:
  "static medium shot with a very slow push-in"
- `camera_dois` — Câmera, dois personagens:
  "static medium shot, both characters fully in frame side by side the whole time"
- `camera_contraplano` — Câmera, contraplano:
  "static medium two-shot, both characters fully in frame, the camera favors {reage} and their reaction"
- `camera_aparte` — Câmera, aparte:
  "close-up, the character looks straight into the camera, talking to the viewer"

## Motor da história (ironia dramática)

Decisão de 2026-11-08 (substitui o motor de mistério, com pistas espalhadas por 3 partes; a bíblia antiga está na tag
`biblia-misterio-v1` do git). Referência: a novela do fazendeiro humilde humilhado por vendedores numa loja de jatos,
que no fim pode comprar o jato.

- **O segredo é do PÚBLICO.** A protagonista o revela para a câmera nos primeiros ~10 s (aparte). Os outros
  personagens não sabem. Toda humilhação que vem depois vira uma "dívida" que o público quer ver paga.
- **A protagonista é subestimada pela aparência ou pela condição**, mas tem um valor ou poder escondido (é a dona, a
  herdeira, quem paga as contas, a dona da receita famosa). Ela entra testando: "quero ver como eles tratam...".
- **Ironia, não mistério**: o prazer não é descobrir o segredo, é ver cada vilão cavar a própria cova sem saber.
  Nada de pistas plantadas para o público decifrar.
- **Tema frutas: a aparência enganosa nasce da natureza da fruta ou do legume do elenco.** A Chuchu é "sem gosto",
  "aguada", "barata", "dá em qualquer cerca", e mesmo assim é o que vale ali (o doce famoso, a colheita que sustenta,
  a terra). Outros exemplos, se um dia o elenco crescer: mandioca e batata sujas de terra, coco duro por fora,
  abacaxi espinhoso, maracujá enrugado.

## Os 3 arquétipos

Continuam como cenário do conflito (onde e com quem a protagonista é humilhada); o segredo é sempre do público.

1. A Herança — a família trata a protagonista como a pobre da casa na partilha ou no velório; o público sabe que ela
   é quem herdou, quem comprou a terra ou quem pagou tudo.
2. A Sogra — a sogra e a família do marido humilham a nora na frente de todos; o público sabe que ela é a dona do
   lugar, quem sustenta a casa ou quem tem o que eles querem.
3. O Segredo — a protagonista guarda um fato que muda tudo (é a médica, a juíza, a dona da empresa, a mãe biológica);
   o público sabe desde o aparte; os outros descobrem na revelação.

Arco emocional obrigatório: segredo contado ao público → humilhação em escada → gatilho anunciado → revelação →
pagamento de cada vilão. Nunca termina sem a protagonista vencer.

## Tipos de justiça

Toda história usa um tipo principal, diferente do tipo das 2 histórias anteriores. Polícia ou prisão aparece, no máximo, em 1 de cada 3 histórias.

- `prova_documental` — Prova documental (testamento, escritura, exame, extrato que aparece na hora certa)
- `confissao_gravada` — Confissão gravada (o vilão fala demais e alguém grava)
- `exposicao_publica` — Exposição pública (a verdade é revelada diante da família ou da vizinhança)
- `testemunha_inesperada` — Testemunha inesperada (alguém que todos ignoravam conta o que viu)
- `propria_armadilha` — O vilão cai na própria armadilha (o golpe se volta contra quem armou)
- `marido_escolhe_lado` — O marido escolhe um lado (ele finalmente defende a protagonista e rompe com quem a humilhava)
- `karma_social` — Karma social (o vilão perde dinheiro, status e quem o apoiava)

## Estrutura (exatamente 2 partes, 75 a 100 s cada)

Parte 1 e Parte 2 são postadas no mesmo dia (a Parte 2 logo depois). Cada parte passa de 1 minuto (monetização).
Blocos (lidos pelo código para trilha, câmera e movimento): entre parênteses.

**Parte 1**
1. **Abertura em aparte** (até ~10 s, 20 a 35 palavras; `contexto`): a protagonista fala para a câmera quem é, o
   segredo e o que vai testar ("quero ver como eles..."). Começa concreta: objeto, lugar ou número na primeira frase.
2. **Humilhação em escada** (`escalada`): 3 antagonistas (ou 3 degraus), cada um mais cruel e com mais autoridade
   que o anterior.
3. **Fala-cova**: pelo menos 1 fala em que um vilão zomba justamente da verdade secreta ("Gente como você nunca vai
   ser dona de nada aqui"). É a fala que o público mais quer ver cobrada.
4. **A protagonista não revida com insulto**: fica firme e digna; pede respeito.
5. **Gatilho anunciado, não mostrado** (`virada`): algo que garante a virada está a caminho (uma ligação, uma
   chegada, um documento). A parte termina ANTES do prazer.
6. **Fecho em aparte** (`cliffhanger`): a protagonista fala para a câmera uma pergunta de opinião + "comenta parte
   dois pra ver...".

**Parte 2**
1. Abre retomando a tensão em 1 fala (`escalada`), sem resumo.
2. Mais 1 degrau curto de humilhação antes da revelação (`escalada`).
3. **Revelação** (`virada`).
4. **Pagamento** (`desfecho`): cada vilão paga pela PRÓPRIA fala, com retorno à humilhação específica que fez
   (callback de palavras da Parte 1). Ordem: do menor para o maior vilão.
5. **Fecho** (`desfecho`) numa imagem concreta de vitória; sem moral. Aparte final opcional (pergunta de opinião),
   sem pedido de parte seguinte.

Formato narração (alternativo): as mesmas 2 partes, 195 a 260 palavras por parte (voz Francisca, ~2,6 palavras/s).

## Simplicidade (régua obrigatória)

- No máximo 4 personagens com fala; 1 ou 2 cenários; a premissa cabe numa frase.
- No máximo 1 valor em dinheiro na história.
- Falas de 4 a 15 palavras, uma ideia por fala; deboches concretos e citáveis ("tem certeza que não tá procurando a
  rodoviária?").
- Mantém: mostrar não dizer, frases proibidas, falas com personalidade, vilã com motivo, queda com resistência, nada
  de polícia salvo a regra de "Tipos de justiça".

## Regras de escrita

Valem para os dois formatos e são a régua da revisão, junto com "Motor da história", "Estrutura" e "Simplicidade".
(2026-10-26: o roteiro enchia o tempo com frase de sentimento; 2026-11-08: motor de ironia dramática.)

- **Cada degrau traz uma humilhação nova e concreta**, mais pesada que a anterior. Nunca encher tempo com sentimento.
- **Mostrar, não dizer.** A emoção vem de ação física, objeto, detalhe ou silêncio ("Liguei pro Pimentão. Caixa postal.
  Liguei de novo. Caixa postal."), nunca de nomear o sentimento ("meu coração se partiu"). Ver "Frases proibidas".
- **Concreto e com número.** Valor em reais, hora, dia, prazo, lugar, objeto ("Mil e oitocentos reais", "Na sexta, às
  seis", "três viagens por sábado"). **No máximo um valor em dinheiro na história inteira** ("Simplicidade"),
  sempre dito com o mesmo número: quem ouve uma vez não guarda cento e vinte mil, oitenta mil e trinta mil.
- **Claro ao ouvir uma vez.** Palavras do dia a dia de uma família simples; nada de jargão de empresa, banco, lei ou
  máquina (patente, CNPJ, hipoteca, contrato de exclusividade, inspeção, rotor). No máximo UM detalhe por frase: "Ela
  mastigava chiclete sentada na minha mesa" é bom; "mastigava chiclete de uva sentada na minha mesa suja" é demais.
  Quem assiste entende quem quer o quê sem voltar o vídeo. Teste de 2026-10-26 ("O Leite do Chuchu"): estrutura boa,
  mas jargão e detalhe demais deixaram a história difícil de seguir.
- **Conflito entre pessoas, não processo.** O centro de cada cena é alguém fazendo algo contra alguém (tomar, mentir,
  humilhar, expulsar, confessar), não química, máquina ou burocracia. A característica da fruta é o gatilho, não a
  aula: aparece no que o personagem sente ou faz ("Ai! Essa tampa arde. Deve ser o tempero."), nunca explicada em voz
  alta ("pimentão doce desmaia com pimenta forte", "o chuchu sugou o veneno").
- **Queda com resistência**: na revelação, o vilão duvida, ri ou desconversa ao menos uma vez antes de cair.
  Cair na primeira frase (ou confessar o próprio motivo aos gritos) é fraco.
- **Criança ou bebê só mencionado**: pode existir na história (gravidez, filho), mas nunca está presente na cena nem
  aparece em imagem (ver "O que NUNCA fazer"); a cena mostra os adultos ou um objeto (sapatinho, berço vazio, exame).
- **A vilã tem motivo e plano** (inveja, dívida, medo de perder o filho, ganância) e é esperta: o plano dela quase dá
  certo. Vilã só malvada, sem razão, é fraca.
- **A revelação é a que o público já conhece** (o segredo do aparte), nunca um fato novo tirado do bolso na Parte 2.
  O que surpreende é COMO cai e a cara de quem cai.
- **O gatilho é anunciado, não mostrado**: a Parte 1 termina sabendo que a virada vem ("a dona já chegou", "o carro
  da escritura está na porta"), antes do prazer. A protagonista não anuncia vingança ("eles vão pagar caro").
- **Pagamento com callback**: cada vilão é cobrado com as PRÓPRIAS palavras da Parte 1 ("Fornecedor entra pelos
  fundos, não é, Biquinho?"), do menor para o maior. Nada de "pasta de documentos" fazendo o trabalho sozinha.
- **Ritmo de série**: frases de 3 a 12 palavras; repetição dramática; tempo marcado ("Na quarta, ..."); cada frase
  traz informação nova. Cena é um momento encenado (quem, onde, o que faz, o que diz), não resumo de dias.
- **Falas com personalidade**: cada personagem fala de um jeito (a vilã com ironia e "querida"; o marido com desculpa
  e diminutivo). Toda fala carrega conflito ou informação; nada de "oi, tudo bem".
- **Tema frutas: a aparência enganosa usa a natureza da fruta ou do legume** ("Motor da história"): a Chuchu
  "sem gosto", "aguada", "barata" é justamente o que vale. Aparece no deboche dos vilões ("Vai pagar com o quê? Com
  chuchu?") e no pagamento, nunca explicada como aula. Não é uma história humana com fantasia de fruta.
- **A Parte 2** termina na vitória concreta ou na cara de choque do maior vilão, sem moral da história. **Justiça
  completa**: toda humilhação da Parte 1 é paga; nenhuma ponta solta.

### Frases proibidas

Clichês de sentimento que o roteiro não usa (o código avisa quando aparecem; um por linha, comparação sem acento e
sem maiúsculas):

- peso da traicao
- machucava fundo
- machucou fundo
- nao tinha limites
- acendeu uma brasa
- sem do
- o chao sumiu
- coracao se partiu
- coracao partido
- lagrimas escorriam
- sangue ferveu
- engoli o choro
- no na garganta
- frio na espinha
- faca no peito
- mal sabia
- naquele momento eu soube
- tudo mudou
- a gota d'agua
- a maior vergonha da vida
- sem acreditar no que via
- meu mundo desabou

### Exemplo de ritmo (não reutilize fatos, objetos, lugares, nomes ou falas)

Parte 1 no formato diálogo com o motor novo: aparte de abertura com o segredo, escada (cunhada → marido → sogra),
fala-cova, sem revide, gatilho anunciado e fecho em aparte. 20 falas: 13 em cena (65%), 5 contraplanos, 2 apartes.
Restaurante, aniversário e "dona nova" são deste exemplo: não use nas histórias.

```
PROTAGONISTA (calm, amused) [APARTE]: Esse restaurante é meu desde ontem, e ninguém da família sabe. Hoje é o aniversário da minha sogra aqui. Eu vim com a roupa da roça, só pra ver.
CARTELA: NA PORTA DO RESTAURANTE
CUNHADA (mocking) [EM CENA]: Chuchu? Fornecedor entra pelos fundos, querida.
PROTAGONISTA (calm) [EM CENA]: Eu vim pro aniversário da sua mãe, Biquinho.
CUNHADA (laughing) [EM CENA]: Com terra no vestido? Vai sujar o tapete novo.
PROTAGONISTA (steady) [CONTRAPLANO: CUNHADA]: Eu limpo os pés. Me dá licença?
CARTELA: NA MESA
MARIDO (embarrassed, whispering) [EM CENA]: Chu, senta ali no canto, perto da cozinha.
PROTAGONISTA (quiet) [EM CENA]: No canto, Pimentão? Eu sou sua esposa.
MARIDO (nervous) [CONTRAPLANO: PROTAGONISTA]: A mãe convidou gente importante hoje, amor.
SOGRA (cold, smug) [EM CENA]: Deixa ela, filho. Chuchu combina com cozinha.
CUNHADA (giggling) [CONTRAPLANO: PROTAGONISTA]: Pelo menos lá ninguém repara no cheiro de horta.
SOGRA (fake sweet) [EM CENA]: Pede só água, querida. Aqui a conta é de gente grande.
PROTAGONISTA (polite) [CONTRAPLANO: SOGRA]: Eu posso pedir o que eu quiser, Dona Pimenta.
SOGRA (laughing) [EM CENA]: Vai pagar com o quê? Com chuchu?
MARIDO (weak) [CONTRAPLANO: PROTAGONISTA]: Mãe... todo mundo tá olhando.
SOGRA (cold, final) [EM CENA]: Gente como você nunca vai ser dona de nada aqui.
PROTAGONISTA (dignified) [EM CENA]: Eu só peço respeito. Hoje é o seu dia.
SOGRA (dismissive) [EM CENA]: Respeito se compra, querida. E você não tem troco.
CUNHADA (excited) [EM CENA]: Mãe! A dona nova do restaurante vai passar nas mesas agora.
SOGRA (delighted) [EM CENA]: Então chama ela aqui. Quero mostrar quem manda na família.
PROTAGONISTA (calm, amused) [APARTE]: Ela quer conhecer a dona. E você, no meu lugar, o que faria? Comenta parte dois pra ver a cara dela.
```

Como a Parte 2 paga as dívidas (trecho; do menor para o maior vilão, com as palavras da Parte 1):

```
SOGRA (frozen) [EM CENA]: Você? A dona? Isso só pode ser piada.
PROTAGONISTA (calm) [EM CENA]: Fornecedor entra pelos fundos, não é, Biquinho? Hoje a cozinha é sua.
CUNHADA (shocked) [CONTRAPLANO: PROTAGONISTA]: Chuchu... era brincadeira.
PROTAGONISTA (steady) [EM CENA]: Respeito se compra, Dona Pimenta? Então a conta de hoje é sua.
```

## Regras de hook (primeiros 3 segundos)

- **Exceção da abertura em aparte**: a primeira fala da Parte 1 é o aparte da protagonista (20 a 35 palavras,
  "Estrutura"); as regras de tamanho abaixo não valem para ela, mas ela continua começando concreta (objeto, lugar
  ou número) e contando o segredo. As regras abaixo valem para a primeira fala da Parte 2 e para a narração.
- Nunca começar com "Oi, gente" ou apresentação.
- No máximo 9 palavras (~3 segundos de voz). Uma frase só, com imagem concreta: objeto + ação + pessoa. O que vier depois já é contexto.
  - Bom: "Minha sogra jogou meu bolo de casamento no lixo." (9 palavras)
  - Ruim: "Hoje vou contar uma história que mudou minha vida."
  - Ruim: "Minha cunhada jogou um teste de gravidez positivo na minha mesa de costura e mandou eu arrumar as malas." (longo demais: 6s)
- Preferir verbos no passado perfeito, fatos consumados.
- **Lacuna concreta nos primeiros ~2 s** (as 5 ou 6 primeiras palavras): um número, valor, hora, objeto ou
  acusação que abre uma pergunta na cabeça de quem assiste. Referências do acervo (2026-10-25): "3 e 12 da
  manhã… você recebeu um Pix de 4 mi…", "Seu pai me ligou perguntando se você já quer voltar pra casa".
  - Bom: "Minha sogra levou a carretinha que EU paguei." (objeto + quem pagou: quem fica com ela?)
  - Fraco: "Minha sogra sempre foi uma pessoa difícil." (sem objeto, sem pergunta)
- **Imagem do hook = ação física no auge**, algo acontecendo (puxando, jogando, arrancando, gritando com o
  dedo apontado), nunca pose ou personagem parado olhando. É o primeiro quadro do vídeo. Na abertura em aparte, o
  close da protagonista olhando para a câmera, no lugar onde a história acontece.
- **Pergunta na tela** (`pergunta_tela` de cada parte): até 6 palavras, termina em "?", é a dúvida que o hook
  abre, sem entregar a resposta nem a virada. Fica no alto da tela nos 3 primeiros segundos; convida a
  "adivinhar" e a ficar até o fim (o vídeo de 2,9 mi do acervo é só uma pergunta na tela + promessa de
  revelação). Ex.: "QUEM PAGOU A CARRETINHA?", "ELA VAI DESCOBRIR?". Diferente da `pergunta_engajamento`
  (opinião, vai no post e no comentário fixado).
- Na montagem (seção "Preset de edição"): efeito sonoro de impacto em 0 s (som antes ou junto da primeira
  palavra), corte para close até 2,5 s e legenda de no máximo 2 palavras no hook.

## CTA (fim de cada parte)

Motor de ironia dramática (2026-11-08): o fecho é FALADO pela protagonista, em aparte para a câmera.

- **Parte 1**: termina no aparte — uma pergunta de opinião + "comenta parte dois pra ver..." ("E você, no meu lugar,
  o que faria? Comenta parte dois pra ver a cara dela."). Depois, só a cartela "CONTINUA... / PARTE 2 NO PERFIL".
- **Parte 2**: termina na imagem concreta de vitória; aparte final opcional só com a pergunta de opinião, sem pedir
  parte seguinte. Nada de provérbio ou moral ("a justiça tarda mas não falha", "a mentira tem perna curta").
- A `pergunta_engajamento` continua indo também na legenda do post e no comentário fixado.
- Formato narração (alternativo): a voz curta do código depois do gancho ("Parte 2 no perfil." ou "Comenta JUSTIÇA
  pra Parte 2.") continua valendo.

## Identidade visual

- Animação 3D estilizada (ver "Estilo de render"), luz quente, cenários brasileiros: cozinha de casa de interior, varanda, igreja, cartório, hospital, quintal com varal. Os cenários também são 3D: nada de foto de fundo.
- Formato diálogo: uma imagem por fala (ou o reuso da imagem de uma fala anterior). Narração: 6 a 9 cenas por parte, mais a imagem do hook.
- Legendas grandes, sincronizadas, centralizadas.
- Nunca mostrar logotipos, marcas, rostos de pessoas reais nem personagens de estúdios de animação existentes (o estilo é "de animação", os personagens são nossos).

## Movimento por bloco (image-to-video)

Cenas animadas (`src/animar_cenas.py`) partem da imagem pronta da cena, que vira o primeiro quadro do clipe:
os personagens se mexem, o rosto continua o da referência. A narração é nossa, então ninguém fala nem mexe a
boca. O prompt do clipe é a descrição da cena (o `prompt_imagem`) mais a direção do bloco abaixo.

- `hook` — Hook (primeiros 3 segundos):
  "Start immediately with the peak of the action already happening: one fast, clear, dramatic gesture in the first second, strong reaction from the other character."
- `contexto` — Contexto:
  "Calm everyday motion: small natural gestures, breathing, a slow head turn, wind in clothes and leaves."
- `escalada` — Escalada:
  "Rising tension: the antagonist leans in and gestures aggressively, the protagonist recoils, tense eye movements."
- `virada` — Virada:
  "The revelation moment: the character slowly reacts with growing surprise, eyes widen, a decisive gesture toward the key object."
- `cliffhanger` — Cliffhanger:
  "Frozen shock: the character reacts in disbelief, a sharp breath, then a slow tense stillness as if time stopped."
- `desfecho` — Desfecho:
  "Relief and dignity: the protagonist stands tall, a calm proud smile, gentle golden-hour breeze, peaceful motion."
- `frutas` — Regra extra do tema frutas (vai em todo clipe do tema):
  "Every character's head IS the fruit or vegetable from the image, with the same fruit texture and shape in every frame; never turn it into a human face; no human beings appear."
- `negativo` — Prompt negativo (modelos que aceitam, como o Wan):
  "text, subtitles, logo, watermark, brand, camera cut, scene change, new character, extra limbs, deformed face, flicker, blurry, low quality, talking, lip sync"
- `negativo_frutas` — Prompt negativo extra do tema frutas:
  "human face, human head, human skin on the head, real person, photorealistic person"

Só cenas com personagem são animadas: no close de um objeto (documento, gravador) o modelo inventa uma pessoa
segurando o objeto, com rosto humano (medido em 2026-10-24).

## Direção de câmera por bloco

O prompt de imagem inclui o enquadramento do bloco da cena (em inglês, como abaixo). A montagem usa o mesmo bloco para escolher o movimento.

| Bloco | Enquadramento (para o prompt) | Movimento na montagem |
|---|---|---|
| Hook | "medium close-up, peak of the action, shallow depth of field" | zoom-in rápido |
| Contexto | "wide establishing shot of the setting" | pan lento |
| Escalada | antagonista: "low angle shot"; protagonista: "high angle shot" | zoom-in lento |
| Virada (prova, objeto) | "extreme close-up insert shot of the object" | zoom-in lento no objeto |
| Cliffhanger | "tight close-up on the face reaction" | zoom-in curto e para |
| Desfecho (Parte 2) | "wide shot, golden hour light, protagonist standing tall" | zoom-out lento |
| Aparte (tipo da fala) | "close-up, the protagonist looks straight into the camera, calm knowing expression" | zoom-in bem lento |
| Contraplano (tipo da fala) | "reaction shot of the listener" + a reação | o do bloco |

## Trilhas

Trilha instrumental baixa o tempo todo, sempre abaixo das vozes. O clima muda com o bloco da cena
(contexto e escalada → `tristeza`; virada e cliffhanger → `tensao`; desfecho → `redencao`), com
transição suave. Geradas uma vez com Lyria (`src/gerar_trilhas.py`) e reaproveitadas em todas as histórias.

- `tristeza` — Tristeza (contexto, escalada):
  "Instrumental only, no vocals. Slow melancholic Brazilian telenovela underscore, solo piano with soft string pad, 70 BPM, A minor, intimate and sad, no drums, steady dynamics so it can sit under dialogue, about 2 minutes."
- `tensao` — Tensão (virada, cliffhanger):
  "Instrumental only, no vocals. Suspenseful cinematic underscore for a family drama, pulsing low strings ostinato, subtle ticking percussion, dark piano notes, 90 BPM, D minor, tension building slowly, no big climax, steady dynamics so it can sit under dialogue, about 2 minutes."
- `redencao` — Redenção (desfecho):
  "Instrumental only, no vocals. Warm hopeful orchestral resolution, gentle piano melody with rising strings and light acoustic guitar, 85 BPM, C major, emotional triumph and relief, steady dynamics so it can sit under dialogue, about 2 minutes."

## O que NUNCA fazer

- Violência explícita, abuso sexual, conteúdo com menores em situação de risco.
- Crianças podem ser mencionadas na narração, mas nunca aparecem em imagem e nunca participam de cena de conflito.
- Texto legível, marca ou emblema em imagem (documentos, telas, placas, carros). O modelo de imagem escreve
  palavras reais sempre que vê um documento: mostre-o dobrado ou virado, com o selo em foco.
- Religião ou política como vilão.
- Humilhar a protagonista sem virada.
- Copiar enredo reconhecível de novela existente.
