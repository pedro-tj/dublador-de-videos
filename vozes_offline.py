#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Vozes offline do Dublador — usa os motores que já estão no PC do Pedro
(falador do BigLinux): Kokoro, Piper e, como quebra-galho, espeak-ng.

IMPORTANTE (correção de 21/12/2026): o Kokoro do BigLinux NÃO é o
pacote Python `kokoro` do PyPI. É o pacote `biglinux-kokoro-tts`, que
traz o binário Rust `koko`, o modelo em
/usr/share/biglinux-kokoro-tts/model/ e as vozes base em
/usr/share/biglinux-kokoro-tts/voices/voices.bin (um ZIP de arquivos
.npy, um por voz). Vozes baixadas pelo Gerenciador de Vozes do app
TTS BigLinux vão para ~/.local/share/biglinux-tts/kokoro-voices/
voices.bin (base + baixadas). A voz italiana Sara (if_sara) já vem
nas vozes base do pacote; o Nicola (im_nicola) é baixável.

A síntese segue o caminho já testado no PC do Pedro pelo ChatToon:
importar o serviço do falador instalado
(services.kokoro_voice_service), conferir a voz com koko_problem(),
preparar o texto com prepare_koko_text() e montar o comando com
build_koko_command() — que usa `koko text`, só renderiza o arquivo.
(`koko pipe`, que o app do falador usa, TOCA o áudio enquanto grava;
para dublar, isso seria ouvido duas vezes, então nunca usamos pipe.)
Como o Dublador roda num venv que pode não enxergar os módulos do
sistema, se o import direto falhar tentamos de novo num subprocesso
com o python3 do sistema; só em último caso montamos o comando pelas
opções documentadas do koko.

