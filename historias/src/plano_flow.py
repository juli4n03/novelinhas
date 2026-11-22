"""
Modo flow: transforma o roteiro (formato diálogo) no plano de tomadas para gerar à mão no Google Flow.

Cada tomada é um clipe do Flow com 1 ou 2 falas seguidas e no máximo 2 personagens no quadro; a esteira escreve o
prompt pronto de cada uma pelas seções "Formato Flow", "Flow: quem é quem", "Flow: vozes" e "Flow: molde do prompt"
da bíblia. Não chama API nenhuma e não gasta nada: os créditos são gastos no Flow, por você.

Uso:
    python src/plano_flow.py                              # história mais recente
    python src/plano_flow.py --pasta output/<data>-<slug>
    python src/plano_flow.py --dry-run                    # só imprime tomadas e créditos, não grava

Saída (dentro da pasta da história):
    flow/ROTEIRO_FLOW.md       -> o que fazer no Flow, tomada por tomada (prompt para colar, referências, nome do arquivo)
    flow/tomadas.json          -> o mesmo em dados (lido pela conferência e pela montagem)
    flow/referencias/<papel>   -> cópia das referências dos personagens usados (para subir em Elementos)
    flow/clipes/               -> onde você salva os clipes baixados do Flow (p1_t01.mp4, p1_t02.mp4, ...)
"""

import argparse
import json
import math
import re
import shutil
import sys
from pathlib import Path

from config import ler_config
from gerar_roteiro import BIBLE, contar_palavras, ler_estilos, ler_fichas, ler_itens, ultima_historia
from gerar_imagens import existente, pasta_referencias

CENARIO_PADRAO = "a simple Brazilian countryside home"


def ler_flow_bible(bible: str) -> dict[str, dict[str, str]]:
    return {"quem": ler_itens(bible, "Flow: quem é quem"), "voz": ler_itens(bible, "Flow: vozes"),
            "molde": ler_itens(bible, "Flow: molde do prompt")}


