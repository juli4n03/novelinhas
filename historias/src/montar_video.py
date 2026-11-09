"""
Etapa 4 da esteira: monta o vídeo 9:16 de cada parte.

O que entra em cada parte:
    - imagens com movimento (Ken Burns pelo bloco da cena) e troca de enquadramento a cada ~3s
      (plano aberto / close no rosto, rostos localizados pelo Gemini e guardados em imagens/rostos.json);
    - cenas animadas (clipes/parte_N/cena_XX.mp4, de src/animar_cenas.py) entram no lugar da imagem: o clipe
      toca do ponto em que a cena começa, sem som próprio, e segura o último quadro (com o mesmo Ken Burns das
      imagens) se a cena for mais longa;
    - dissolução curta quando a imagem muda, corte seco quando só o enquadramento muda;
    - narração (voz/parte_N.mp3) + trilha por clima (assets/trilha/, troca conforme o bloco, abaixa sob a voz)
      + efeitos (whoosh na mudança de bloco, impacto na virada e no final), tudo normalizado em -14 LUFS;
    - legendas de até 3 palavras sincronizadas por palavra;
    - cartela final: último quadro congelado em preto e branco com "CONTINUA..." (ou "FIM" na última parte).

Uso:
    python src/montar_video.py                                   # história mais recente
    python src/montar_video.py --pasta output/<data>-<slug> --partes 1 --sobrescrever
    python src/montar_video.py --sem-rostos                      # não chama o Gemini (close no centro)
    python src/montar_video.py --dry-run                         # mostra as tomadas sem renderizar

Saída:
    video/parte_N.mp4      -> 1080x1920, 30 fps, H.264 + AAC, pronto para postar
    video/parte_N.ass      -> legendas e cartela (dá para corrigir à mão e remontar)
    video/post_parte_N.txt -> legenda do post + hashtags
"""

import argparse
import glob
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv

from config import ler_config
from gerar_roteiro import (
    BIBLE, CARTELA_CTA, FECHAMENTO, RAIZ, TENTATIVAS_API, erro_transitorio, ler_cores_falas, ler_itens, ultima_historia,
)

LARGURA, ALTURA, FPS = 1080, 1920, 30
# TikTok só monetiza vídeo com 1 minuto ou mais: parte curta segura a última imagem (áudio com silêncio).
MIN_DURACAO_VIDEO = 61.0
ESCALA_KB = 2   # renderiza o zoom numa imagem 2x maior: sem isso o zoompan treme

# Ritmo (referências trocam de plano a cada 2-4s): corte na pausa entre palavras e na troca de falante.
MAX_PLANO, MIN_PLANO = 4.0, 1.5   # s por enquadramento
JANELA_PAUSA = 0.8       # até quanto (s) o corte anda para cair numa pausa entre palavras
ANTECIPA_CLIPE = 0.2     # o clipe da cena começa a andar 0,2s antes da fala (boca já em movimento)
DUR_DISSOLVE = 0.25      # flash branco quando o bloco da história muda
TRANSICAO = "fadewhite"
CLOSE_FRACAO = 0.6       # altura do close em relação à imagem (mais fechado borra a imagem de 1K)
DUR_CARTELA = 2.0

# Som
VOLUME_TRILHA = 0.30     # antes do ducking e da normalização
VOLUME_TRILHA_DIALOGO = 0.22   # vozes sussurradas do diálogo competiam com o piano (avaliação do Gemini)
VOLUME_WHOOSH, VOLUME_IMPACTO = 0.45, 0.9
ESTEREO = "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"   # voz é mono, trilha é estéreo
SFX = RAIZ / "assets" / "sfx"
# Clima da trilha por bloco (seção "Trilhas" da bíblia). O hook herda o clima da tomada seguinte.
CLIMA_POR_BLOCO = {
    "contexto": "tristeza", "escalada": "tristeza",
    "virada": "tensao", "cliffhanger": "tensao", "punch": "tensao",
    "desfecho": "redencao", "punch_final": "redencao",
}

PALAVRAS_POR_LEGENDA = 3
PAUSA_QUEBRA = 0.35   # silêncio (s) entre palavras que força nova legenda
# Legenda não termina nessas palavras ("NO CHÃO DA" / "COZINHA"): elas passam para a legenda seguinte.
FRACAS = set("a o as os um uma de da do das dos em no na nos nas e que meu minha meus minhas seu sua "
             "pra para com por ao à se me te lhe nem mas ou".split())

# Movimento por bloco (tabela "Direção de câmera" da bíblia). z = zoom; p = progresso 0..1 da tomada.
MOVIMENTO = {
    "hook":        {"z": "1+0.20*p",               "x": "centro"},
    "contexto":    {"z": "1.12",                   "x": "pan"},
    "escalada":    {"z": "1+0.10*p",               "x": "centro"},
    "virada":      {"z": "1+0.15*p",               "x": "centro"},
    "cliffhanger": {"z": "1+0.12*min(1,p/0.4)",    "x": "centro"},
    "desfecho":    {"z": "1.15-0.15*p",            "x": "centro"},
    # Cliffhanger + CTA ficam sobre a imagem da última cena: abre num enquadramento mais fechado.
    "punch":       {"z": "1.25+0.10*min(1,p/0.4)", "x": "centro"},
    "punch_final": {"z": "1.30-0.15*p",            "x": "centro"},
    "close":       {"z": "1+0.05*p",               "x": "centro"},
}
FINAIS = {"cliffhanger", "cta", "pergunta", "fechamento"}

# Seção "Preset de edição" da bíblia; os valores daqui só valem se a seção faltar.
PRESET_PADRAO = {"fonte": "Arial Black", "tamanho_legenda": "100", "contorno_legenda": "9", "topo_legenda": "1220",
                 "tamanho_nome": "46", "lufs": "-14", "pico_real": "-1.5", "release_ducking": "250",
                 "sfx_hook": "impacto", "corte_hook": "2.5", "palavras_legenda_hook": "2", "dur_pergunta_tela": "3.0",
                 "topo_pergunta": "300"}
PRESET = {**PRESET_PADRAO, **ler_itens(BIBLE.read_text(encoding="utf-8"), "Preset de edição")}
LUFS_ALVO = float(PRESET["lufs"])
PICO_REAL = float(PRESET["pico_real"])
RELEASE_DUCKING = int(PRESET["release_ducking"])
TOPO_LEGENDA = int(PRESET["topo_legenda"])
# gancho (bíblia, regras de hook)
SFX_HOOK = "" if PRESET["sfx_hook"] == "nenhum" else PRESET["sfx_hook"]
CORTE_HOOK = float(PRESET["corte_hook"])
PALAVRAS_LEGENDA_HOOK = int(PRESET["palavras_legenda_hook"])
DUR_PERGUNTA_TELA = float(PRESET["dur_pergunta_tela"])
TOPO_PERGUNTA = int(PRESET["topo_pergunta"])


