"""
Etapa 2c da esteira (modo lipsync, paga): falas EM CENA e APARTES viram clipe com a boca sincronizada.

Para cada grupo de falas (falas seguidas do mesmo personagem na mesma imagem, EM CENA ou APARTE), a imagem da cena +
o trecho da NOSSA voz (voz/parte_N.mp3, Gemini TTS com voz fixa por personagem) vão para o InfiniteTalk 480p na
WaveSpeed (rota G do teste de 2026-11-08). Agrupar evita pagar várias vezes o mínimo de 3 s e o arredondamento.
CONTRAPLANO e cartela continuam imagem com zoom/pan; clipe que falha também cai no zoom/pan (montar_video.py).

    python src/lipsync_cenas.py --dry-run     # grupos, custo e teto da história mais recente; não gasta nada
    python src/lipsync_cenas.py               # mostra o custo, pergunta e gera
    python src/lipsync_cenas.py --sim         # sem pergunta (o teto do config.yaml continua valendo)

Saída: lipsync/<hash>.mp4 (cache: a chave é o hash da imagem + áudio + parâmetros; clipe que existe nunca é gerado de
novo; para refazer, apague o arquivo) e lipsync/lipsync.json (grupos, status, custo estimado e o custo real da rodada,
pela diferença do saldo da WaveSpeed). Parâmetros e teto em config.yaml.
"""
import argparse
import hashlib
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from config import ler_config
from gerar_roteiro import RAIZ, imagens_da_parte, ultima_historia

TIPOS_COM_BOCA = ("em_cena", "aparte")
PRECO_IMAGEM_PADRAO = 0.0336


# ---------------------------------------------------------------- grupos (sem API)

def grupos_lipsync(tempos_parte: dict) -> list[dict]:
    """Falas seguidas EM CENA/APARTE do mesmo personagem na mesma imagem viram um grupo (um clipe). Cartela, troca de
    falante, de imagem ou de tipo (contraplano) fecham o grupo."""
    grupos = []
    for k, s in enumerate(tempos_parte["segmentos"]):
        tipo = s.get("tipo_fala") or "em_cena"
        if tipo not in TIPOS_COM_BOCA:
            continue
        ultimo = grupos[-1] if grupos else None
        if (ultimo and ultimo["segmentos"][-1] == k - 1 and ultimo["falante"] == s.get("falante")
                and ultimo["cena"] == s["cena"] and not (s.get("cartela") or "").strip()):
            ultimo["segmentos"].append(k)
            ultimo["fim"] = s["fim"]
        else:
            grupos.append({"cena": s["cena"], "falante": s.get("falante"), "tipo": tipo, "segmentos": [k],
                           "inicio": s["inicio"], "fim": s["fim"]})
    for g in grupos:
        g["duracao"] = round(g["fim"] - g["inicio"], 3)
    return grupos


def segundos_cobrados(duracao: float, cfg_ls: dict) -> int:
    return max(math.ceil(duracao - 1e-6), cfg_ls["minimo_s"])


def chave(imagem: bytes, audio: bytes, cfg_ls: dict) -> str:
    params = {k: cfg_ls[k] for k in ("modelo", "resolucao", "seed", "prompt")}
    h = hashlib.sha256()
    for parte in (imagem, audio, json.dumps(params, sort_keys=True).encode()):
        h.update(hashlib.sha256(parte).digest())
    return h.hexdigest()[:24]


# ---------------------------------------------------------------- arquivos

def imagem_da_cena(pasta: Path, parte: int, cena: int) -> Path | None:
    return next(iter(sorted((pasta / "imagens" / f"parte_{parte}").glob(f"cena_{cena:02d}.*"))), None)