Nada aqui baixa nada da internet. Se o motor/voz não estiver
instalado, a função levanta RuntimeError com a explicação do que
falta, em vez de gerar áudio errado em silêncio. Em especial: a voz
pedida é conferida dentro do voices.bin antes de gerar, porque o
koko, se não achar a voz, usa outra sem avisar.
"""

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

# idioma do Dublador -> código de idioma de cada motor
ESPEAK_VOZ = {"it": "it", "fr": "fr", "de": "de", "es": "es", "en": "en"}
KOKORO_LANG = {"it": "i", "fr": "f", "es": "e", "en": "a"}  # Kokoro não tem alemão
# idioma que o falador passa ao koko (prefixo da voz -> idioma)
KOKORO_LAN_KOKO = {"it": "it", "fr": "fr-fr", "es": "es", "en": "en-us"}
KOKORO_VOZ_PADRAO = {
    "it": "if_sara",     # italiana feminina (im_nicola = masculina)
    "fr": "ff_siwis",
    "es": "ef_dora",
    "en": "af_heart",
}
# vozes que já vêm no pacote biglinux-kokoro-tts (não removíveis)
KOKORO_VOZES_BASE = ("af_heart", "ef_dora", "ff_siwis", "hf_alpha",
                     "if_sara", "jf_alpha", "pf_dora", "zf_xiaobei")
# prefixo do nome do modelo Piper por idioma (ex.: it_IT-paola-medium.onnx)
PIPER_PREFIXO = {"it": "it_", "fr": "fr_", "de": "de_", "es": "es_", "en": "en_"}

# --- caminhos do Kokoro do BigLinux (pacote biglinux-kokoro-tts) ---
KOKORO_SISTEMA_DIR = "/usr/share/biglinux-kokoro-tts"
KOKORO_MODELO_DIR = os.path.join(KOKORO_SISTEMA_DIR, "model")
KOKORO_VOICES_SISTEMA = os.path.join(KOKORO_SISTEMA_DIR, "voices", "voices.bin")
KOKORO_VOICES_USUARIO = os.path.expanduser(
    "~/.local/share/biglinux-tts/kokoro-voices/voices.bin")
# código do falador, de onde pedimos o comando pronto do koko
TTS_BIGLINUX_DIR = "/usr/share/biglinux/tts-biglinux"

PASTAS_MODELOS = [
    "~/.local/share/piper-voices",
    "~/.local/share/piper",
    "~/piper-voices",
    "/usr/share/piper-voices",
    "/usr/local/share/piper-voices",
    "/usr/share/piper",
]


def _expandir(pasta):
    return os.path.expanduser(pasta)


def modelos_piper():
    """Lista os arquivos .onnx de voz do Piper encontrados no PC."""
    achados = []
    for pasta in PASTAS_MODELOS:
        achados += glob.glob(os.path.join(_expandir(pasta), "**", "*.onnx"),
                             recursive=True)
    return sorted(set(achados))


def modelo_piper_para(idioma):
    prefixo = PIPER_PREFIXO.get(idioma, "")
    for modelo in modelos_piper():
        if os.path.basename(modelo).startswith(prefixo):
            return modelo
    return None


def binario_piper():
    """O programa do Piper pode se chamar piper ou piper-tts."""
    return shutil.which("piper") or shutil.which("piper-tts")


def binario_koko():
    return shutil.which("koko") or (
        "/usr/bin/koko" if os.path.exists("/usr/bin/koko") else None)


def _vozes_do_bin(caminho):
    """Lista os ids de voz dentro de um voices.bin (ZIP de .npy)."""
    vozes = []
    try:
        with zipfile.ZipFile(caminho) as z:
            for nome in z.namelist():
                base = os.path.basename(nome)
                if base.endswith(".npy"):
                    vozes.append(base[:-4])
    except Exception:
        pass
    return vozes


def vozes_kokoro_instaladas():
    """
    Vozes Kokoro realmente instaladas: as do voices.bin do usuário
    (base + baixadas no Gerenciador de Vozes) e as do sistema.
    """
    vozes = []
    for caminho in (KOKORO_VOICES_USUARIO, KOKORO_VOICES_SISTEMA):
        if os.path.exists(caminho):
            vozes += _vozes_do_bin(caminho)
    return sorted(set(vozes))


def voices_bin_ativo():
    """O voices.bin que o falador usa: o do usuário, se existir."""
    if os.path.exists(KOKORO_VOICES_USUARIO):
        return KOKORO_VOICES_USUARIO
    if os.path.exists(KOKORO_VOICES_SISTEMA):
        return KOKORO_VOICES_SISTEMA
    return None


def kokoro_biglinux():
    """Resumo do Kokoro do BigLinux neste PC (pacote biglinux-kokoro-tts)."""
    vozes = vozes_kokoro_instaladas()
    modelo_arquivos = []
    if os.path.isdir(KOKORO_MODELO_DIR):
        modelo_arquivos = sorted(os.listdir(KOKORO_MODELO_DIR))
    return {
        "binario_koko": binario_koko(),
        "modelo_dir": KOKORO_MODELO_DIR if modelo_arquivos else None,
        "modelo_arquivos": modelo_arquivos,
        "voices_sistema": (KOKORO_VOICES_SISTEMA
                           if os.path.exists(KOKORO_VOICES_SISTEMA) else None),
        "voices_usuario": (KOKORO_VOICES_USUARIO
                           if os.path.exists(KOKORO_VOICES_USUARIO) else None),
        "voices_ativo": voices_bin_ativo(),
        "vozes": vozes,
        "tem_sara": "if_sara" in vozes,
        "tem_nicola": "im_nicola" in vozes,
        "instalado": bool(binario_koko() and voices_bin_ativo()),
    }


def kokoro_python_disponivel():
    """True se o pacote Python do Kokoro (PyPI) estiver importável."""
    try:
        import kokoro  # noqa: F401
        return True
    except Exception:
        return False


# compatibilidade com o nome antigo
kokoro_disponivel = kokoro_python_disponivel


def detectar():
    """Resumo do que existe no PC, para o verificar-vozes.py mostrar."""
    return {
        "piper_binario": binario_piper(),
        "modelos_piper": modelos_piper(),
        "kokoro_biglinux": kokoro_biglinux(),
        "kokoro_python": kokoro_python_disponivel(),
        "espeak_ng": shutil.which("espeak-ng"),
        "rhvoice": shutil.which("RHVoice-test") or shutil.which("rhvoice"),
    }


# ------------------------------------------------------------------ síntese

def _wav_para_mp3(wav, mp3):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", wav,
         "-codec:a", "libmp3lame", "-q:a", "3", mp3],
        check=True)


def _gerar_piper(texto, idioma, destino_mp3):
    binario = binario_piper()
    modelo = modelo_piper_para(idioma)
    if not binario or not modelo:
        raise RuntimeError(
            "Piper incompleto no PC: "
            + ("falta o programa piper/piper-tts "
               "(as vozes .onnx sozinhas não falam; quem usa elas sem o "
               "programa é o motor interno do falador). "
               if not binario else "")
            + (f"falta a voz '{PIPER_PREFIXO.get(idioma, idioma)}*.onnx'. "
               if not modelo else ""))
    wav = destino_mp3 + ".wav"
    subprocess.run([binario, "--model", modelo, "--output_file", wav],
                   input=texto.encode("utf-8"), check=True)
    _wav_para_mp3(wav, destino_mp3)
    os.remove(wav)


def _preparar_texto_koko(texto):
    """
    O koko lê uma frase por linha e tropeça em trechos só de
    pontuação; o falador também encerra cada trecho com pontuação.
    """
    texto = re.sub(r"\s+", " ", texto).strip()
    texto = re.sub(r"([.!?…])\1+", r"\1", texto)
    if texto and texto[-1] not in ".!?…":
        texto += "."
    return texto


# --- Kokoro pelo serviço do falador (caminho do ChatToon, testado) ---
#
# O ChatToon importa os módulos do TTS BigLinux instalado e usa
# services.kokoro_voice_service: koko_problem(voz) confere binário,
# modelo, voices.bin e a voz; prepare_koko_text() limpa e corta o
# texto; build_koko_command(voz, speed=..., text=..., output=...)
# monta o comando `koko text` (só renderiza; `koko pipe` tocaria o
# áudio). Reaproveitamos essa abordagem aqui.

_kvs = None
_kvs_erro = None


def _carregar_kvs():
    """Importa services.kokoro_voice_service do falador instalado."""
    global _kvs, _kvs_erro
    if _kvs is not None or _kvs_erro is not None:
        return _kvs
    if not os.path.isdir(TTS_BIGLINUX_DIR):
        _kvs_erro = f"falador não encontrado em {TTS_BIGLINUX_DIR}"
        return None
    try:
        import importlib.machinery
        import importlib.util
        # services/utils não têm __init__.py: amarra os nomes de topo
        # à pasta do falador, senão outro utils.py no sys.path ganha
        for nome in ("config", "utils", "services"):
            atual = sys.modules.get(nome)
            caminhos = list(getattr(atual, "__path__", None) or []) + \
                [getattr(atual, "__file__", None) or ""]
            if atual is not None and any(
                    p and os.path.abspath(p).startswith(
                        os.path.abspath(TTS_BIGLINUX_DIR)) for p in caminhos):
                continue
            spec = importlib.machinery.PathFinder.find_spec(
                nome, [TTS_BIGLINUX_DIR])
            if spec is None:
                continue
            modulo = importlib.util.module_from_spec(spec)
            sys.modules[nome] = modulo
            try:
                if spec.loader is not None:
                    spec.loader.exec_module(modulo)
            except BaseException:
                if atual is None:
                    sys.modules.pop(nome, None)
                else:
                    sys.modules[nome] = atual
                raise
        if TTS_BIGLINUX_DIR not in sys.path:
            sys.path.append(TTS_BIGLINUX_DIR)
        from services import kokoro_voice_service
        _kvs = kokoro_voice_service
    except Exception as e:
        _kvs_erro = str(e)
    return _kvs


def _pedaços_koko(kvs, texto):
    """prepare_koko_text corta em frases; reagrupa até o limite."""
    limite = int(getattr(kvs, "KOKO_MAX_SEGMENT_CHARS", 220))
    pedaços = []
    for parte in (ln.strip() for ln in kvs.prepare_koko_text(texto).split("\n")):
        if not parte:
            continue
        if pedaços and len(pedaços[-1]) + 1 + len(parte) <= limite:
            pedaços[-1] += " " + parte
        else:
            pedaços.append(parte)
    return pedaços or [texto]


def _renderizar_koko(kvs, texto, voz, destino_wav):
    """
    Renderiza com o serviço do falador e devolve a lista de WAVs
    gerados (um por pedaço). Levanta RuntimeError com o motivo.
    """
    problema = kvs.koko_problem(voz)
    if problema:
        raise RuntimeError(str(problema))
    partes = []
    for i, pedaço in enumerate(_pedaços_koko(kvs, texto)):
        preparado = " ".join(kvs.prepare_koko_text(pedaço).split("\n"))
        if not any(c.isalnum() for c in preparado):
            continue
        saida = destino_wav if i == 0 else f"{destino_wav}.parte{i}.wav"
        comando = kvs.build_koko_command(
            voz, speed=kvs.kokoro_speed(0), text=preparado, output=saida)
        if "pipe" in comando or "text" not in comando:
            raise RuntimeError(
                "esta versão do falador não renderiza Kokoro para "
                "arquivo (comando sem 'koko text'); não uso 'pipe' "
                "porque ele toca o áudio.")
        limite = min(300.0, 25.0 + len(preparado) * 0.15)
        r = subprocess.run(comando, stdin=subprocess.DEVNULL,
                           capture_output=True, cwd=kvs.koko_workdir(),
                           timeout=limite)
        if r.returncode != 0 or not os.path.exists(saida) \
                or os.path.getsize(saida) < 100:
            detalhe = (r.stderr or b"").decode(
                "utf-8", "replace").strip().splitlines()
            raise RuntimeError(
                "o koko não gerou o áudio"
                + (f" — {detalhe[-1]}" if detalhe else ""))
        partes.append(saida)
    if not partes:
        raise RuntimeError("nada para falar depois da limpeza do texto.")
    return partes


# Mesmo render, mas num subprocesso com o python3 do SISTEMA: o venv
# do Dublador pode não enxergar os módulos do falador (numpy etc.).
_SCRIPT_RENDER_KOKO = r"""
import json, os, subprocess, sys
sys.path.insert(0, sys.argv[1])
voz, texto, destino = sys.argv[2], sys.argv[3], sys.argv[4]
from services import kokoro_voice_service as kvs
problema = kvs.koko_problem(voz)
if problema:
    print(json.dumps({"erro": str(problema)})); raise SystemExit(0)
