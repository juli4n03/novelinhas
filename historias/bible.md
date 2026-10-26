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

Mulher de 35 a 45 anos, do interior, trabalhadora, subestimada pela família. Cabelo castanho preso, pele morena, expressão cansada mas firme. O nome muda a cada história; o rosto é sempre o mesmo. A ficha visual dela é a `protagonista`, abaixo.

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
- Nas Partes 1 e 2, o hook ou o cliffhanger é dito pela vilã (a frase cruel que abre ou corta a parte).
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

Vale quando o formato é `dialogo` e substitui, nesse formato, as regras de narração em primeira pessoa e de CTA falado.

- Sem narradora. Cada cena é UMA fala de um personagem, com uma imagem (ou o reuso da imagem de uma fala anterior,
  para o vai e volta de plano e contraplano). Troca de fala = troca de imagem: é o que dá o ritmo de 2 a 4 segundos.
- 16 a 22 falas por parte, cada fala com 4 a 12 palavras (110 a 150 palavras por parte). A voz com emoção
  fala devagar (~1,5 palavra/s medido): 130 palavras dão ~75s. Falas curtas, coloquiais, com interrupções e reações.
- A primeira linha de cada parte é uma fala, nunca cartela: é o hook, a frase mais chocante, no meio do conflito
  ("Você vendeu a casa do meu pai?!"). A Parte 1 segue em frente a partir dali: nada de abrir no fim e voltar com
  "UMA HORA ANTES" (quem ouve uma vez se perde no rebobinar; avaliação de 2026-10-26).