def cortar_audio(ffmpeg: str, pasta: Path, parte: int, g: dict, k: int) -> Path:
    """O trecho da voz da parte que cobre o grupo (o mesmo áudio que a montagem toca nesse intervalo)."""
    from montar_video import rodar

    voz = pasta / "voz" / f"parte_{parte}.mp3"
    destino = nome_do_trecho(pasta, parte, g, k, voz.stat().st_size)
    destino.parent.mkdir(parents=True, exist_ok=True)
    if not destino.exists():
        # trechos de uma voz anterior deste grupo (outro início, duração ou mp3) não servem mais
        for velho in destino.parent.glob(f"parte_{parte}_grupo_{k:02d}*.wav"):
            velho.unlink()
        rodar([ffmpeg, "-y", "-loglevel", "error", "-ss", f"{g['inicio']:.3f}", "-t", f"{g['duracao']:.3f}",
               "-i", str(voz), "-ac", "1", "-ar", "24000", str(destino)])
    return destino


def nome_do_trecho(pasta: Path, parte: int, g: dict, k: int, tamanho_voz: int) -> Path:
    """O nome leva o início, a duração e o tamanho do mp3 da parte: se a voz for refeita (tempos ou arquivo mudam), o
    trecho é recortado de novo. Sem isso o clipe era gerado (e pago) com a boca seguindo a voz antiga. O comando do
    ffmpeg não mudou, então o trecho de uma voz que não mudou sai com os mesmos bytes e o cache dos clipes vale."""
    return (pasta / "voz" / "lipsync" /
            f"parte_{parte}_grupo_{k:02d}_{round(g['inicio'] * 1000)}_{round(g['duracao'] * 1000)}_{tamanho_voz}.wav")


def plano(pasta: Path, roteiro: dict, tempos: dict, cfg: dict, ffmpeg: str, partes: list[int] | None) -> list[dict]:
    cfg_ls, itens = cfg["lipsync"], []
    for p in roteiro["partes"]:
        n = p["numero"]
        if partes and n not in partes:
            continue
        for k, g in enumerate(grupos_lipsync(tempos[n]), start=1):
            img = imagem_da_cena(pasta, n, g["cena"])
            audio = cortar_audio(ffmpeg, pasta, n, g, k) if (pasta / "voz" / f"parte_{n}.mp3").exists() else None
            item = {**g, "parte": n, "grupo": k, "imagem": img, "audio": audio,
                    "custo": round(segundos_cobrados(g["duracao"], cfg_ls) * cfg_ls["preco_por_s"], 4)}
            if img and audio:
                item["chave"] = chave(img.read_bytes(), audio.read_bytes(), cfg_ls)
                item["destino"] = pasta / "lipsync" / f"{item['chave']}.mp4"
            itens.append(item)
    return itens


def custo_imagens(pasta: Path, roteiro: dict) -> tuple[float, float]:
    """(já gasto, a gastar) com imagens: imagens.json registra as geradas; as que faltam pelo preço padrão."""
    from gerar_imagens import PRECO_POR_IMAGEM

    reg = pasta / "imagens" / "imagens.json"
    feitas = json.loads(reg.read_text(encoding="utf-8")).get("imagens", []) if reg.exists() else []
    gasto = sum(PRECO_POR_IMAGEM.get(i.get("modelo"), PRECO_IMAGEM_PADRAO) for i in feitas)
    faltam = sum(1 for p in roteiro["partes"] for i, _, _ in imagens_da_parte(p)
                 if imagem_da_cena(pasta, p["numero"], i) is None)
    return round(gasto, 4), round(faltam * PRECO_IMAGEM_PADRAO, 4)


# ---------------------------------------------------------------- WaveSpeed

def saldo(cli) -> float | None:
    from animar_cenas import chamar_wavespeed

    try:
        return float(chamar_wavespeed(cli, "GET", "/balance").get("balance"))
    except Exception:   # noqa: BLE001 - saldo é só para o relatório; nunca derruba a etapa
        return None