limite = int(getattr(kvs, "KOKO_MAX_SEGMENT_CHARS", 220))
pedacos = []
for parte in (ln.strip() for ln in kvs.prepare_koko_text(texto).split("\n")):
    if not parte:
        continue
    if pedacos and len(pedacos[-1]) + 1 + len(parte) <= limite:
        pedacos[-1] += " " + parte
    else:
        pedacos.append(parte)
partes = []
for i, pedaco in enumerate(pedacos or [texto]):
    preparado = " ".join(kvs.prepare_koko_text(pedaco).split("\n"))
    if not any(c.isalnum() for c in preparado):
        continue
    saida = destino if i == 0 else "%s.parte%d.wav" % (destino, i)
    comando = kvs.build_koko_command(
        voz, speed=kvs.kokoro_speed(0), text=preparado, output=saida)
    if "pipe" in comando or "text" not in comando:
        print(json.dumps({"erro": "comando sem 'koko text'"}))
        raise SystemExit(0)
    r = subprocess.run(comando, stdin=subprocess.DEVNULL,
                       capture_output=True, cwd=kvs.koko_workdir(),
                       timeout=min(300.0, 25.0 + len(preparado) * 0.15))
    if r.returncode != 0 or not os.path.exists(saida) \
            or os.path.getsize(saida) < 100:
        detalhe = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()
        print(json.dumps({"erro": "o koko nao gerou o audio"
                          + (" - " + detalhe[-1] if detalhe else "")}))
        raise SystemExit(0)
    partes.append(saida)
