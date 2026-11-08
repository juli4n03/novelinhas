"""
Relatório de uma história: custo por etapa (estimado e real), falas por tipo e o que virou lip-sync, contraplano ou
zoom/pan. Lê o que as etapas gravaram (imagens/imagens.json, clipes/clipes.json, lipsync/lipsync.json, voz/tempos.json)
e escreve relatorio_custos.csv na pasta da história.

    python src/relatorio_custos.py --pasta output/<data>-<slug>
"""
import argparse
import csv
import json
import sys
from pathlib import Path

from config import ler_config
from gerar_roteiro import ultima_historia

PRECO_IMAGEM_PADRAO = 0.0336


def ler(arq: Path) -> dict:
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def relatorio(pasta: Path) -> list[dict]:
    from gerar_imagens import PRECO_POR_IMAGEM

    cfg = ler_config()
    imagens = ler(pasta / "imagens" / "imagens.json").get("imagens", [])
    clipes = ler(pasta / "clipes" / "clipes.json")
    clipes = clipes.get("clipes", clipes if isinstance(clipes, list) else [])
    lipsync = ler(pasta / "lipsync" / "lipsync.json")
    tempos = ler(pasta / "voz" / "tempos.json").get("partes", [])
    falas = [s for p in tempos for s in p.get("segmentos", [])]
    tipos = {t: sum((s.get("tipo_fala") or "em_cena") == t for s in falas) for t in ("em_cena", "contraplano", "aparte")}
    grupos = lipsync.get("grupos", [])
    estado = {k: sum(g.get("status") == k for g in grupos) for k in ("ok", "cache", "falhou")}
    rodadas = lipsync.get("rodadas", [])
    reais = [r["custo_real_usd"] for r in rodadas if r.get("custo_real_usd") is not None]
    linhas = [
        {"etapa": "roteiro", "itens": "", "custo_estimado_usd": 0, "custo_real_usd": 0,
         "observacao": "Claude pela assinatura Max + Gemini Flash free tier"},
        {"etapa": "voz", "itens": len(falas), "custo_estimado_usd": 0, "custo_real_usd": 0,
         "observacao": f"Gemini TTS free tier; falas: {tipos['em_cena']} em cena, {tipos['contraplano']} contraplano, "
                       f"{tipos['aparte']} aparte"},
        {"etapa": "imagens", "itens": len(imagens),
         "custo_estimado_usd": round(sum(PRECO_POR_IMAGEM.get(i.get("modelo"), PRECO_IMAGEM_PADRAO) for i in imagens), 4),
         "custo_real_usd": "", "observacao": "pelo preço da página (a API de imagem não devolve o valor cobrado)"},
    ]
    if clipes:
        linhas.append({"etapa": "animar (clipes mudos)", "itens": len(clipes),
                       "custo_estimado_usd": round(sum(c.get("custo_usd") or 0 for c in clipes), 4),
                       "custo_real_usd": "", "observacao": "modo atual com --animar"})
    if grupos:
        linhas.append({"etapa": "lipsync", "itens": len(grupos),
                       "custo_estimado_usd": round(sum(g.get("custo", 0) for g in grupos if g.get("status") == "ok"), 4),
                       "custo_real_usd": round(sum(reais), 4) if reais else "",
                       "observacao": f"{lipsync.get('modelo')} {lipsync.get('resolucao')}: {estado['ok']} gerados, "
                                     f"{estado['cache']} do cache, {estado['falhou']} falharam (viraram zoom/pan); "
                                     f"{sum(len(g.get('segmentos', [])) or 1 for g in grupos)} falas com boca sincronizada; "
                                     f"real = diferença do saldo da WaveSpeed"})
    total_est = round(sum(l["custo_estimado_usd"] or 0 for l in linhas), 4)
    total_real = [l["custo_real_usd"] for l in linhas if l["etapa"] in ("lipsync",) and l["custo_real_usd"] != ""]
    linhas.append({"etapa": "TOTAL", "itens": "", "custo_estimado_usd": total_est,
                   "custo_real_usd": "", "observacao": f"teto US$ {cfg['teto_usd_historia']:.2f} (config.yaml); "
                                                       f"modo_animacao {cfg['modo_animacao']}"
                                                       + (f"; lip-sync real US$ {sum(total_real):.2f}" if total_real else "")})
    return linhas


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pasta", type=Path, help="pasta da história em output/ (padrão: a mais recente)")
    args = ap.parse_args()
    pasta = args.pasta.resolve() if args.pasta else ultima_historia()
    if pasta is None or not (pasta / "roteiro.json").exists():
        print("Nenhum roteiro.json encontrado.", file=sys.stderr)
        return 1
    linhas = relatorio(pasta)
    with (pasta / "relatorio_custos.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)
    for l in linhas:
        real = f" | real US$ {l['custo_real_usd']:.2f}" if isinstance(l["custo_real_usd"], (int, float)) and l["etapa"] == "lipsync" else ""
        print(f"  {l['etapa']:22s} {str(l['itens']):>4s} US$ {l['custo_estimado_usd']:>6.2f}{real}  {l['observacao']}")
    print(f"-> {pasta.name}/relatorio_custos.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