def estilo_ass() -> str:
    """Cabeçalho ASS. Legenda ancorada pelo topo (alinhamento 8): se quebrar a linha cresce para baixo, e a etiqueta
    do falante (caixa colorida, BorderStyle 3: a cor da caixa vem de \\3c) fica sempre logo acima dela."""
    f, tam, cont, nome = PRESET["fonte"], int(PRESET["tamanho_legenda"]), int(PRESET["contorno_legenda"]), int(PRESET["tamanho_nome"])
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {LARGURA}
PlayResY: {ALTURA}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Legenda,{f},{tam},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,{cont},3,8,70,70,{TOPO_LEGENDA},1
Style: Nome,{f},{nome},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,1,0,3,10,0,2,0,0,0,1
Style: Pergunta,{f},66,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,1,0,3,16,0,8,90,90,{TOPO_PERGUNTA},1
Style: Cartela,{f},130,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,2,0,1,9,3,5,80,80,0,1
Style: CartelaSub,{f},60,&H0000E5FF,&H0000E5FF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,5,2,5,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


# Mensagem de ffmpeg ausente, com o instalador de cada sistema.
INSTALAR_FFMPEG = ("ffmpeg não encontrado. Instale com: "
                   + ("winget install Gyan.FFmpeg" if sys.platform == "win32" else "brew install ffmpeg")
                   + " (ou defina FFMPEG no ambiente).")