def limpar_fala(texto: str) -> str:
    """Tira as marcas do Gemini TTS (<laugh>, <sigh>...): no Flow a emoção vai na descrição da fala."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", texto)).strip()


def papeis(campo) -> list[str]:
    """'personagens' da cena vem como texto ("sogra, protagonista") ou lista."""
    itens = campo if isinstance(campo, list) else str(campo or "").split(",")
    return [p.strip() for p in itens if p.strip()]


def cenario_da_cena(prompt: str, fichas: dict[str, str], estilo: str) -> str:
    """O prompt de imagem sem as fichas e sem o sufixo de render: sobra enquadramento, ação e lugar."""
    for texto in [estilo, *sorted(fichas.values(), key=len, reverse=True)]:
        if texto:
            prompt = prompt.replace(texto, "")
    partes = [p.strip() for p in prompt.split(",")]
    return ", ".join(p for p in partes if p) or CENARIO_PADRAO


def falas_da_parte(parte: dict, fichas: dict[str, str], estilo: str) -> list[dict]:
    cenas = parte["cenas"]
    falas = []
    for i, c in enumerate(cenas, start=1):
        img = c.get("imagem") or c.get("reusar_imagem") or i
        origem = cenas[img - 1] if 1 <= img <= len(cenas) else c
        falas.append({
            "cena": i, "falante": c["falante"], "texto": limpar_fala(c["fala"]), "emocao": c.get("emocao", "").strip(),
            "tipo": c.get("tipo") or "em_cena", "reage": (c.get("reage") or "").strip(),
            "cartela": (c.get("cartela_antes") or "").strip(),
            "cenario": cenario_da_cena(origem.get("prompt_imagem", ""), fichas, estilo),
        })
    return falas


def no_quadro(fala: dict) -> list[str]:
    """Quem aparece: quem fala e, no contraplano, quem reage (no Flow toda fala sai de uma boca no quadro)."""
    quem = [fala["falante"]]
    if fala["tipo"] == "contraplano" and fala["reage"] and fala["reage"] != fala["falante"]:
        quem.append(fala["reage"])
    return quem


def segundos_necessarios(falas: list[dict], cfg: dict) -> float:
    palavras = sum(contar_palavras(f["texto"]) for f in falas)
    return (cfg["inicio_s"] + palavras / cfg["palavras_por_s"] + cfg["pausa_troca_s"] * (len(falas) - 1)
            + cfg["folga_fim_s"])


def duracao(falas: list[dict], cfg: dict) -> int | None:
    """Menor duração do Flow que cabe as falas; None se nem a maior cabe."""
    precisa = segundos_necessarios(falas, cfg)
    return next((d for d in sorted(cfg["duracoes_s"]) if d >= precisa), None)


def dividir_longas(falas: list[dict], cfg: dict) -> list[dict]:
    """Fala que não cabe no maior clipe vira pedaços seguidos, quebrados entre frases, cada um numa tomada (o roteiro
    não muda). Cada pedaço leva quantas frases couberem; uma frase que sozinha passa do maior clipe fica inteira e o
    plano avisa. `pedaco` ("1/3") vai para o ROTEIRO_FLOW.md e o tomadas.json."""
    maior = max(cfg["duracoes_s"])
    saida = []
    for f in falas:
        if segundos_necessarios([f], cfg) <= maior:
            saida.append(f)
            continue
        frases = [fr.strip() for fr in re.findall(r"[^.!?…]+[.!?…]*", f["texto"]) if fr.strip()]
        pedacos, atual = [], ""
        for fr in frases:
            junto = f"{atual} {fr}".strip()
            if atual and segundos_necessarios([{**f, "texto": junto}], cfg) > maior:
                pedacos.append(atual)
                atual = fr
            else:
                atual = junto
        pedacos.append(atual)
        if len(pedacos) == 1:
            saida.append(f)
            continue
        for i, texto in enumerate(pedacos):
            saida.append({**f, "texto": texto, "cartela": f["cartela"] if i == 0 else "",
                          "pedaco": f"{i + 1}/{len(pedacos)}"})
    return saida


def cabe_junto(tomada: list[dict], proxima: dict, cfg: dict) -> bool:
    if len(tomada) >= cfg["max_falas_tomada"] or proxima["cartela"]:
        return False
    if "aparte" in (proxima["tipo"], tomada[-1]["tipo"]):
        return False
    quem = {p for f in tomada + [proxima] for p in no_quadro(f)}
    return len(quem) <= 2 and duracao(tomada + [proxima], cfg) is not None


def agrupar(falas: list[dict], cfg: dict) -> list[list[dict]]:
    """Falas seguidas viram uma tomada enquanto couberem (duração, personagens, nº de falas); cartela e aparte cortam."""
    tomadas: list[list[dict]] = []
    for f in falas:
        if tomadas and cabe_junto(tomadas[-1], f, cfg):
            tomadas[-1].append(f)
        else:
            tomadas.append([f])
    return tomadas


def nome_quem(papel: str, flow: dict) -> str:
    return flow["quem"].get(papel) or "a background character dressed for their role"


def escrever_prompt(falas: list[dict], dur: int, flow: dict) -> str:
    molde = flow["molde"]
    quem = list(dict.fromkeys(p for f in falas for p in no_quadro(f)))
    if any(f["tipo"] == "aparte" for f in falas):
        camera = molde["camera_aparte"]
    elif any(f["tipo"] == "contraplano" for f in falas):
        reage = next(f["reage"] for f in falas if f["tipo"] == "contraplano")
        camera = molde["camera_contraplano"].format(reage=nome_quem(reage, flow))
    else:
        camera = molde["camera_dois"] if len(quem) > 1 else molde["camera_um"]
    linhas = [
        molde["abertura"].format(duracao=dur, cenario=falas[0]["cenario"]),
        molde["elenco"].format(quem="; ".join(nome_quem(p, flow) for p in quem)),
    ]
    for k, f in enumerate(falas):
        ordem = "" if len(falas) == 1 else ("First, " if k == 0 else "Then, ")
        falante = nome_quem(f["falante"], flow)
        linhas.append(molde["fala"].format(
            ordem=ordem, falante=falante if ordem else falante[0].upper() + falante[1:],
            voz=flow["voz"].get(f["falante"]) or flow["voz"].get("figurante", "a neutral adult voice"),
            emocao=f["emocao"] or "natural delivery", texto=f["texto"]))
    linhas.append(molde["fim"].format(camera=camera))
    return "\n\n".join(linhas)


def montar_plano(roteiro: dict, bible: str, cfg: dict) -> tuple[list[dict], list[str]]:
    tema = roteiro.get("tema", "frutas")
    fichas = ler_fichas(bible, tema)
    estilo = roteiro.get("estilo_render") or ler_estilos(bible, tema).get("cena", "")
    flow = ler_flow_bible(bible)
    faltam = [s for s in ("quem", "voz", "molde") if not flow[s]]
    if faltam:
        raise SystemExit(f"ERRO: a bíblia não tem as seções do Flow ({', '.join(faltam)})")
    plano, avisos = [], []
    for parte in roteiro["partes"]:
        n = parte["numero"]
        falas = dividir_longas(falas_da_parte(parte, fichas, estilo), cfg)
        for k, grupo in enumerate(agrupar(falas, cfg), start=1):
            dur = duracao(grupo, cfg)
            if dur is None:
                dur = max(cfg["duracoes_s"])
                avisos.append(f"Parte {n} tomada {k}: as falas precisam de ~{segundos_necessarios(grupo, cfg):.1f} s "
                              f"e o maior clipe tem {dur} s; encurte a fala no roteiro ou aceite o corte")
            quem = list(dict.fromkeys(p for f in grupo for p in no_quadro(f)))
            refs = []
            for p in quem:
                arq = existente(pasta_referencias(tema), p) if p in flow["quem"] else None
                if arq:
                    refs.append(arq.name)
                else:
                    avisos.append(f"Parte {n} tomada {k}: '{p}' não tem referência para o Flow (entra só descrito)")
            plano.append({
                "parte": n, "tomada": k, "arquivo": f"clipes/p{n}_t{k:02d}.mp4", "duracao_s": dur,
                "creditos": dur * cfg["creditos_por_s"], "personagens": quem, "referencias": refs,
                "cartela_antes": grupo[0]["cartela"], "cenas": [f["cena"] for f in grupo],
                "falas": [{k2: f[k2] for k2 in ("cena", "falante", "texto", "emocao", "tipo", "reage", "pedaco") if k2 in f}
                          for f in grupo],
                "prompt": escrever_prompt(grupo, dur, flow),
            })
    return plano, avisos


def resumo(plano: list[dict], cfg: dict) -> str:
    total = sum(t["creditos"] for t in plano)
    segundos = sum(t["duracao_s"] for t in plano)
    por_parte = {}
    for t in plano:
        por_parte.setdefault(t["parte"], []).append(t)
    linhas = [f"Parte {n}: {len(ts)} tomadas, {sum(t['duracao_s'] for t in ts)} s de clipe, "
              f"{sum(t['creditos'] for t in ts)} créditos" for n, ts in por_parte.items()]
    linhas.append(f"Total: {len(plano)} tomadas, {segundos} s, {total} créditos sem refação "
                  f"({100 * total / cfg['creditos_mes']:.0f}% dos {cfg['creditos_mes']} do mês)")
    return "\n".join(linhas)


def escrever_md(roteiro: dict, plano: list[dict], avisos: list[str], cfg: dict) -> str:
    nomes = ler_itens(BIBLE.read_text(encoding="utf-8"), "Flow: quem é quem")
    out = [f"# {roteiro.get('titulo', 'História')} — tomadas para o Google Flow", "",
           "Gere em https://labs.google/flow com, em todas as tomadas: **Vídeo → Elementos → 9:16 → "
           f"{cfg['modelo']} → {cfg['resolucao']} → x1**, e a duração indicada em cada uma.", "",
           "Para cada tomada: suba em Elementos as referências listadas (pasta `flow/referencias/`), cole o prompt, "
           "confira os créditos na tela, gere, baixe e salve com o nome indicado em `flow/clipes/`. Se a tomada sair "
           "ruim, gere de novo e salve por cima.", "", "```", resumo(plano, cfg), "```", ""]
    if avisos:
        out += ["## Avisos", ""] + [f"- {a}" for a in avisos] + [""]
    parte_atual = None
    for t in plano:
        if t["parte"] != parte_atual:
            parte_atual = t["parte"]
            out += [f"## Parte {parte_atual}", ""]
        out += [f"### P{t['parte']} · T{t['tomada']:02d} · {t['duracao_s']} s · {t['creditos']} créditos", ""]
        if t["cartela_antes"]:
            out += [f"Cartela antes (a montagem põe): **{t['cartela_antes']}**", ""]
        out += [f"- Salvar como: `flow/{t['arquivo']}`",
                f"- Elementos: {', '.join(f'`referencias/{p}`' for p in t['referencias']) or '(nenhum)'}"]
        out += [f"- {f['falante']} ({f['tipo']}{', pedaço ' + f['pedaco'] if f.get('pedaco') else ''}): {f['texto']}"
                for f in t["falas"]]
        out += ["", "```", t["prompt"], "```", ""]
    return "\n".join(out)


def copiar_referencias(plano: list[dict], tema: str, destino: Path) -> list[str]:
    avisos = []
    destino.mkdir(parents=True, exist_ok=True)
    for nome in sorted({r for t in plano for r in t["referencias"]}):
        arq = pasta_referencias(tema) / nome
        for velho in destino.glob(f"{arq.stem}.*"):
            velho.unlink()
        shutil.copy2(arq, destino / nome)
    return avisos


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pasta", type=Path, help="pasta da história em output/ (padrão: a mais recente)")
    ap.add_argument("--dry-run", action="store_true", help="só imprime tomadas e créditos; não grava nada")
    ap.add_argument("--forcar", action="store_true", help="refaz o plano mesmo com clipes já salvos de um plano diferente")
    args = ap.parse_args()

    pasta = args.pasta.resolve() if args.pasta else ultima_historia()
    if not pasta or not (pasta / "roteiro.json").exists():
        print("ERRO: nenhum roteiro.json encontrado (use --pasta)")
        return 1
    roteiro = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
    if roteiro.get("formato") != "dialogo":
        print("ERRO: o modo flow é do formato diálogo (cada fala de um personagem)")
        return 1
    cfg = ler_config()["flow"]
    if cfg["modelo"] and ler_config()["modo_animacao"] != "flow":
        print("AVISO: config.yaml não está em modo_animacao: flow (o plano sai mesmo assim)")
    plano, avisos = montar_plano(roteiro, BIBLE.read_text(encoding="utf-8"), cfg)

    print(f"História: {pasta.name}")
    print(resumo(plano, cfg))
    for a in avisos:
        print(f"  AVISO: {a}")
    if args.dry_run:
        for t in plano:
            falas = " / ".join(f"{f['falante']}: {f['texto']}" for f in t["falas"])
            print(f"  P{t['parte']} T{t['tomada']:02d} {t['duracao_s']}s {'+'.join(t['personagens'])}: {falas}")
        return 0

    flow_dir = pasta / "flow"
    anterior = flow_dir / "tomadas.json"
    salvos = sorted((flow_dir / "clipes").glob("*.mp4")) if (flow_dir / "clipes").exists() else []
    if anterior.exists() and salvos and not args.forcar:
        velho = json.loads(anterior.read_text(encoding="utf-8"))["tomadas"]
        if [(t["arquivo"], t["prompt"]) for t in velho] != [(t["arquivo"], t["prompt"]) for t in plano]:
            print(f"ERRO: já há {len(salvos)} clipe(s) em flow/clipes/ de um plano diferente deste; os nomes deixariam "
                  "de bater com as falas. Mova os clipes ou rode com --forcar.")
            return 1
    avisos += copiar_referencias(plano, roteiro.get("tema", "frutas"), flow_dir / "referencias")
    (flow_dir / "clipes").mkdir(parents=True, exist_ok=True)
    anterior.write_text(json.dumps({"modelo": cfg["modelo"], "resolucao": cfg["resolucao"], "avisos": avisos,
                                    "tomadas": plano}, ensure_ascii=False, indent=2), encoding="utf-8")
    (flow_dir / "ROTEIRO_FLOW.md").write_text(escrever_md(roteiro, plano, avisos, cfg), encoding="utf-8")
    print(f"Gravado: {flow_dir / 'ROTEIRO_FLOW.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
