"""
Etapa 1b (experimental): plano a plano. Transforma as partes de uma história pronta (roteiro + voz) numa lista de
planos no ritmo das referências: um plano gerado por frase (as longas viram dois), cada um com enquadramento e ação
próprios, em vez de recortes da mesma imagem. A voz não muda.

Gera uma história DERIVADA em output/<história>-planos/ (a original fica intacta), que as etapas seguintes
processam como qualquer outra:
    python src/gerar_planos.py --pasta output/<história> --partes 1          # Gemini de texto (free tier)
    python src/gerar_imagens.py --pasta output/<história>-planos             # uma imagem por plano (pago)
    python src/animar_cenas.py --pasta output/<história>-planos --cenas ...  # um clipe por plano (pago)
    python src/montar_video.py --pasta output/<história>-planos --partes 1   # sem recortes: um plano = uma geração

Por que (análise do acervo, 2026-10-25): as referências têm metade da nossa resolução e metade dos nossos cortes, mas
cada plano é uma geração nova com o personagem agindo (andar, entrar, apontar); os nossos "closes" eram recortes
ampliados da mesma imagem.
"""
import argparse
import copy
import json
import os
import shutil
import sys
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from gerar_roteiro import (
    BIBLE, OUTPUT, RAIZ, contar_palavras, gerar_com_gemini, ler_fichas, objeto, ultima_historia,
)

MAX_PLANO = 6.0          # s: frase mais longa que isso vira dois planos (as referências trocam a cada 4-6 s)
CORTE_HOOK = 2.5         # s: o hook vira dois planos (ação + close) se passar disto (bíblia, regras de hook)
MIN_PEDACO = 1.0         # s: nenhum pedaço de frase menor que isto
ENQUADRAMENTOS = [
    "wide shot", "medium shot", "medium close-up", "close-up on the face", "over-the-shoulder shot",
    "low angle shot", "high angle shot", "full body shot", "two-shot",
]
SUFIXO_FRUTAS = ("every character is an anthropomorphic fruit or vegetable, no human beings, no human hands, "
                 "no human faces, no children")


# ---------------------------------------------------------------- planos (pelos tempos da voz)

def partir(seg_tempo: dict, seg_roteiro: dict, corte: float) -> list[tuple[dict, dict]]:
    """Divide um segmento na pausa entre palavras mais perto de `corte` (s). Devolve [(tempo, roteiro), ...]."""
    palavras = seg_tempo["palavras"]
    if len(palavras) < 2:
        return [(seg_tempo, seg_roteiro)]
    meios = [((a["fim"] + b["inicio"]) / 2, k) for k, (a, b) in enumerate(zip(palavras, palavras[1:]), start=1)
             if (a["fim"] + b["inicio"]) / 2 - seg_tempo["inicio"] >= MIN_PEDACO
             and seg_tempo["fim"] - (a["fim"] + b["inicio"]) / 2 >= MIN_PEDACO]
    if not meios:
        return [(seg_tempo, seg_roteiro)]
    meio, k = min(meios, key=lambda m: abs(m[0] - corte))
    tokens = seg_roteiro["texto"].split()
    if len(tokens) == len(palavras):   # texto do TTS com a mesma contagem: corta no mesmo ponto, com pontuação
        textos = " ".join(tokens[:k]), " ".join(tokens[k:])
    else:
        textos = " ".join(w["texto"] for w in palavras[:k]), " ".join(w["texto"] for w in palavras[k:])
    pedacos = []
    for (ini, fim, ws), texto in zip(((seg_tempo["inicio"], meio, palavras[:k]), (meio, seg_tempo["fim"], palavras[k:])),
                                     textos):
        pedacos.append(({**seg_tempo, "inicio": ini, "fim": fim, "palavras": ws, "texto": texto},
                        {**seg_roteiro, "texto": texto}))
    return pedacos