def gerar_clipe(item: dict, cfg: dict, chave_api: str) -> dict:
    """Envia imagem e áudio, cria a tarefa, faz polling com timeout e baixa o mp4; até `tentativas` vezes. Nunca
    levanta: devolve o registro com status ok/falhou (falhou = a cena cai para zoom/pan na montagem)."""
    import httpx

    from animar_cenas import MIME, chamar_wavespeed

    cfg_ls = cfg["lipsync"]
    reg = {k: item[k] for k in ("parte", "grupo", "cena", "falante", "tipo", "inicio", "fim", "duracao", "custo")}
    reg["arquivo"] = f"lipsync/{item['destino'].name}"
    inicio = time.time()
    tarefa = None   # sobrevive às tentativas: tarefa criada é tarefa cobrada
    for tentativa in range(1, cfg_ls["tentativas"] + 1):
        try:
            with httpx.Client(headers={"Authorization": f"Bearer {chave_api}"}, timeout=120, follow_redirects=True) as cli:
                if tarefa is None:
                    img = item["imagem"]
                    url_img = chamar_wavespeed(cli, "POST", "/media/upload/binary", files={"file": (
                        img.name, img.read_bytes(), MIME.get(img.suffix.lower(), "image/png"))})["download_url"]
                    url_audio = chamar_wavespeed(cli, "POST", "/media/upload/binary", files={"file": (
                        item["audio"].name, item["audio"].read_bytes(), "audio/wav")})["download_url"]
                    tarefa = chamar_wavespeed(cli, "POST", f"/{cfg_ls['modelo']}", json={
                        "image": url_img, "audio": url_audio, "prompt": cfg_ls["prompt"],
                        "resolution": cfg_ls["resolucao"], "seed": cfg_ls["seed"]})
                    reg["predicao"] = tarefa["id"]
                else:
                    # a tentativa anterior parou no meio (tempo-limite, rede) com a tarefa ainda viva: continua a
                    # consultar a mesma. Criar outra pagaria o clipe duas vezes se a primeira terminasse depois.
                    print(f"    parte {item['parte']} grupo {item['grupo']}: retomando a tarefa {tarefa['id']}",
                          flush=True)
                t0 = time.time()
                while True:
                    estado = chamar_wavespeed(cli, "GET", f"/predictions/{tarefa['id']}/result")
                    if estado.get("status") == "completed":
                        break
                    if estado.get("status") in ("failed", "cancelled", "timeout", "deleted"):
                        tarefa = None   # esta acabou sem clipe: a próxima tentativa cria uma nova
                        raise RuntimeError(f"{estado.get('status')}: {estado.get('error', '')}")
                    if time.time() - t0 > cfg_ls["espera_max_min"] * 60:
                        raise RuntimeError(f"ainda '{estado.get('status')}' depois de {cfg_ls['espera_max_min']} min")
                    time.sleep(cfg_ls["consulta_s"])
                video = httpx.get(estado["outputs"][0], timeout=300, follow_redirects=True)
                video.raise_for_status()
            item["destino"].parent.mkdir(parents=True, exist_ok=True)
            item["destino"].write_bytes(video.content)
            reg.update(status="ok", tentativas=tentativa, predicao=tarefa["id"])
            reg.pop("erro", None)
            break
        except Exception as e:   # noqa: BLE001 - um grupo que falha não derruba a história
            reg.update(status="falhou", tentativas=tentativa, erro=f"{type(e).__name__}: {e}"[:300])
            print(f"    parte {item['parte']} grupo {item['grupo']}: tentativa {tentativa} falhou — {reg['erro']}",
                  flush=True)
    reg["tempo_s"] = round(time.time() - inicio, 1)
    if reg["status"] == "ok":
        print(f"    parte {item['parte']} grupo {item['grupo']} ({item['falante']}, {item['duracao']:.1f} s): ok em "
              f"{reg['tempo_s']:.0f} s", flush=True)
    return reg