print(json.dumps({"partes": partes}))
"""


def _renderizar_koko_python_sistema(texto, voz, destino_wav):
    if not os.path.isdir(TTS_BIGLINUX_DIR):
        raise RuntimeError(f"falador não encontrado em {TTS_BIGLINUX_DIR}")
    python_sistema = "/usr/bin/python3" if os.path.exists(
        "/usr/bin/python3") else shutil.which("python3")
    if not python_sistema:
        raise RuntimeError("python3 do sistema não encontrado")
    r = subprocess.run(
        [python_sistema, "-s", "-c", _SCRIPT_RENDER_KOKO,
         TTS_BIGLINUX_DIR, voz, texto, destino_wav],
        capture_output=True, text=True, timeout=600)
    try:
        resultado = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        detalhe = (r.stderr or r.stdout or "").strip().splitlines()
        raise RuntimeError(
            "não consegui usar o serviço do falador pelo python3 do "
            "sistema" + (f" — {detalhe[-1]}" if detalhe else ""))
    if resultado.get("erro"):
        raise RuntimeError(resultado["erro"])
    return resultado["partes"]


def _comando_koko_documentado(voz, idioma_koko, wav, texto):
    """Último recurso: opções documentadas do koko (kokorox)."""
    return [binario_koko(), "-d", voices_bin_ativo(),
            "-s", voz, "text", "-o", wav,
            "--lan", idioma_koko, "--", texto]


def _juntar_partes_mp3(partes, destino_mp3):
    if len(partes) == 1:
        _wav_para_mp3(partes[0], destino_mp3)
    else:
        lista = destino_mp3 + ".lista.txt"
        with open(lista, "w", encoding="utf-8") as f:
            for parte in partes:
                f.write(f"file '{os.path.abspath(parte)}'\n")
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
             "-i", lista, "-codec:a", "libmp3lame", "-q:a", "3",
             destino_mp3], check=True)
        os.remove(lista)
    for parte in partes:
        if os.path.exists(parte):
            os.remove(parte)


def _gerar_kokoro_biglinux(texto, idioma, destino_mp3):
    if idioma not in KOKORO_VOZ_PADRAO:
        raise RuntimeError(f"O Kokoro não tem voz para '{idioma}' "
                           "(alemão, por exemplo, ele não cobre).")
    info = kokoro_biglinux()
    if not info["binario_koko"]:
        raise RuntimeError(
            "binário 'koko' não encontrado (pacote biglinux-kokoro-tts "
            "não instalado?).")
    if not info["voices_ativo"]:
        raise RuntimeError(
            "voices.bin do Kokoro não encontrado em "
            f"{KOKORO_VOICES_SISTEMA} nem em {KOKORO_VOICES_USUARIO}.")
    voz = KOKORO_VOZ_PADRAO[idioma]
    if voz not in info["vozes"]:
        raise RuntimeError(
            f"a voz '{voz}' não está no voices.bin instalado "
            f"(vozes presentes: {', '.join(info['vozes']) or 'nenhuma'}). "
            "Baixe ela no Gerenciador de Vozes do app TTS BigLinux. "
            "Não gero com outra voz sem avisar, porque o koko trocaria "
            "a voz em silêncio.")
    wav = os.path.abspath(destino_mp3 + ".wav")
    erros = []
    # 1) serviço do falador importado aqui (caminho do ChatToon)
    kvs = _carregar_kvs()
    if kvs is not None:
        try:
            partes = _renderizar_koko(kvs, texto, voz, wav)
            _juntar_partes_mp3(partes, destino_mp3)
            return
        except Exception as e:
            erros.append(f"serviço do falador: {e}")
    else:
        erros.append(f"import do falador: {_kvs_erro}")
    # 2) mesmo serviço, via python3 do sistema (venv sem os módulos)
    try:
        partes = _renderizar_koko_python_sistema(texto, voz, wav)
        _juntar_partes_mp3(partes, destino_mp3)
        return
    except Exception as e:
        erros.append(f"python3 do sistema: {e}")
    # 3) comando pelas opções documentadas do koko
    comando = _comando_koko_documentado(
        voz, KOKORO_LAN_KOKO[idioma], wav, _preparar_texto_koko(texto))
    trabalho = os.path.join(
        os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir(),
        "dublador-koko")
    os.makedirs(trabalho, exist_ok=True)
    r = subprocess.run(comando, stdin=subprocess.DEVNULL,
                       capture_output=True, cwd=trabalho, timeout=300)
    if r.returncode != 0 or not os.path.exists(wav) \
            or os.path.getsize(wav) < 100:
        detalhe = (r.stderr or r.stdout or b"").decode(
            "utf-8", "replace").strip().splitlines()
        erros.append("koko direto: "
                     + (detalhe[-1] if detalhe else "sem áudio"))
        raise RuntimeError("; ".join(erros))
    _wav_para_mp3(wav, destino_mp3)
    os.remove(wav)


_kokoro_pipelines = {}


def _gerar_kokoro_python(texto, idioma, destino_mp3):
    """Reserva: pacote Python do Kokoro (PyPI), se estiver no venv."""
    lang = KOKORO_LANG.get(idioma)
    if not lang:
        raise RuntimeError(f"O Kokoro não tem voz para '{idioma}' "
                           "(alemão, por exemplo, ele não cobre).")
    try:
        from kokoro import KPipeline
    except Exception as e:
        raise RuntimeError(f"Pacote Python do Kokoro não importável: {e}")
    if lang not in _kokoro_pipelines:
        _kokoro_pipelines[lang] = KPipeline(lang_code=lang)
    pipeline = _kokoro_pipelines[lang]
    voz = KOKORO_VOZ_PADRAO[idioma]
    amostras = []
    taxa = 24000
    for _grafemas, _fonemas, audio in pipeline(texto, voice=voz):
        amostras.append(audio)
    if not amostras:
        raise RuntimeError("Kokoro não gerou áudio para esse trecho.")
    import struct
    wav = destino_mp3 + ".wav"
    pcm = b"".join(
        struct.pack("<%dh" % len(a),
                    *[max(-32767, min(32767, int(float(x) * 32767))) for x in a])
        for a in amostras)
    with open(wav, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt "
                + struct.pack("<IHHIIHH", 16, 1, 1, taxa, taxa * 2, 2, 16)
                + b"data" + struct.pack("<I", len(pcm)) + pcm)
    _wav_para_mp3(wav, destino_mp3)
    os.remove(wav)


def _gerar_espeak(texto, idioma, destino_mp3):
    binario = shutil.which("espeak-ng")
    if not binario:
        raise RuntimeError("espeak-ng não encontrado no PC.")
    wav = destino_mp3 + ".wav"
    subprocess.run([binario, "-v", ESPEAK_VOZ.get(idioma, idioma),
                    "-w", wav, texto], check=True)
    _wav_para_mp3(wav, destino_mp3)
    os.remove(wav)


def gerar_voz_offline(texto, idioma, destino_mp3):
    """
    Tenta, nesta ordem: Kokoro do BigLinux (binário koko, melhor
    qualidade), Kokoro Python (se instalado no venv), Piper,
    espeak-ng (quebra-galho, voz robótica). Devolve o nome do motor
    usado. Levanta RuntimeError listando por que cada um falhou.
    """
    erros = []
    for nome, funcao in (("Kokoro (BigLinux)", _gerar_kokoro_biglinux),
                         ("Kokoro (Python)", _gerar_kokoro_python),
                         ("Piper", _gerar_piper),
                         ("espeak-ng", _gerar_espeak)):
        try:
            funcao(texto, idioma, destino_mp3)
            return nome
        except Exception as e:
            erros.append(f"{nome}: {e}")
    raise RuntimeError("Nenhum motor offline conseguiu gerar a voz:\n  "
                       + "\n  ".join(erros)
                       + "\nRode o verificar-vozes.py e me mande o resultado.")


if __name__ == "__main__":
    print(json.dumps(detectar(), indent=2, ensure_ascii=False))
    sys.exit(0)