def planos_da_parte(parte_roteiro: dict, parte_tempos: dict) -> list[dict]:
    """Um plano por frase (segmento); frase longa vira dois; hook longo vira ação + close; o CTA fica no plano do
    cliffhanger. Cada plano: {segmentos: [(tempo, roteiro)], inicio, fim, cena_origem, bloco, falante, texto}."""
    blocos = {i: c.get("bloco", "escalada") for i, c in enumerate(parte_roteiro["cenas"], start=1)}
    blocos[0] = "hook"
    planos = []
    for k, (st, sr) in enumerate(zip(parte_tempos["segmentos"], parte_roteiro["segmentos"])):
        if sr["tipo"] in ("cta", "pergunta", "fechamento") and planos:
            planos[-1]["segmentos"].append((st, sr))
            planos[-1]["fim"] = st["fim"]
            continue
        dur = st["fim"] - st["inicio"]
        if k == 0 and dur > CORTE_HOOK + MIN_PEDACO:
            pedacos = partir(st, sr, st["inicio"] + CORTE_HOOK)
        elif dur > MAX_PLANO:
            pedacos = partir(st, sr, st["inicio"] + dur / 2)
        else:
            pedacos = [(st, sr)]
        for j, (pt, pr) in enumerate(pedacos):
            planos.append({"segmentos": [(pt, pr)], "inicio": pt["inicio"], "fim": pt["fim"],
                           "cena_origem": st["cena"], "bloco": blocos.get(st["cena"], "escalada"),
                           "falante": st.get("falante", "protagonista"), "tipo": st["tipo"],
                           "texto": pr["texto"], "continua": j > 0})
    return planos


# ---------------------------------------------------------------- direção de cada plano (Gemini)

def prompt_direcao(roteiro: dict, parte: dict, planos: list[dict], fichas: dict[str, str]) -> str:
    elenco = "\n".join(f"- {p['papel']} ({p['nome']}): {fichas.get(p['papel'], '')[:160]}"
                       for p in roteiro.get("personagens", []) if p["papel"] in fichas)
    imagens = {0: parte.get("prompt_imagem_hook", "")} | {i: c["prompt_imagem"] for i, c in enumerate(parte["cenas"], 1)}
    linhas = []
    for k, p in enumerate(planos):
        quem = f"FALA de {p['falante']}" if p["falante"] != "protagonista" else "narração da protagonista"
        cont = " (continuação da frase do plano anterior: mostre outro ângulo ou o passo seguinte da ação)" \
            if p["continua"] else ""
        linhas.append(f"{k}. [{p['fim'] - p['inicio']:.1f}s, bloco {p['bloco']}, {quem}]{cont} \"{p['texto']}\"\n"
                      f"   imagem original da cena: {imagens.get(p['cena_origem'], '')[:400]}")
    return f"""Você é diretor de animação 3D de novelinhas curtas para TikTok (tema: {roteiro.get('tema')}).
A história "{roteiro['titulo']}" já tem roteiro e voz. Quebre a Parte {parte['numero']} em PLANOS no ritmo das
referências do canal: cada plano é uma imagem nova (depois animada por image-to-video), com ângulo e ação próprios.
Hoje cada cena tem uma imagem só e os "closes" são recortes dela; isso é o que estamos corrigindo.

Elenco (papel, nome, aparência; use só estes papéis):
{elenco}

Planos (um por item, na ordem; o tempo é quanto ele fica na tela):
{chr(10).join(linhas)}

Para cada plano, devolva (em inglês, menos "personagens"):
- "indice": o número do plano.
- "personagens": papéis que aparecem na imagem, separados por vírgula (no máximo 3). Vazio só em plano de objeto ou
  paisagem sem personagem.
- "enquadramento": um destes: {", ".join(ENQUADRAMENTOS)}.
- "acao": o que acontece no quadro, com SUJEITO e VERBO de ação física (andar, entrar, apontar, puxar, virar,
  bater a porta, cruzar os braços com força, correr até a cerca). Nunca pose parada ("standing", "looking").
  Com dois personagens, diga quem faz o quê.
- "cenario": o lugar, igual ao da imagem original da cena (mesma casa, mesmo quintal), em poucas palavras.
- "movimento": o movimento do clipe de 3 a 6 s que parte dessa imagem (o que o corpo faz em seguida).

Regras:
- Dois planos seguidos nunca têm o mesmo enquadramento; varie aberto, médio, close, por cima do ombro, contra-plongée.
- Plano de FALA: quem fala está na imagem, de frente ou três-quartos, em medium close-up ou close-up, gesticulando.
- Narração sobre sentimento da protagonista: close-up no rosto dela com a expressão.
- O plano 0 é o gancho: o pico da ação, algo acontecendo no primeiro quadro.
- Nada de humanos, crianças, multidão de gente, texto legível, marcas ou emblemas em veículos. Objeto sozinho em close:
  "no hands, no people" e "personagens" vazio.
"""