# ---------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pasta", type=Path, help="pasta da história em output/ (padrão: a mais recente)")
    ap.add_argument("--partes", type=int, nargs="+", help="só estas partes")
    ap.add_argument("--limite", type=int, help="gera no máximo N grupos nesta rodada (piloto)")
    ap.add_argument("--sim", action="store_true", help="não pergunta antes de gastar (o teto continua valendo)")
    ap.add_argument("--dry-run", action="store_true", help="mostra grupos, custo e teto; não chama a API")
    args = ap.parse_args()
    load_dotenv(RAIZ / ".env")
    from montar_video import INSTALAR_FFMPEG, achar_ffmpeg

    cfg = ler_config()
    cfg_ls = cfg["lipsync"]
    ffmpeg = achar_ffmpeg()
    if not ffmpeg:
        print(INSTALAR_FFMPEG, file=sys.stderr)
        return 1
    pasta = args.pasta.resolve() if args.pasta else ultima_historia()
    if pasta is None or not (pasta / "voz" / "tempos.json").exists():
        print("Precisa de roteiro.json e voz/tempos.json (rode o roteiro e a voz antes).", file=sys.stderr)
        return 1
    roteiro = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
    if roteiro.get("formato") != "dialogo":
        print("O modo lipsync é do formato diálogo (cada fala com seu tipo).", file=sys.stderr)
        return 1
    tempos = {p["numero"]: p for p in json.loads((pasta / "voz" / "tempos.json").read_text(encoding="utf-8"))["partes"]}
    itens = plano(pasta, roteiro, tempos, cfg, ffmpeg, args.partes)
    prontos = [i for i in itens if i.get("destino") and i["destino"].exists()]
    sem_imagem = [i for i in itens if not i["imagem"]]
    pendentes = [i for i in itens if i.get("destino") and not i["destino"].exists()]
    if args.limite is not None:
        pendentes = pendentes[:args.limite]
    falas = [s for p in tempos.values() for s in p["segmentos"]]
    por_tipo = {t: sum((s.get("tipo_fala") or "em_cena") == t for s in falas) for t in ("em_cena", "contraplano", "aparte")}
    gasto_img, falta_img = custo_imagens(pasta, roteiro)
    custo_ls_total = sum(i["custo"] for i in itens)
    custo_agora = sum(i["custo"] for i in pendentes)
    previsto = gasto_img + falta_img + custo_ls_total

    print(f"História: {roteiro['titulo']}  ({pasta.name}) | modo_animacao no config: {cfg['modo_animacao']}")
    print(f"Falas: {len(falas)} ({por_tipo['em_cena']} em cena, {por_tipo['contraplano']} contraplano, "
          f"{por_tipo['aparte']} aparte) -> {len(itens)} grupos com boca ({sum(len(i['segmentos']) for i in itens)} "
          f"falas agrupadas)")
    print(f"Modelo: {cfg_ls['modelo']} {cfg_ls['resolucao']} | US$ {cfg_ls['preco_por_s']}/s, mínimo {cfg_ls['minimo_s']} s")
    print(f"Clipes: {len(itens)} no plano, {len(prontos)} prontos (cache), {len(pendentes)} a gerar agora "
          f"-> US$ {custo_agora:.2f}" + (f" | {len(sem_imagem)} sem imagem (rode a etapa de imagens)" if sem_imagem else ""))
    print(f"Custo previsto da história: imagens US$ {gasto_img + falta_img:.2f} (US$ {falta_img:.2f} a gerar) + "
          f"lip-sync US$ {custo_ls_total:.2f} = US$ {previsto:.2f} (teto US$ {cfg['teto_usd_historia']:.2f})")
    if args.dry_run:
        for i in itens:
            estado = "cache" if i in prontos else "sem imagem" if not i["imagem"] else "a gerar"
            print(f"  parte {i['parte']} grupo {i['grupo']:02d} cena {i['cena']:02d} {i['falante']:13s} {i['tipo']:8s} "
                  f"{i['duracao']:5.1f} s ({len(i['segmentos'])} fala{'s' if len(i['segmentos']) > 1 else ''}) "
                  f"US$ {i['custo']:.2f} [{estado}]")
        print("Dry-run: nada foi enviado.")
        if previsto > cfg["teto_usd_historia"]:
            print(f"AVISO: o previsto (US$ {previsto:.2f}) passa do teto de US$ {cfg['teto_usd_historia']:.2f}.")
            return 2   # o run.py para antes de gastar com imagens
        return 0
    if previsto > cfg["teto_usd_historia"]:
        print(f"Parado: o custo previsto (US$ {previsto:.2f}) passa do teto de US$ {cfg['teto_usd_historia']:.2f} "
              "(config.yaml).", file=sys.stderr)
        return 1
    if not pendentes:
        print("Nada a gerar.")
        return 0
    chave_api = os.environ.get("WAVESPEED_API_KEY")
    if not chave_api:
        print("Falta WAVESPEED_API_KEY no .env.", file=sys.stderr)
        return 1
    if not args.sim and input(f"Gerar {len(pendentes)} clipes com lip-sync (~US$ {custo_agora:.2f})? [s/N] ").strip().lower() != "s":
        print("Cancelado; nada foi gasto.")
        return 0

    import httpx

    with httpx.Client(headers={"Authorization": f"Bearer {chave_api}"}, timeout=60) as cli:
        antes = saldo(cli)
        with ThreadPoolExecutor(max_workers=3) as pool:
            registros = list(pool.map(lambda i: gerar_clipe(i, cfg, chave_api), pendentes))
        depois = saldo(cli)
    indice = pasta / "lipsync" / "lipsync.json"
    anterior = json.loads(indice.read_text(encoding="utf-8")) if indice.exists() else {"rodadas": [], "grupos": []}
    novos = {(r["parte"], r["grupo"]): r for r in registros}
    grupos = [r for r in anterior["grupos"] if (r["parte"], r["grupo"]) not in novos] + registros
    for i in prontos:   # o que veio do cache entra no índice para a montagem
        if not any(g["parte"] == i["parte"] and g["grupo"] == i["grupo"] for g in grupos):
            grupos.append({**{k: i[k] for k in ("parte", "grupo", "cena", "falante", "tipo", "inicio", "fim",
                                                "duracao", "custo")}, "arquivo": f"lipsync/{i['destino'].name}",
                           "status": "cache"})
    real = round(antes - depois, 4) if antes is not None and depois is not None else None
    anterior["rodadas"].append({"data": date.today().isoformat(), "gerados": sum(r["status"] == "ok" for r in registros),
                                "falharam": sum(r["status"] == "falhou" for r in registros),
                                "custo_estimado_usd": round(sum(r["custo"] for r in registros if r["status"] == "ok"), 4),
                                "custo_real_usd": real, "saldo_antes": antes, "saldo_depois": depois})
    anterior.update(modelo=cfg_ls["modelo"], resolucao=cfg_ls["resolucao"],
                    grupos=sorted(grupos, key=lambda g: (g["parte"], g["grupo"])))
    indice.parent.mkdir(exist_ok=True)
    indice.write_text(json.dumps(anterior, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = sum(r["status"] == "ok" for r in registros)
    print(f"{ok}/{len(registros)} clipes gerados; custo real da rodada: "
          + (f"US$ {real:.2f} (saldo {antes:.2f} -> {depois:.2f})" if real is not None else "saldo indisponível"))
    falhas = [r for r in registros if r["status"] == "falhou"]
    for r in falhas:
        pendente = (f"; a tarefa {r['predicao']} pode ainda terminar na WaveSpeed (confira no painel antes de rodar de novo)"
                    if r.get("predicao") and "ainda '" in r["erro"] else "")
        print(f"  AVISO: parte {r['parte']} grupo {r['grupo']} falhou ({r['erro']}); a cena cai para zoom/pan{pendente}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