- Cada fala tem a emoção de entrega em inglês curto, só como a voz soa, até 4 palavras ("mocking, condescending",
  "crying, voice breaking", "whispering urgently"). Nada de ação, gesto ou cenário no parêntese ("slapping a paper on
  the table", "holding bottle" estão errados): a voz não interpreta isso; a ação fica para a imagem.
  O texto pode ter, em inglês e com moderação, `<sigh>`, `<gasp>`, `<laugh>`, `<short pause>`.
- Cartela só marca tempo ou lugar ("3 SEMANAS DEPOIS", "NAQUELA NOITE", "NA FEIRA"), nunca ação ("SOGRA ENTRA NA
  COZINHA", "ELAS COMEM O DOCE" são narradora disfarçada), e nunca duas seguidas.
- Conte as falas antes de entregar: menos de 16 ou mais de 22 numa parte é erro, não detalhe.
- O espectador entende tudo pelas falas: quem é quem, o que está em jogo e a virada. Nada de personagem explicando o óbvio.
- Partes 1 e 2 terminam na fala do pior momento; o CTA não é falado, vai na cartela final ("CONTINUA... PARTE 2 NO PERFIL").
- Parte 3 termina na vitória da protagonista ou no choque do antagonista; nada de moral da história.

## Os 3 arquétipos

1. A Herança — morre o pai/avô; a família tenta passar a perna na protagonista; ela descobre um testamento, uma dívida ou um segredo que inverte o jogo.
2. A Sogra — casamento sabotado, humilhação na frente da família; a protagonista descobre o que a sogra esconde, ou o marido finalmente escolhe um lado.
3. O Segredo — filho escondido, exame de DNA, traição antiga; a verdade vem à tona e reorganiza a família.

Arco emocional obrigatório: injustiça → sofrimento silencioso → virada → justiça/karma. Nunca termina sem a protagonista vencer (mesmo que a vitória seja só a verdade vir à tona).

## Tipos de justiça

Toda história usa um tipo principal, diferente do tipo das 2 histórias anteriores. Polícia ou prisão aparece, no máximo, em 1 de cada 3 histórias.

- `prova_documental` — Prova documental (testamento, escritura, exame, extrato que aparece na hora certa)
- `confissao_gravada` — Confissão gravada (o vilão fala demais e alguém grava)
- `exposicao_publica` — Exposição pública (a verdade é revelada diante da família ou da vizinhança)
- `testemunha_inesperada` — Testemunha inesperada (alguém que todos ignoravam conta o que viu)
- `propria_armadilha` — O vilão cai na própria armadilha (o golpe se volta contra quem armou)
- `marido_escolhe_lado` — O marido escolhe um lado (ele finalmente defende a protagonista e rompe com quem a humilhava)
- `karma_social` — Karma social (o vilão perde dinheiro, status e quem o apoiava)

## Estrutura de cada parte (60 a 90 segundos)

| Tempo   | Bloco              | Função                                                                 |
|---------|--------------------|------------------------------------------------------------------------|
| 0–3s    | Hook               | Começa no meio do conflito, com fala direta e concreta.                |
| 3–15s   | Contexto           | Quem sou, onde estou, o que está em jogo. Rápido.                      |
| 15–50s  | Escalada           | Duas ou três humilhações/descobertas em sequência.                     |
| 50–75s  | Virada             | Uma informação nova muda a leitura de tudo.                            |
| 75–90s  | Cliffhanger + CTA  | Corta no pior momento possível. CTA fixo + pergunta de engajamento.    |

Cada história tem 3 partes. Parte 1 e 2 são postadas no mesmo dia; Parte 3 no dia seguinte.

Palavras por parte: 170 a 230, contando CTA e pergunta final, que também são narrados (voz Francisca medida a ~2,8 palavras/segundo: 170–230 palavras ≈ 61–82s).

## Regras de escrita

Diagnóstico de 2026-10-26 (Dona Pimenta x referências transcritas no acervo): o roteiro esticava uma virada só por 3
partes e enchia o tempo com frase de sentimento. Estas regras valem para os dois formatos e são a régua da revisão.

- **Cada parte é uma mini-história com a própria virada**: um fato novo que muda o que a protagonista (e o público)
  achava que estava acontecendo. Três partes = pelo menos três viradas. Nunca encher tempo com sentimento.
- **Mostrar, não dizer.** A emoção vem de ação física, objeto, detalhe ou silêncio ("Liguei pro Pimentão. Caixa postal.
  Liguei de novo. Caixa postal."), nunca de nomear o sentimento ("meu coração se partiu"). Ver "Frases proibidas".
- **Concreto e com número.** Valor em reais, hora, dia, prazo, lugar, objeto ("Mil e oitocentos reais", "Na sexta, às
  seis", "três viagens por sábado"). O público precisa saber, na Parte 1, o que a protagonista perde se perder.
  **No máximo dois valores em dinheiro na história inteira**, sempre ditos com o mesmo número: quem ouve uma vez não
  guarda cento e vinte mil, oitenta mil, trinta mil e dois mil e duzentos.
- **Claro ao ouvir uma vez.** Palavras do dia a dia de uma família simples; nada de jargão de empresa, banco, lei ou
  máquina (patente, CNPJ, hipoteca, contrato de exclusividade, inspeção, rotor). No máximo UM detalhe por frase: "Ela
  mastigava chiclete sentada na minha mesa" é bom; "mastigava chiclete de uva sentada na minha mesa suja" é demais.
  Quem assiste entende quem quer o quê sem voltar o vídeo. Teste de 2026-10-26 ("O Leite do Chuchu"): estrutura boa,
  mas jargão e detalhe demais deixaram a história difícil de seguir.
- **Conflito entre pessoas, não processo.** O centro de cada cena é alguém fazendo algo contra alguém (tomar, mentir,
  humilhar, expulsar, confessar), não química, máquina ou burocracia. A característica da fruta é o gatilho, não a
  aula: aparece no que o personagem sente ou faz ("Ai! Essa tampa arde. Deve ser o tempero."), nunca explicada em voz
  alta ("pimentão doce desmaia com pimenta forte", "o chuchu sugou o veneno").
- **Confissão com resistência**: quem é pego nega ou desconversa ao menos uma vez antes de ceder. Confessar na
  primeira pergunta (ou gritar o próprio motivo: "Eu devo oitenta mil de aposta!") é fraco.
- **Criança ou bebê só mencionado**: pode existir na história (gravidez, filho), mas nunca está presente na cena nem
  aparece em imagem (ver "O que NUNCA fazer"); a cena mostra os adultos ou um objeto (sapatinho, berço vazio, exame).
- **A vilã tem motivo e plano** (inveja, dívida, medo de perder o filho, ganância) e é esperta: o plano dela quase dá
  certo. Vilã só malvada, sem razão, é fraca.
- **Toda virada é plantada.** Antes de cada revelação o público viu pelo menos uma pista (um objeto, um gesto, uma fala
  estranha) que só faz sentido depois. Revelação que aparece do nada (ex.: "ele está desempregado" só na Parte 3) é
  proibida.
- **Gancho final (Partes 1 e 2) é um fato novo**, dito de preferência por outro personagem, que piora tudo ou vira o
  jogo ("Já vendi. E quem assinou o recibo foi você."). Nunca anunciar o que vai acontecer ("ela vai pagar caro",
  "eu ia mostrar quem manda").
- **Prova e justiça criativas**: a prova nasce de algo plantado na história. Nada de "pasta de documentos" ou
  "extratos guardados em segredo" aparecendo na hora certa.
- **Ritmo de série**: frases de 3 a 12 palavras; repetição dramática; tempo marcado ("Na quarta, ..."); cada frase
  traz informação nova. Cena é um momento encenado (quem, onde, o que faz, o que diz), não resumo de dias.
- **Falas com personalidade**: cada personagem fala de um jeito (a vilã com ironia e "querida"; o marido com desculpa
  e diminutivo). Toda fala carrega conflito ou informação; nada de "oi, tudo bem".
- **Tema frutas: a premissa usa a natureza da fruta ou do legume** (folha que cresce de novo, pimenta que arde, cebola
  que faz chorar, milho que estoura, abóbora que vira doce, coco que é duro por fora). Referência: no vídeo de 236 s
  do @novelinhafrute, o marido come as folhas da esposa coentro para ficar forte e vende a "fórmula"; a justiça vem da
  última folha. Não é uma história humana com fantasia de fruta.
- **Parte 3** fecha usando a pista plantada e termina na vitória concreta ou na cara de choque do antagonista, sem moral
  da história. **Justiça completa**: tudo o que a protagonista perdeu (dinheiro, casa, nome, dívida) volta ou fica
  claramente resolvido; nenhuma ponta solta.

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

### Exemplo de ritmo (não reutilize fatos, objetos, nomes ou falas)

Mesma Parte 1 nos dois formatos, só para mostrar o ritmo e as regras acima (199 palavras na narração; 19 falas no
diálogo, que começa no meio do conflito e segue em frente, sem rebobinar).

Narração com falas:

```
SOGRA: Essa carretinha agora é da minha família, Chuchu!
Mil e oitocentos reais. Um ano inteiro vendendo doce de abóbora na feira, moeda por moeda.
A carretinha era o meu emprego. Antes dela, eu carregava as caixas nas costas, três viagens por sábado.
No primeiro sábado com ela, vendi o dobro.
Dona Pimenta passou pela banca, contou as caixas vazias com o dedo e sorriu.
SOGRA: E quanto isso rende por mês, hein, querida?
Eu respondi. Ela anotou num papelzinho e guardou na bolsa.
Na quarta, o Pimentão me pediu a chave reserva.
MARIDO: É só pra mãe dar uma volta, Chu.
Eu dei. Eu sempre dava.
Na sexta, cheguei da colheita às seis. O quintal estava vazio. Só a marca dos pneus na lama.
Dona Abóbora veio correndo, de chinelo trocado.
ALIADA: Engataram na caminhonete e saíram pra cidade com pressa!
Liguei pro Pimentão. Caixa postal. Liguei de novo. Caixa postal.
Às oito, ele entrou em casa assobiando. A minha chave reserva estava pendurada no chaveiro da mãe dele.
Antes que eu abrisse a boca, Dona Pimenta parou na porta e jogou um papel dobrado em cima da mesa.
SOGRA: Já vendi. E quem assinou o recibo foi você.
```

Diálogo (sem narradora):

```
PROTAGONISTA (panicked): Pimentão, cadê a minha carretinha?!
MARIDO (mumbling, evasive): A mãe pegou emprestado, Chu.
PROTAGONISTA (breathless): Mil e oitocentos reais! Um ano de doce de abóbora!
MARIDO (dismissive): É só uma volta. Ela devolve.
PROTAGONISTA (shaky, pleading): Atende, Dona Pimenta... atende!
PROTAGONISTA (whispering): Caixa postal. De novo.
CARTELA: NO QUINTAL
ALIADA (out of breath): Chuchu! Engataram na caminhonete e foram pra cidade!
PROTAGONISTA (wary): A minha sogra nem dirige, Dona Abóbora.
ALIADA (worried): Tinha um homem de chapéu no volante.
CARTELA: NAQUELA NOITE
MARIDO (too casual): Chegou cedo, amor? Janta pronta?
PROTAGONISTA (cold): Cadê a chave reserva da carretinha?
MARIDO (hesitant): Tá... com a mãe. Ela pediu.
PROTAGONISTA (sharp): E você deu, sem me perguntar.
SOGRA (fake sweet): Boa noite, querida. Vendeu bem no sábado?
PROTAGONISTA (cold, steady): Cadê a minha carretinha, Dona Pimenta?
SOGRA (smug): Aquela carretinha agora é da minha família.
PROTAGONISTA (furious): Eu paguei cada moeda!
SOGRA (smug, final): Já vendi, querida. E quem assinou foi você.
PROTAGONISTA (horrified, whispering): Essa assinatura... é a minha?
```

## Regras de hook (primeiros 3 segundos)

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
  dedo apontado), nunca pose ou personagem parado olhando. É o primeiro quadro do vídeo.
- **Pergunta na tela** (`pergunta_tela` de cada parte): até 6 palavras, termina em "?", é a dúvida que o hook
  abre, sem entregar a resposta nem a virada. Fica no alto da tela nos 3 primeiros segundos; convida a
  "adivinhar" e a ficar até o fim (o vídeo de 2,9 mi do acervo é só uma pergunta na tela + promessa de
  revelação). Ex.: "QUEM PAGOU A CARRETINHA?", "ELA VAI DESCOBRIR?". Diferente da `pergunta_engajamento`
  (opinião, vai no post e no comentário fixado).
- Na montagem (seção "Preset de edição"): efeito sonoro de impacto em 0 s (som antes ou junto da primeira
  palavra), corte para close até 2,5 s e legenda de no máximo 2 palavras no hook.

## CTA (fim de cada parte)

Final enxuto (2026-10-25): **o cliffhanger é a última fala da parte**. Depois dele, só uma voz curta e a cartela;
nada de pergunta falada (a tensão cai bem onde se decide assistir até o fim).

Variante A (padrão): voz "Parte 2 no perfil." + cartela "CONTINUA... / PARTE 2 NO PERFIL".
Variante B (teste): voz "Comenta JUSTIÇA pra Parte 2." + cartela "CONTINUA... / COMENTA JUSTIÇA".
A pergunta de opinião ("Você perdoaria?", "Quem está errado aqui?", "O que você faria no meu lugar?") vai na
legenda do post e no comentário fixado, não na voz.

Parte 3 fecha a história no desfecho, sem voz depois; o convite "Se você passou por algo parecido, comenta aqui."
vai no post e no comentário fixado.
O desfecho da Parte 3 termina numa imagem concreta da vida nova da protagonista, nunca em provérbio ou moral ("a justiça tarda mas não falha", "a mentira tem perna curta").

## Identidade visual

- Animação 3D estilizada (ver "Estilo de render"), luz quente, cenários brasileiros: cozinha de casa de interior, varanda, igreja, cartório, hospital, quintal com varal. Os cenários também são 3D: nada de foto de fundo.
- Uma imagem por cena; 6 a 9 cenas por parte, mais a imagem do hook.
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
| Desfecho (Parte 3) | "wide shot, golden hour light, protagonist standing tall" | zoom-out lento |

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