def esquema_direcao() -> dict:
    texto = {"type": "string"}
    plano = objeto({"indice": {"type": "integer"}, "personagens": texto,
                    "enquadramento": {"type": "string", "enum": ENQUADRAMENTOS},
                    "acao": texto, "cenario": texto, "movimento": texto})
    return objeto({"planos": {"type": "array", "items": plano}})


def prompt_imagem(papeis: list[str], d: dict, fichas: dict[str, str], estilo: str, tema: str) -> str:
    partes = [fichas[p] for p in papeis if p in fichas]
    partes += [d["acao"].rstrip("."), d["enquadramento"], d["cenario"].rstrip(".")]
    if tema == "frutas" and papeis:
        partes.append(SUFIXO_FRUTAS)
    return ", ".join(x.strip() for x in partes if x.strip()) + (f", {estilo}" if estilo else "")


# ---------------------------------------------------------------- história derivada

def derivar(roteiro: dict, tempos: dict, partes: list[int], direcoes: dict[int, list[dict]],
            planos: dict[int, list[dict]], fichas: dict[str, str], origem: str) -> tuple[dict, dict]:
    novo_rot = copy.deepcopy(roteiro)
    novo_rot["partes"] = [p for p in novo_rot["partes"] if p["numero"] in partes]
    novo_rot["titulo"] = f"{roteiro['titulo']} [plano a plano]"
    novo_rot["plano_a_plano"] = {"origem": origem, "data": date.today().isoformat(),
                                 "total_partes": len(roteiro["partes"])}
    novo_rot["fichas_elenco"] = fichas   # as etapas seguintes descrevem o elenco desta história, não o da bíblia atual
    novo_tempos = copy.deepcopy(tempos)
    novo_tempos["partes"] = [p for p in novo_tempos["partes"] if p["numero"] in partes]
    estilo, tema = roteiro.get("estilo_render", ""), roteiro.get("tema", "realista")
    for pr, pt in zip(novo_rot["partes"], novo_tempos["partes"]):
        n = pr["numero"]
        segs_r, segs_t, cenas = [], [], []
        for k, (plano, d) in enumerate(zip(planos[n], direcoes[n])):
            papeis = [x.strip() for x in d["personagens"].split(",") if x.strip() in fichas][:3]
            if plano["falante"] != "protagonista" and plano["falante"] in fichas and plano["falante"] not in papeis:
                papeis = [plano["falante"], *papeis][:3]   # quem fala aparece no plano
            prompt = prompt_imagem(papeis, d, fichas, estilo, tema)
            for st, sr in plano["segmentos"]:
                segs_t.append({**st, "cena": k})
                segs_r.append({**sr, "cena": k})
            if k == 0:
                pr.update({"prompt_imagem_hook": prompt, "personagens_hook": papeis, "movimento_hook": d["movimento"]})
            else:
                cenas.append({"narracao": plano["texto"], "falas": "", "personagens": papeis, "prompt_imagem": prompt,
                              "bloco": "hook" if plano["bloco"] == "hook" else plano["bloco"],
                              "enquadramento": d["enquadramento"], "movimento": d["movimento"]})
        pr["cenas"], pr["segmentos"], pt["segmentos"] = cenas, segs_r, segs_t
    novo_rot.setdefault("correcoes", []).append({
        "data": date.today().isoformat(), "plano_a_plano": True,
        "motivo": f"derivada de {origem}: um plano gerado por frase (partes {partes}); voz igual"})
    return novo_rot, novo_tempos