def achar_ffmpeg() -> str | None:
    """PATH, variável FFMPEG ou a pasta do winget (o PATH de terminais abertos antes da instalação não muda)."""
    candidatos = [os.environ.get("FFMPEG"), shutil.which("ffmpeg")]
    local = os.environ.get("LOCALAPPDATA", "")
    candidatos.append(os.path.join(local, "Microsoft", "WinGet", "Links", "ffmpeg.exe"))
    candidatos += sorted(glob.glob(os.path.join(local, "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "*", "bin", "ffmpeg.exe")))
    return next((c for c in candidatos if c and os.path.isfile(c)), None)


def rodar(cmd: list[str], cwd: Path | None = None) -> str:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg falhou ({r.returncode}):\n{r.stderr[-1500:]}")
    return r.stdout


def dimensoes(ffmpeg: str, img: Path) -> tuple[int, int]:
    ffprobe = str(Path(ffmpeg).with_name("ffprobe.exe" if ffmpeg.endswith(".exe") else "ffprobe"))
    w, h = rodar([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                  "-of", "csv=p=0", str(img)]).strip().split(",")[:2]
    return int(w), int(h)


def imagem_da_cena(pasta: Path, parte: int, cena: int) -> Path | None:
    return next(iter(sorted((pasta / "imagens" / f"parte_{parte}").glob(f"cena_{cena:02d}.*"))), None)


def clipe_da_cena(pasta: Path, parte: int, cena: int, pasta_clipes: str = "clipes") -> Path | None:
    clipe = pasta / pasta_clipes / f"parte_{parte}" / f"cena_{cena:02d}.mp4"
    return clipe if clipe.exists() else None


def duracao_midia(ffmpeg: str, arquivo: Path) -> float:
    ffprobe = str(Path(ffmpeg).with_name("ffprobe.exe" if ffmpeg.endswith(".exe") else "ffprobe"))
    return float(rodar([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(arquivo)]))


# ---------------------------------------------------------------- rostos (para os closes)

def detectar_rostos(pasta: Path, imagens: list[Path]) -> dict[str, list[list[int]]]:
    """Caixas dos rostos de cada imagem ([ymin, xmin, ymax, xmax] em 0-1000), com cache em imagens/rostos.json.

    Usa o Gemini de texto (free tier). Sem chave ou com erro, a imagem fica sem rostos e o close vai no centro.
    """
    cache_arq = pasta / "imagens" / "rostos.json"
    cache = json.loads(cache_arq.read_text(encoding="utf-8")) if cache_arq.exists() else {}
    faltam = [img for img in imagens if img.relative_to(pasta / "imagens").as_posix() not in cache]
    chave = os.environ.get("GEMINI_API_KEY", "")
    if faltam and chave and chave != "cole_sua_chave_aqui":
        from google import genai
        from google.genai import errors, types

        cliente = genai.Client(api_key=chave)
        esquema = {"type": "array", "items": {"type": "object", "properties": {
            "box_2d": {"type": "array", "items": {"type": "integer"}}}, "required": ["box_2d"]}}
        config = types.GenerateContentConfig(response_mime_type="application/json", response_schema=esquema)
        pedido = ("Find the faces of the people or characters in this image (for cartoon fruit or vegetable "
                  "characters, the face area). Return at most 3, largest first, as box_2d = "
                  "[ymin, xmin, ymax, xmax] normalized to 0-1000. Empty list if there is no face.")
        print(f"  Localizando rostos em {len(faltam)} imagens (Gemini)...", flush=True)
        for img in faltam:
            parte = types.Part.from_bytes(data=img.read_bytes(), mime_type="image/jpeg" if img.suffix == ".jpg" else "image/png")
            for tentativa in range(1, TENTATIVAS_API + 1):
                try:
                    r = cliente.models.generate_content(model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
                                                        contents=[parte, pedido], config=config)
                    caixas = [f["box_2d"] for f in json.loads(r.text or "[]") if len(f.get("box_2d", [])) == 4]
                    break
                except errors.APIError as e:
                    if not erro_transitorio(e) or tentativa == TENTATIVAS_API:
                        print(f"  AVISO: rostos de {img.name}: {e.code} {e.status}; close vai no centro")
                        caixas = None
                        break
                    time.sleep(20 * tentativa)
                except json.JSONDecodeError:
                    caixas = []
                    break
            if caixas is not None:
                cache[img.relative_to(pasta / "imagens").as_posix()] = caixas
        cache_arq.write_text(json.dumps(cache, indent=1), encoding="utf-8")
    return cache


def caixa_close(w: int, h: int, rosto: list[int] | None) -> tuple[int, int, int, int]:
    """Recorte 9:16 (x, y, largura, altura) em pixels: rosto no terço de cima, ~60% da altura da imagem."""
    ch = int(h * CLOSE_FRACAO)
    cw = int(ch * 9 / 16)
    if cw > w:
        cw, ch = w, int(w * 16 / 9)
    if rosto:
        y0, x0, y1, x1 = (v / 1000 for v in rosto)
        cx, cy = (x0 + x1) / 2 * w, (y0 + y1) / 2 * h
    else:
        cx, cy = w / 2, h * 0.35
    x = min(max(int(cx - cw / 2), 0), w - cw)
    y = min(max(int(cy - ch * 0.35), 0), h - ch)
    return x, y, cw - cw % 2, ch - ch % 2


# ---------------------------------------------------------------- tomadas

def tomadas(roteiro_parte: dict, tempos_parte: dict) -> list[dict]:
    """Junta segmentos seguidos que usam a mesma imagem numa tomada só.

    Exceção: o cliffhanger abre uma tomada nova (punch-in) mesmo sendo a mesma imagem.
    """
    blocos = {i: c.get("bloco", "escalada") for i, c in enumerate(roteiro_parte["cenas"], start=1)}
    blocos[0] = "hook"
    lista = []
    for s in tempos_parte["segmentos"]:
        bloco = blocos.get(s["cena"], "escalada")
        final = s["tipo"] in FINAIS
        if final:
            bloco = "punch_final" if bloco == "desfecho" else "punch"
        if lista and lista[-1]["cena"] == s["cena"] and lista[-1]["final"] == final:
            lista[-1]["fim"] = s["fim"]
        else:
            lista.append({"cena": s["cena"], "inicio": s["inicio"], "fim": s["fim"], "bloco": bloco, "final": final})
    # a pausa entre segmentos fica fora deles (gerar_voz): cada tomada vai até a seguinte começar, senão os buracos
    # somam e a imagem adianta em relação à voz
    if lista:
        lista[0]["inicio"] = 0.0
    for a, b in zip(lista, lista[1:]):
        a["fim"] = b["inicio"]
    return lista


def pausas_entre_palavras(segmentos: list[dict]) -> list[tuple[float, float]]:
    """(meio, tamanho) de cada pausa entre duas palavras seguidas: onde um corte não pega a voz no meio."""
    palavras = [w for s in segmentos for w in s["palavras"]]
    return [((a["fim"] + b["inicio"]) / 2, b["inicio"] - a["fim"]) for a, b in zip(palavras, palavras[1:])]


def inicios_de_fala(segmentos: list[dict]) -> set[float]:
    """Começo de cada fala de personagem: esse plano fica aberto (o falante está na imagem; o close iria num rosto
    qualquer, porque o cache de rostos não diz de quem é cada rosto)."""
    return {s["inicio"] for s in segmentos if e_fala(s)}


def trocas_de_falante(segmentos: list[dict]) -> list[float]:
    """Instantes em que outra voz começa (narração -> fala, fala -> narração): ali sempre entra um plano novo."""
    return [b["inicio"] for a, b in zip(segmentos, segmentos[1:])
            if a.get("falante", "protagonista") != b.get("falante", "protagonista")]


def cortes_do_trecho(ini: float, fim: float, pausas: list[tuple[float, float]]) -> list[float]:
    """Cortes internos de um trecho: planos de no máximo MAX_PLANO s, cada corte puxado para a pausa mais próxima
    (até JANELA_PAUSA s; entre pausas igualmente perto, a maior), sem deixar plano com menos de MIN_PLANO s."""
    n = math.ceil((fim - ini) / MAX_PLANO - 1e-6)
    cortes = []
    for j in range(1, n):
        ideal = ini + (fim - ini) * j / n
        anterior = cortes[-1] if cortes else ini
        perto = [(abs(m - ideal) - 0.5 * tam, m) for m, tam in pausas
                 if abs(m - ideal) <= JANELA_PAUSA and m - anterior >= MIN_PLANO and fim - m >= MIN_PLANO]
        cortes.append(min(perto)[1] if perto else ideal)
    return cortes


def corte_do_hook(ini: float, fim: float, pausas: list[tuple[float, float]]) -> float | None:
    """Primeiro corte do vídeo: a pausa entre palavras mais perto de CORTE_HOOK s, sem passar dele e sem deixar plano
    com menos de 1 s; sem pausa boa, o próprio CORTE_HOOK. None se o trecho já acaba antes."""
    limite = ini + CORTE_HOOK
    if fim - ini <= CORTE_HOOK + 0.5:
        return None
    perto = [m for m, _ in pausas if ini + 1.0 <= m <= limite and fim - m >= 1.0]
    return max(perto) if perto else limite


def planejar(lista: list[dict], rostos_da_cena, segmentos: list[dict], recortar: bool = True) -> list[dict]:
    """Quebra cada tomada em enquadramentos de 2-4s alternando aberto e close nos rostos (imagem ou clipe).

    Troca de falante abre plano novo; os outros cortes caem na pausa entre palavras mais próxima. Trecho com menos
    de MIN_PLANO s não vira plano: junta com o vizinho. O primeiro plano (gancho) corta para o close até CORTE_HOOK s.
    Plano em que começa uma fala é aberto, e a alternância recomeça dele.

    recortar=False (história plano a plano, src/gerar_planos.py): cada tomada já é um plano gerado com o próprio
    enquadramento; fica inteira e aberta, sem close por recorte.
    """
    if not recortar:
        return [{**t, "close": False, "rosto": None,
                 "dissolve": k > 0 and lista[k - 1]["bloco"] != t["bloco"] and lista[k - 1]["cena"] != t["cena"]}
                for k, t in enumerate(lista)]
    pausas = pausas_entre_palavras(segmentos)
    trocas = trocas_de_falante(segmentos)
    falas = inicios_de_fala(segmentos)
    planos = []
    for t in lista:
        # trechos da tomada separados pela troca de falante; trecho curto se junta ao anterior
        limites = [t["inicio"]]
        for x in trocas:
            if limites[-1] + MIN_PLANO <= x <= t["fim"] - MIN_PLANO:
                limites.append(x)
        limites.append(t["fim"])
        cortes = []
        for ini, fim in zip(limites, limites[1:]):
            if not planos and ini == limites[0]:
                # gancho (bíblia, regras de hook): o primeiro corte, para o close, sai até CORTE_HOOK s
                hook = corte_do_hook(ini, fim, pausas)
                cortes += [ini] + ([hook] + cortes_do_trecho(hook, fim, pausas) if hook else [])
            else:
                cortes += [ini] + cortes_do_trecho(ini, fim, pausas)
        cortes.append(t["fim"])
        rostos = rostos_da_cena(t["cena"])
        # mesma imagem da tomada anterior (punch-in do cliffhanger): começa no enquadramento oposto,
        # senão é close seguido de close no mesmo rosto e o corte não aparece
        mesma = bool(planos) and planos[-1]["cena"] == t["cena"]
        close = planos[-1]["close"] if mesma else True   # invertido no 1º plano: tomada nova começa aberta
        for j, (ini, fim) in enumerate(zip(cortes, cortes[1:])):
            close = not close and not any(ini - 0.05 <= f < fim for f in falas)
            rosto = rostos[(j // 2) % len(rostos)] if close and rostos else None
            planos.append({**t, "inicio": ini, "fim": fim, "close": close, "rosto": rosto,
                           # flash só quando muda o bloco da história; o resto é corte seco
                           # (dissolver rosto sobre rosto dá "dupla exposição": avaliação do Gemini, 2026-10-23)
                           "dissolve": j == 0 and bool(planos) and planos[-1]["cena"] != t["cena"]
                                       and planos[-1]["bloco"] != t["bloco"]})
    return planos


def climas(planos: list[dict]) -> list[tuple[str, float, float]]:
    """Trechos (clima, início, fim) da trilha; o hook herda o clima seguinte."""
    trechos = []
    for k, p in enumerate(planos):
        bloco = p["bloco"] if p["bloco"] != "hook" else next((q["bloco"] for q in planos[k + 1:] if q["bloco"] != "hook"), "escalada")
        clima = CLIMA_POR_BLOCO.get(bloco, "tristeza")
        if trechos and trechos[-1][0] == clima:
            trechos[-1] = (clima, trechos[-1][1], p["fim"])
        else:
            trechos.append((clima, p["inicio"], p["fim"]))
    return trechos


def efeitos(planos: list[dict]) -> list[tuple[str, float]]:
    """(efeito, instante): whoosh quando o bloco muda de imagem para imagem, impacto na 1ª virada."""
    lista, virada = [], False
    for k, p in enumerate(planos[1:], start=1):
        anterior = planos[k - 1]
        if p["bloco"] == "virada" and not virada:
            lista.append(("impacto", p["inicio"]))
            virada = True
        elif p["dissolve"] and p["bloco"] != anterior["bloco"]:
            lista.append(("whoosh", max(p["inicio"] - 0.25, 0)))
        elif p["bloco"] in ("punch", "punch_final") and anterior["bloco"] not in ("punch", "punch_final"):
            lista.append(("whoosh", max(p["inicio"] - 0.25, 0)))
    return lista


# ---------------------------------------------------------------- filtros

def zoom_expr(bloco: str, frames: int) -> tuple[str, str]:
    mov = MOVIMENTO.get(bloco, MOVIMENTO["escalada"])
    p = f"(on/{max(frames - 1, 1)})"
    x = f"(iw-iw/zoom)*{p}" if mov["x"] == "pan" else "iw/2-(iw/zoom/2)"
    return mov["z"].replace("p", p), x


def filtro_plano(plano: dict, frames: int, dims: tuple[int, int], congelado: bool = False, video: bool = False,
                 espera: float = 0.0) -> str:
    """Recorte (se close) + Ken Burns; congelado = cartela final, parado no último quadro e sem cor.

    video = a entrada é o clipe da cena animada (curto): o mesmo Ken Burns do bloco das imagens corre por cima do
    clipe inteiro e continua sobre o último quadro, clonado até o fim da tomada; sem corte visível na emenda.
    Clipe mais longo que a tomada é cortado no fim (pelo número de quadros). `espera` = segundos parados no
    primeiro quadro antes de o clipe andar (o clipe espera a fala). Close em vídeo = o mesmo recorte do rosto da
    imagem, em fração do quadro (o clipe tem outra resolução).
    """
    w, h = LARGURA * ESCALA_KB, ALTURA * ESCALA_KB
    if video:
        primeiro = "trim=end_frame=1,setpts=PTS-STARTPTS," if congelado else ""
        parado = f"start_mode=clone:start_duration={espera:.3f}:" if espera > 0 else ""
        base = f"{primeiro}fps={FPS},tpad={parado}stop_mode=clone:stop_duration=600,"
        if plano["close"]:
            x, y, cw, ch = caixa_close(*dims, plano["rosto"])
            iw, ih = dims
            base += f"crop=iw*{cw / iw:.4f}:ih*{ch / ih:.4f}:iw*{x / iw:.4f}:ih*{y / ih:.4f},"
        base += f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
        bloco = "close" if plano["close"] else plano["bloco"]
    elif plano["close"]:
        x, y, cw, ch = caixa_close(*dims, plano["rosto"])
        base = f"crop={cw}:{ch}:{x}:{y},scale={w}:{h}"
        bloco = "close"
    else:
        base = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
        bloco = plano["bloco"]
    if congelado:
        # zoom do último quadro da tomada: a cartela "congela" exatamente onde o movimento parou
        z_final = eval(MOVIMENTO.get(bloco, MOVIMENTO["escalada"])["z"].replace("p", "1"), {"min": min})
        z, x = f"{z_final}", "iw/2-(iw/zoom/2)"
        if MOVIMENTO.get(bloco, {}).get("x") == "pan":
            x = "(iw-iw/zoom)"
    else:
        z, x = zoom_expr(bloco, frames)
    sem_cor = ",hue=s=0" if congelado else ""
    # imagem: zoompan gera os quadros (d=frames); vídeo: um quadro de saída por quadro de entrada (d=1)
    return (f"{base},zoompan=z='{z}':x='{x}':y='ih/2-(ih/zoom/2)':d={1 if video else frames}:s={LARGURA}x{ALTURA}:fps={FPS},"
            f"setsar=1{sem_cor},format=yuv420p")


# ---------------------------------------------------------------- legendas

def tempo_ass(t: float) -> str:
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def agrupar(palavras: list[dict], maximo: int = PALAVRAS_POR_LEGENDA) -> list[list[dict]]:
    """Até `maximo` palavras por legenda; quebra em pausa longa; não termina em palavra fraca; sem palavra órfã no
    fim."""
    grupos, atual = [], []
    for w in palavras:
        pausa = bool(atual) and w["inicio"] - atual[-1]["fim"] > PAUSA_QUEBRA
        if atual and (len(atual) == maximo or pausa):
            sobra = []
            # empurra a palavra fraca do fim para a legenda seguinte, mas nunca deixa para trás só palavras fracas
            # ("DA" sozinho na tela)
            while (not pausa and len(atual) > 1 and atual[-1]["texto"].lower() in FRACAS
                   and not all(w["texto"].lower() in FRACAS for w in atual[:-1])):
                sobra.insert(0, atual.pop())
            grupos.append(atual)
            atual = sobra
        atual.append(w)
    if atual:
        colado = grupos and atual[0]["inicio"] - grupos[-1][-1]["fim"] <= PAUSA_QUEBRA
        # palavra órfã no fim junta com a anterior (até maximo + 1); no hook (maximo menor) sem passar do limite
        limite = maximo if maximo >= PALAVRAS_POR_LEGENDA else maximo - 1
        if len(atual) == 1 and colado and len(grupos[-1]) <= limite:
            grupos[-1] += atual
        else:
            grupos.append(atual)
    return grupos


def cor_ass(hexa: str) -> str:
    """#RRGGBB -> &HBBGGRR& (ordem de cor do ASS)."""
    return f"&H{hexa[5:7]}{hexa[3:5]}{hexa[1:3]}&".upper()


def e_fala(s: dict) -> bool:
    """Dito por um personagem (fala direta, ou hook/cliffhanger de outro papel), não pela narração."""
    return s["tipo"] == "fala" or s.get("falante", "protagonista") != "protagonista"


def legendas_ass(tempos_parte: dict, cartela: tuple[float, float, str, str] | None,
                 cores: dict[str, str] | None = None, nomes: dict[str, str] | None = None,
                 pergunta: str | None = None) -> str:
    """Legendas por grupo de palavras; cada segmento (frase do roteiro) começa uma legenda nova.

    Com `cores` (narração com falas): a fala fica branca como a narração e, enquanto ela dura, uma etiqueta
    pequena com o nome do personagem (caixa na cor dele) aparece logo acima da legenda.
    Gancho (bíblia, regras de hook): o 1º segmento usa legendas de até PALAVRAS_LEGENDA_HOOK palavras e
    `pergunta` (pergunta_tela do roteiro) fica no alto da tela nos primeiros DUR_PERGUNTA_TELA s.
    """
    grupos, etiquetas = [], []
    for k, s in enumerate(tempos_parte["segmentos"]):
        grupos += agrupar(s["palavras"], PALAVRAS_LEGENDA_HOOK if k == 0 else PALAVRAS_POR_LEGENDA)
        cor = cores.get(s.get("falante", "protagonista"), cores.get("figurante")) if cores and e_fala(s) else None
        if cor and s["palavras"]:
            nome = (nomes or {}).get(s.get("falante"), s.get("falante", "")).upper()
            etiquetas.append((s["palavras"][0]["inicio"], s["palavras"][-1]["fim"] + 0.4, cor, nome))
    # formato diálogo: passagem de tempo ("3 SEMANAS DEPOIS") no alto da tela, no começo da fala
    linhas = [f"Dialogue: 2,{tempo_ass(s['inicio'])},{tempo_ass(s['inicio'] + 1.8)},CartelaSub,,0,0,0,,"
              f"{{\\fad(150,150)\\pos({LARGURA // 2},330)}}{s['cartela']}"
              for s in tempos_parte["segmentos"] if s.get("cartela")]
    for k, g in enumerate(grupos):
        inicio = g[0]["inicio"]
        # Fica na tela até a próxima legenda (sem piscar), mas no máximo 0,6s além da última palavra.
        fim = min(grupos[k + 1][0]["inicio"], g[-1]["fim"] + 0.6) if k + 1 < len(grupos) else g[-1]["fim"] + 0.6
        if cartela:
            fim = min(fim, cartela[0])
        texto = " ".join(w["texto"] for w in g).upper()
        linhas.append(f"Dialogue: 0,{tempo_ass(inicio)},{tempo_ass(fim)},Legenda,,0,0,0,,{texto}")
    for ini, fim, cor, nome in etiquetas:
        fim = min(fim, cartela[0]) if cartela else fim
        linhas.append(f"Dialogue: 1,{tempo_ass(ini)},{tempo_ass(fim)},Nome,,0,0,0,,"
                      f"{{\\pos({LARGURA // 2},{TOPO_LEGENDA - 28})\\3c{cor_ass(cor)}}}{nome}")
    if pergunta:
        fim = min(DUR_PERGUNTA_TELA, cartela[0]) if cartela else DUR_PERGUNTA_TELA
        linhas.append(f"Dialogue: 2,{tempo_ass(0)},{tempo_ass(fim)},Pergunta,,0,0,0,,"
                      f"{{\\fad(0,200)}}{pergunta.strip().upper()}")
    if cartela:
        ini, fim, titulo, sub = cartela
        # \fad + \t: entra com um "pop" (escala 140% -> 100%) em 0,25s
        linhas.append(f"Dialogue: 1,{tempo_ass(ini)},{tempo_ass(fim)},Cartela,,0,0,0,,"
                      f"{{\\fad(120,0)\\fscx140\\fscy140\\t(0,250,\\fscx100\\fscy100)}}{titulo}")
        if sub:
            linhas.append(f"Dialogue: 1,{tempo_ass(ini + 0.3)},{tempo_ass(fim)},CartelaSub,,0,0,0,,"
                          f"{{\\fad(150,0)\\pos({LARGURA // 2},{ALTURA // 2 + 150})}}{sub}")
    return estilo_ass() + "\n".join(linhas) + "\n"


# ---------------------------------------------------------------- som

def garantir_sfx(ffmpeg: str) -> None:
    """Sintetiza os efeitos uma vez (ffmpeg puro, sem direitos autorais)."""
    SFX.mkdir(parents=True, exist_ok=True)
    if not (SFX / "whoosh.wav").exists():
        rodar([ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anoisesrc=d=0.8:c=pink:a=0.8:r=44100",
               "-af", "highpass=f=400,lowpass=f=5000,afade=t=in:d=0.45:curve=exp,afade=t=out:st=0.45:d=0.35,"
                      "aecho=0.6:0.4:40:0.3,volume=1.2", str(SFX / "whoosh.wav")])
    if not (SFX / "impacto.wav").exists():
        rodar([ffmpeg, "-y", "-loglevel", "error",
               "-f", "lavfi", "-i", "aevalsrc=exprs='sin(2*PI*(58-30*t)*t)*exp(-2.5*t)':d=2:s=44100",
               "-f", "lavfi", "-i", "anoisesrc=d=0.25:c=brown:a=0.9:r=44100",
               "-filter_complex", "[1:a]lowpass=f=300,afade=t=out:st=0.05:d=0.2[r];"
                                  "[0:a][r]amix=inputs=2:normalize=0,aecho=0.7:0.5:90:0.25,volume=1.4",
               str(SFX / "impacto.wav")])


# ---------------------------------------------------------------- montagem

def montar_parte(ffmpeg: str, pasta: Path, roteiro_parte: dict, tempos_parte: dict, total_partes: int,
                 rostos: dict, trilhas: dict[str, Path], destino: Path, pasta_clipes: str = "clipes",
                 cores: dict[str, str] | None = None, nomes: dict[str, str] | None = None,
                 cta: str | None = None, recortar: bool = True, lipsync: list[dict] | None = None) -> list[str]:
    """`lipsync` (modo lipsync): grupos com clipe de boca sincronizada [{inicio, fim, cena, arquivo}]; o plano que cai
    na janela de um grupo usa o clipe (no ponto certo, sem close por recorte); sem clipe, imagem com zoom/pan."""
    n = roteiro_parte["numero"]
    avisos = []
    lista = tomadas(roteiro_parte, tempos_parte)
    fim_narracao = tempos_parte["duracao"]
    duracao = max(fim_narracao + DUR_CARTELA, MIN_DURACAO_VIDEO)
    if duracao - DUR_CARTELA > fim_narracao:
        lista[-1]["fim"] = duracao - DUR_CARTELA
        avisos.append(f"Parte {n}: narração com {fim_narracao:.1f}s; última imagem estendida para passar de 1 minuto")

    imgs = {t["cena"]: imagem_da_cena(pasta, n, t["cena"]) for t in lista}
    for cena, img in imgs.items():
        if img is None:
            raise RuntimeError(f"Parte {n}: falta imagens/parte_{n}/cena_{cena:02d} (rode a etapa 2)")
    chave = lambda cena: imgs[cena].relative_to(pasta / "imagens").as_posix()
    animadas = {cena: c for cena in imgs if (c := clipe_da_cena(pasta, n, cena, pasta_clipes))}
    planos = planejar(lista, lambda cena: rostos.get(chave(cena), []), tempos_parte["segmentos"], recortar)
    dims = {cena: dimensoes(ffmpeg, img) for cena, img in imgs.items()}
    dur_clipe = {cena: duracao_midia(ffmpeg, c) for cena, c in animadas.items()}
    # o clipe da cena começa a andar um pouco antes da primeira fala dela (boca em movimento durante a fala);
    # até lá fica parado no primeiro quadro, com o Ken Burns. Cena sem fala: anda desde o começo.
    inicio_clipe, inicio_falas = {}, {}
    for p in planos:
        inicio_clipe.setdefault(p["cena"], p["inicio"])
    for s in tempos_parte["segmentos"]:
        if e_fala(s) and s["cena"] in animadas and s["cena"] not in inicio_falas:
            inicio_falas[s["cena"]] = s["inicio"]
            inicio_clipe[s["cena"]] = max(inicio_clipe[s["cena"]], s["inicio"] - ANTECIPA_CLIPE)
    # modo lipsync: o plano dentro da janela de um grupo usa o clipe (o áudio é o nosso, o mesmo que foi ao modelo)
    for p in planos:
        g = next((g for g in lipsync or [] if g.get("arquivo") and g["cena"] == p["cena"]
                  and g["inicio"] - 0.05 <= p["inicio"] < g["fim"]), None)
        if g:
            p.update(lipsync=g["arquivo"], lipsync_ponto=max(p["inicio"] - g["inicio"], 0.0), close=False, rosto=None)
    inicio_cartela = duracao - DUR_CARTELA
    cartela_plano = {**planos[-1], "inicio": inicio_cartela, "fim": duracao, "dissolve": False}

    with tempfile.TemporaryDirectory(prefix=f"montagem_p{n}_") as tmp:
        tmp = Path(tmp)
        todos = planos + [cartela_plano]
        clipes, grupos = [], []
        dissolve_frames = round(DUR_DISSOLVE * FPS)
        for k, p in enumerate(todos):
            proximo = todos[k + 1] if k + 1 < len(todos) else None
            # Antes de um dissolve o clipe dura um pouco mais que seu tempo na tela: a transição come a sobra.
            extra = dissolve_frames if proximo and proximo["dissolve"] else 0
            frames = round(p["fim"] * FPS) - round(p["inicio"] * FPS) + extra
            clipe = tmp / f"plano_{k:02d}.mp4"
            congelado = k == len(todos) - 1
            espera = 0.0
            if p.get("lipsync"):
                # clipe de boca sincronizada (480p): entra no ponto do grupo; movimento suave do "close", sem recorte
                entrada = ["-ss", f"{p['lipsync_ponto']:.3f}", "-i", str(p["lipsync"]), "-an"]
                filtro = filtro_plano({**p, "bloco": "close", "close": False}, frames, dims[p["cena"]],
                                      congelado=congelado, video=True)
            elif p["cena"] in animadas:
                # o clipe continua de onde a cena está: o cliffhanger e a cartela seguem o mesmo movimento
                ponto = p["inicio"] - inicio_clipe[p["cena"]]
                espera = max(-ponto, 0.0)
                ponto = min(max(ponto, 0.0), max(dur_clipe[p["cena"]] - 0.1, 0))
                entrada = ["-ss", f"{ponto:.3f}", "-i", str(animadas[p["cena"]]), "-an"]
            else:
                entrada = ["-i", str(imgs[p["cena"]])]
            if not p.get("lipsync"):
                filtro = filtro_plano(p, frames, dims[p["cena"]], congelado=congelado, video=p["cena"] in animadas,
                                      espera=espera)
            rodar([ffmpeg, "-y", "-loglevel", "error", *entrada, "-vf", filtro,
                   "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", str(clipe)])
            clipes.append(clipe)
            # Grupos de clipes ligados por corte seco; entre um grupo e outro, dissolve.
            if k == 0 or p["dissolve"]:
                grupos.append({"inicio": round(p["inicio"] * FPS) / FPS, "clipes": []})
            grupos[-1]["clipes"].append(k)

        sub_cta = CARTELA_CTA.get(cta or "A", CARTELA_CTA["A"]).format(proxima=n + 1)
        titulo, sub = ("CONTINUA...", sub_cta) if n < total_partes else ("FIM", "COMENTA O QUE VOCÊ FARIA")
        ass = destino / f"parte_{n}.ass"
        ass.write_text(legendas_ass(tempos_parte, (inicio_cartela, duracao, titulo, sub), cores, nomes,
                                    roteiro_parte.get("pergunta_tela")),
                       encoding="utf-8")
        shutil.copy(ass, tmp / "legendas.ass")   # caminho relativo: o filtro subtitles não lida bem com "C:\"

        # --- vídeo: cortes secos = concat dentro do grupo; dissolve = xfade entre grupos.
        # (xfade de 1 quadro para simular corte encerra a cadeia antes da hora: testado no ffmpeg 9.)
        cmd = [ffmpeg, "-y", "-loglevel", "error"]
        for c in clipes:
            cmd += ["-i", c.name]
        # mesma base de tempo em todos os clipes, senão o xfade recusa
        grafo = [f"[{k}:v]fps={FPS},settb=AVTB,setpts=PTS-STARTPTS[c{k}]" for k in range(len(clipes))]
        for g, grupo in enumerate(grupos):
            entradas = "".join(f"[c{k}]" for k in grupo["clipes"])
            grafo.append(f"{entradas}concat=n={len(grupo['clipes'])}:v=1:a=0[g{g}]")
        atual = "[g0]"
        for g, grupo in enumerate(grupos[1:], start=1):
            saida = f"[x{g}]"
            grafo.append(f"{atual}[g{g}]xfade=transition={TRANSICAO}:duration={DUR_DISSOLVE}:offset={grupo['inicio']:.4f}{saida}")
            atual = saida
        grafo.append(f"{atual}subtitles=legendas.ass[v]")

        # --- áudio: narração + trilha por clima (abaixa sob a voz) + efeitos, normalizado
        idx = len(clipes)
        cmd += ["-i", str(pasta / "voz" / f"parte_{n}.mp3")]
        gravacoes = [(s["inicio"], s["fim"]) for s in tempos_parte["segmentos"] if s.get("efeito") == "gravacao"]
        if gravacoes:
            # fala "de gravação" (patriarca): eco leve + passa-baixa só nos trechos marcados
            janela = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in gravacoes)
            grafo.append(f"[{idx}:a]{ESTEREO},apad,atrim=0:{duracao:.3f}[voz_];[voz_]asplit=3[vlimpa][vgrav][voz_sc];"
                         f"[vlimpa]volume=0:enable='{janela}'[vl];"
                         f"[vgrav]aecho=0.8:0.6:60|120:0.35|0.2,lowpass=f=3200,volume=0:enable='not({janela})'[vg];"
                         f"[vl][vg]amix=inputs=2:normalize=0[voz]")
        else:
            grafo.append(f"[{idx}:a]{ESTEREO},apad,atrim=0:{duracao:.3f}[voz_];[voz_]asplit=2[voz][voz_sc]")
        idx += 1
        musicas = []
        for j, (clima, ini, fim) in enumerate(climas(planos)):
            trilha = trilhas.get(clima)
            if not trilha:
                continue
            fim = duracao if j == len(climas(planos)) - 1 else fim
            # troca de clima com 2s de cruzamento (1s seco soou abrupto na avaliação do Gemini)
            a, b = max(ini - 1.0, 0), min(fim + 1.0, duracao)
            cmd += ["-i", str(trilha)]
            fade_saida = 1.5 if fim >= duracao else 2.0
            grafo.append(f"[{idx}:a]{ESTEREO},atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,"
                         f"afade=t=in:d=2,afade=t=out:st={max(b - a - fade_saida, 0):.3f}:d={fade_saida},"
                         f"adelay={int(a * 1000)}:all=1[m{j}]")
            musicas.append(f"[m{j}]")
            idx += 1
        sons = ["[voz]"]
        if musicas:
            # fora da f-string: aspas iguais dentro de f-string só valem no Python 3.12+
            tem_fala = any(s["tipo"] == "fala" for s in tempos_parte["segmentos"])
            volume_trilha = VOLUME_TRILHA_DIALOGO if tem_fala else VOLUME_TRILHA
            grafo.append(f"{''.join(musicas)}amix=inputs={len(musicas)}:normalize=0,volume={volume_trilha}[mus];"
                         f"[mus][voz_sc]sidechaincompress=threshold=0.02:ratio=6:attack=30:release={RELEASE_DUCKING}[trilha]")
            sons.append("[trilha]")
        else:
            grafo.append("[voz_sc]anullsink")   # sem trilha não há ducking: a cópia da voz para o sidechain sobra
            avisos.append(f"Parte {n}: sem trilha (rode src/gerar_trilhas.py)")
        eventos = efeitos(planos) + [("impacto", inicio_cartela)]
        # gancho: som em 0 s, antes ou junto da primeira palavra (bíblia, regras de hook)
        if SFX_HOOK and (SFX / f"{SFX_HOOK}.wav").exists():
            eventos.append((SFX_HOOK, 0.0))
        elif SFX_HOOK:
            avisos.append(f"Parte {n}: sfx_hook '{SFX_HOOK}' não existe em assets/sfx/; gancho sem efeito")
        # whoosh na troca de clima da trilha (se já não houver efeito perto)
        for _, ini, _ in climas(planos)[1:]:
            if all(abs(t - (ini - 0.4)) > 0.8 for _, t in eventos):
                eventos.append(("whoosh", max(ini - 0.4, 0)))
        for j, (nome, instante) in enumerate(eventos):
            cmd += ["-i", str(SFX / f"{nome}.wav")]
            vol = VOLUME_IMPACTO if nome == "impacto" else VOLUME_WHOOSH
            grafo.append(f"[{idx}:a]{ESTEREO},volume={vol},adelay={int(instante * 1000)}:all=1[s{j}]")
            sons.append(f"[s{j}]")
            idx += 1
        grafo.append(f"{''.join(sons)}amix=inputs={len(sons)}:duration=first:normalize=0,"
                     # loudnorm sozinho passa do teto em pico real; o limitador em 4x a taxa segura os picos entre
                     # amostras (o AAC ainda soma um pouco: o teto do limitador fica 0,5 dB abaixo)
                     f"loudnorm=I={LUFS_ALVO}:TP={PICO_REAL}:LRA=11,aresample=176400,"
                     f"alimiter=limit={10 ** ((PICO_REAL - 0.5) / 20):.4f}:attack=1:release=60:level=false,"
                     f"aresample=44100[a]")

        saida = destino / f"parte_{n}.mp4"
        (tmp / "grafo.txt").write_text(";\n".join(grafo), encoding="utf-8")
        cmd += ["-/filter_complex", "grafo.txt", "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
                "-c:a", "aac", "-b:a", "192k", "-t", f"{duracao:.3f}", "-movflags", "+faststart", str(saida.resolve())]
        rodar(cmd, cwd=tmp)
    com_boca = sum(bool(p.get("lipsync")) for p in planos)
    if lipsync is not None:
        avisos.append(f"Parte {n}: {com_boca} enquadramentos com lip-sync; "
                      f"{sum(1 for g in lipsync if not g.get('arquivo'))} grupos sem clipe ficaram em zoom/pan")
    print(f"  Parte {n}: {len(planos)} enquadramentos ({len(lista)} imagens, {len(animadas)} animadas, "
          f"{com_boca} com lip-sync), "
          f"{duracao:.1f}s -> {pasta.name}/{destino.name}/{saida.name}")
    return avisos


def grupos_com_clipe(pasta: Path) -> dict[int, list[dict]]:
    """Modo lipsync: os grupos de lipsync/lipsync.json por parte; "arquivo" fica None quando o grupo falhou ou o clipe
    sumiu (a montagem cai no zoom/pan e conta no aviso)."""
    indice = pasta / "lipsync" / "lipsync.json"
    if not indice.exists():
        return {}
    por_parte = {}
    for g in json.loads(indice.read_text(encoding="utf-8")).get("grupos", []):
        arq = pasta / g["arquivo"] if g.get("arquivo") else None
        ok = g.get("status") in ("ok", "cache") and arq is not None and arq.exists()
        por_parte.setdefault(g["parte"], []).append({**g, "arquivo": arq if ok else None})
    return por_parte


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pasta", type=Path, help="pasta da história em output/ (padrão: a mais recente)")
    ap.add_argument("--partes", type=int, nargs="+", help="só estas partes (padrão: todas)")
    ap.add_argument("--sem-rostos", action="store_true", help="não chama o Gemini; closes no centro da imagem")
    ap.add_argument("--sobrescrever", action="store_true", help="refaz vídeos que já existem")
    ap.add_argument("--clipes", default="clipes", help="pasta dos clipes das cenas animadas (padrão: clipes)")
    ap.add_argument("--saida", default="video", help="pasta do vídeo final (padrão: video)")
    ap.add_argument("--dry-run", action="store_true", help="mostra os enquadramentos e não renderiza")
    args = ap.parse_args()

    load_dotenv(RAIZ / ".env")
    pasta = args.pasta.resolve() if args.pasta else ultima_historia()
    if pasta is None or not (pasta / "roteiro.json").exists():
        print("Nenhum roteiro.json encontrado (rode a etapa 1 ou passe --pasta).", file=sys.stderr)
        return 1
    if not (pasta / "voz" / "tempos.json").exists():
        print("Falta voz/tempos.json (rode a etapa 3: gerar_voz.py).", file=sys.stderr)
        return 1
    roteiro = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
    tempos = {p["numero"]: p for p in json.loads((pasta / "voz" / "tempos.json").read_text(encoding="utf-8"))["partes"]}
    trilhas = {k: RAIZ / "assets" / "trilha" / f"{k}.mp3" for k in ler_itens(BIBLE.read_text(encoding="utf-8"), "Trilhas")}
    trilhas = {k: v for k, v in trilhas.items() if v.exists()}
    # narração com falas: legenda da fala na cor do personagem (bíblia, "Cores das falas"), com o nome dele
    cores = ler_cores_falas(BIBLE.read_text(encoding="utf-8")) if roteiro.get("formato") != "dialogo" else None
    nomes = {p["papel"]: p["nome"] for p in roteiro.get("personagens", [])}
    partes = [p for p in roteiro["partes"] if not args.partes or p["numero"] in args.partes]
    print(f"História: {roteiro['titulo']}  ({pasta.name})")

    imagens = sorted((pasta / "imagens").glob("parte_*/cena_*.*"))
    rostos = {} if args.sem_rostos else detectar_rostos(pasta, imagens)

    if args.dry_run:
        for p in partes:
            for q in planejar(tomadas(p, tempos[p["numero"]]),
                              lambda c, n=p["numero"]: rostos.get(f"parte_{n}/{(imagem_da_cena(pasta, n, c) or Path('?')).name}", []),
                              tempos[p["numero"]]["segmentos"], not roteiro.get("plano_a_plano")):
                tipo = "clipe" if clipe_da_cena(pasta, p["numero"], q["cena"], args.clipes) else "close" if q["close"] else "aberto"
                print(f"  Parte {p['numero']} cena {q['cena']:02d} {q['bloco']:<11} {tipo:<6} "
                      f"{'dissolve' if q['dissolve'] else 'corte   '} {q['inicio']:6.2f}-{q['fim']:6.2f}s")
        return 0

    ffmpeg = achar_ffmpeg()
    if not ffmpeg:
        print(INSTALAR_FFMPEG, file=sys.stderr)
        return 1
    garantir_sfx(ffmpeg)
    destino = pasta / args.saida
    destino.mkdir(exist_ok=True)
    avisos = []
    lipsync = grupos_com_clipe(pasta) if ler_config()["modo_animacao"] == "lipsync" else {}
    for p in partes:
        if (destino / f"parte_{p['numero']}.mp4").exists() and not args.sobrescrever:
            print(f"  Parte {p['numero']}: {args.saida}/parte_{p['numero']}.mp4 já existe (use --sobrescrever)")
            continue
        try:
            # história plano a plano (gerar_planos.py) pode ter só algumas partes: o total vem da original
            total = roteiro.get("plano_a_plano", {}).get("total_partes", len(roteiro["partes"]))
            avisos += montar_parte(ffmpeg, pasta, p, tempos[p["numero"]], total, rostos, trilhas, destino,
                                   args.clipes, cores, nomes, roteiro.get("cta"),
                                   recortar=not roteiro.get("plano_a_plano"),
                                   lipsync=lipsync.get(p["numero"]) if lipsync else None)
        except RuntimeError as e:
            print(str(e), file=sys.stderr)
            return 1
        # Texto do post pronto para copiar: legenda + pergunta + hashtags. A pergunta não é falada (final
        # enxuto); ela também vai no comentário fixado, com o convite da última parte.
        hashtags = " ".join(f"#{h.lstrip('#')}" for h in p["hashtags"])
        pergunta = p.get("pergunta_engajamento", "").strip()
        (destino / f"post_parte_{p['numero']}.txt").write_text(
            f"{p['legenda_post']}\n\n{pergunta}\n\n{hashtags}\n", encoding="utf-8")
        fixado = pergunta if p["numero"] < len(roteiro["partes"]) else f"{pergunta} {FECHAMENTO}".strip()
        (destino / f"comentario_fixado_parte_{p['numero']}.txt").write_text(fixado + "\n", encoding="utf-8")
    for a in avisos:
        print(f"  AVISO: {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