def main() -> int:
    load_dotenv(RAIZ / ".env")
    ap = argparse.ArgumentParser(description="Quebra partes prontas em planos (história derivada <pasta>-planos).")
    ap.add_argument("--pasta", type=Path, help="história em output/ (padrão: a mais recente)")
    ap.add_argument("--partes", type=int, nargs="+", default=[1], help="partes a quebrar (padrão: 1)")
    ap.add_argument("--bible", type=Path, default=BIBLE,
                    help="bíblia de onde vêm as fichas (história feita com um elenco antigo: a bíblia daquela época)")
    ap.add_argument("--sobrescrever", action="store_true", help="refaz a pasta derivada se ela já existir")
    ap.add_argument("--dry-run", action="store_true", help="mostra os planos pelos tempos da voz, sem chamar a API")
    args = ap.parse_args()

    pasta = args.pasta.resolve() if args.pasta else ultima_historia()
    if pasta is None or not (pasta / "voz" / "tempos.json").exists():
        print("Precisa de uma história com roteiro.json e voz/tempos.json (rode as etapas 1 e 3).", file=sys.stderr)
        return 1
    roteiro = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
    tempos = json.loads((pasta / "voz" / "tempos.json").read_text(encoding="utf-8"))
    if roteiro.get("formato") == "dialogo":
        print("Formato diálogo ainda não suportado (já é uma fala por cena).", file=sys.stderr)
        return 1
    fichas = ler_fichas(args.bible.read_text(encoding="utf-8"), roteiro.get("tema", "realista"))
    por_numero_r = {p["numero"]: p for p in roteiro["partes"]}
    por_numero_t = {p["numero"]: p for p in tempos["partes"]}
    planos = {n: planos_da_parte(por_numero_r[n], por_numero_t[n]) for n in args.partes}

    print(f"História: {roteiro['titulo']}  ({pasta.name})")
    for n, lista in planos.items():
        durs = [p["fim"] - p["inicio"] for p in lista]
        print(f"  Parte {n}: {len(lista)} planos (antes: {len(por_numero_r[n]['cenas']) + 1} imagens), "
              f"{min(durs):.1f}-{max(durs):.1f} s")
        for k, p in enumerate(lista):
            print(f"    {k:2d} {p['inicio']:5.1f}-{p['fim']:5.1f}s cena {p['cena_origem']} {p['falante']:12s} {p['texto'][:60]}")
    if args.dry_run:
        return 0

    destino = OUTPUT / f"{pasta.name}-planos"
    if destino.exists() and not args.sobrescrever:
        print(f"{destino.name} já existe; use --sobrescrever.", file=sys.stderr)
        return 1
    modelo = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
    direcoes, avisos = {}, []
    for n in args.partes:
        print(f"  Parte {n}: direção dos planos ({modelo}, free tier)...", flush=True)
        resposta = gerar_com_gemini(prompt_direcao(roteiro, por_numero_r[n], planos[n], fichas), modelo,
                                    esquema_direcao())["planos"]
        por_indice = {d["indice"]: d for d in resposta}
        if sorted(por_indice) != list(range(len(planos[n]))):
            print(f"Parte {n}: o modelo devolveu {len(resposta)} planos para {len(planos[n])}; rode de novo.",
                  file=sys.stderr)
            return 1
        direcoes[n] = [por_indice[k] for k in range(len(planos[n]))]
        for k, (a, b) in enumerate(zip(direcoes[n], direcoes[n][1:]), start=1):
            if a["enquadramento"] == b["enquadramento"]:
                avisos.append(f"Parte {n} planos {k - 1}/{k}: mesmo enquadramento ({b['enquadramento']})")

    novo_rot, novo_tempos = derivar(roteiro, tempos, args.partes, direcoes, planos, fichas, pasta.name)
    if destino.exists():
        shutil.rmtree(destino)
    (destino / "voz").mkdir(parents=True)
    for n in args.partes:
        shutil.copy2(pasta / "voz" / f"parte_{n}.mp3", destino / "voz" / f"parte_{n}.mp3")
    (destino / "voz" / "tempos.json").write_text(json.dumps(novo_tempos, ensure_ascii=False, indent=2), encoding="utf-8")
    (destino / "roteiro.json").write_text(json.dumps(novo_rot, ensure_ascii=False, indent=2), encoding="utf-8")
    for n in args.partes:
        print(f"\n  Parte {n}:")
        for k, d in enumerate(direcoes[n]):
            print(f"    {k:2d} {d['enquadramento']:22s} [{d['personagens']}] {d['acao'][:80]}")
    for a in avisos:
        print(f"  AVISO: {a}")
    print(f"\nHistória derivada: {destino.name} ({sum(len(v) for v in planos.values())} planos)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
