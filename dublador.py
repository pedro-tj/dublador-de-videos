#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Dublador de Vídeos — faixa de áudio dublada para vídeos da Dezinha (e do Pedro).

O que ele faz, em 4 passos:
  1. Lê o arquivo de legendas (.srt ou .vtt) baixado do YouTube Studio.
  2. Traduz cada trecho do português para italiano (grátis, via internet).
  3. Gera a voz italiana de cada trecho (grátis, via internet).
  4. Monta a faixa final com a MESMA duração do vídeo, com cada fala
     começando no tempo certo da legenda. Salva em MP3.

Uso:
  python3 dublador.py legenda.srt
  python3 dublador.py legenda.vtt --duracao 20:04
  python3 dublador.py legenda.srt --voz it-IT-ElsaNeural

Requisitos (instalar uma vez):
  pip install --user edge-tts deep-translator
  ffmpeg instalado no sistema (BigLinux: sudo pacman -S ffmpeg)

Sem o arquivo de legendas? Dá para usar um texto corrido:
  python3 dublador.py roteiro.txt --texto
Nesse modo o áudio sai contínuo, sem sincronia fina (bom para testar a voz).
"""

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

# ---------------------------------------------------------------- legendas

def tempo_para_segundos(t):
    """'00:01:23,456' ou '01:23.456' -> 83.456"""
    t = t.strip().replace(",", ".")
    partes = t.split(":")
    if len(partes) == 3:
        h, m, s = partes
    elif len(partes) == 2:
        h, m, s = "0", partes[0], partes[1]
    else:
        return float(t)
    return int(h) * 3600 + int(m) * 60 + float(s)


def ler_legenda(caminho, duracao_total=None):
    """Retorna lista de (inicio_seg, fim_seg, texto).

    Aceita .srt, .vtt, .sbv e o transcript.txt do YouTube Studio
    (linhas no formato '0:00 texto da fala', só com o tempo de início;
    o fim de cada trecho é o início do próximo).
    """
    with open(caminho, encoding="utf-8-sig", errors="replace") as f:
        conteudo = f.read()
    trechos = _ler_srt_vtt(conteudo)
    if trechos:
        return trechos
    trechos = _ler_sbv(conteudo)
    if trechos:
        return trechos
    trechos = _ler_transcript_txt(conteudo)
    if trechos:
        return trechos
    return _ler_texto_corrido(conteudo, duracao_total)


def _ler_texto_corrido(conteudo, duracao_total=None):
    """Texto sem tempos (ex.: transcript.txt baixado do editor de legendas,
    que vem só com a fala). Divide em frases e distribui os tempos
    proporcionalmente ao tamanho de cada frase ao longo do vídeo.
    A sincronia é aproximada; para sincronia fina, use .srt/.vtt."""
    texto = re.sub(r"\[[^\]]*\]", "", conteudo)
    texto = re.sub(r"\s+", " ", texto).strip()
    if not texto:
        return []
    frases = [f.strip() for f in re.split(r"(?<=[.!?…])\s+", texto) if f.strip()]
    # junta frases curtas até ~180 caracteres
    blocos = []
    atual = ""
    for frase in frases:
        if atual and len(atual) + len(frase) > 180:
            blocos.append(atual)
            atual = frase
        else:
            atual = (atual + " " + frase).strip()
    if atual:
        blocos.append(atual)
    total_chars = sum(len(b) for b in blocos) or 1
    total_seg = duracao_total or max(len(blocos) * 8, 60)
    trechos = []
    acumulado = 0
    for bloco in blocos:
        inicio = total_seg * acumulado / total_chars
        acumulado += len(bloco)
        fim = total_seg * acumulado / total_chars
        trechos.append((inicio, fim, bloco))
    return trechos


def _ler_transcript_txt(conteudo):
    """transcript.txt do Studio: '0:00 texto' ou '1:02:03 texto' por linha."""
    padrao = re.compile(r"^\s*(?:(\d+):)?(\d{1,2}):(\d{2})\s+(.+?)\s*$")
    brutos = []
    for linha in conteudo.splitlines():
        m = padrao.match(linha)
        if not m:
            # linha de continuação da fala anterior
            if brutos and linha.strip():
                ini, txt = brutos[-1]
                brutos[-1] = (ini, (txt + " " + linha.strip()).strip())
            continue
        h = int(m.group(1) or 0)
        inicio = h * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        texto = re.sub(r"\[[^\]]*\]", "", m.group(4))
        texto = re.sub(r"\s+", " ", texto).strip()
        if texto:
            brutos.append((inicio, texto))
    trechos = []
    for i, (inicio, texto) in enumerate(brutos):
        fim = brutos[i + 1][0] if i + 1 < len(brutos) else inicio + 4
        trechos.append((float(inicio), float(fim), texto))
    return trechos


def _ler_srt_vtt(conteudo):
    trechos = []
    padrao = re.compile(
        r"(\d{1,2}:\d{2}:\d{2}[.,]\d{3}|\d{1,2}:\d{2}[.,]\d{3})\s*-->\s*"
        r"(\d{1,2}:\d{2}:\d{2}[.,]\d{3}|\d{1,2}:\d{2}[.,]\d{3})"
    )
    blocos = re.split(r"\n\s*\n", conteudo)
    for bloco in blocos:
        m = padrao.search(bloco)
        if not m:
            continue
        inicio = tempo_para_segundos(m.group(1))
        fim = tempo_para_segundos(m.group(2))
        linhas = bloco[m.end():].strip().splitlines()
        texto = " ".join(l.strip() for l in linhas if l.strip())
        texto = re.sub(r"<[^>]+>", "", texto)          # tira tags do VTT
        texto = re.sub(r"\[[^\]]*\]", "", texto)        # tira [música] etc.
        texto = re.sub(r"\s+", " ", texto).strip()
        if texto:
            trechos.append((inicio, fim, texto))
    return trechos


def _ler_sbv(conteudo):
    """Formato .sbv do YouTube: '0:00:00.000,0:00:03.500' numa linha,
    o texto da fala nas linhas seguintes, linha em branco entre trechos."""
    padrao = re.compile(
        r"^\s*(\d{1,2}:\d{2}:\d{2}\.\d{3})\s*,\s*"
        r"(\d{1,2}:\d{2}:\d{2}\.\d{3})\s*$")
    trechos = []
    inicio = fim = None
    linhas = []

    def fechar():
        if inicio is None:
            return
        texto = " ".join(l.strip() for l in linhas if l.strip())
        texto = re.sub(r"<[^>]+>", "", texto)
        texto = re.sub(r"\[[^\]]*\]", "", texto)
        texto = re.sub(r"\s+", " ", texto).strip()
        if texto:
            trechos.append((inicio, fim, texto))

    for linha in conteudo.splitlines():
        m = padrao.match(linha)
        if m:
            fechar()
            inicio = tempo_para_segundos(m.group(1))
            fim = tempo_para_segundos(m.group(2))
            linhas = []
        elif inicio is not None:
            linhas.append(linha)
    fechar()
    return trechos


def juntar_trechos(trechos, max_chars=220):
    """Junta trechos vizinhos em frases maiores (voz mais natural),
    mantendo o tempo de início do primeiro e o fim do último."""
    if not trechos:
        return []
    juntos = []
    ini, fim, txt = trechos[0]
    for i, f, t in trechos[1:]:
        # junta só se a frase ainda não terminou (legenda cortada no meio)
        if len(txt) < max_chars and not txt.rstrip().endswith((".", "!", "?", "…")):
            txt = (txt + " " + t).strip()
            fim = f
        else:
            juntos.append((ini, fim, txt))
            ini, fim, txt = i, f, t
    juntos.append((ini, fim, txt))
    return juntos

# ---------------------------------------------------------------- tradução

# ---------------------------------------------------------------- tradução local (Ollama)

NOMES_IDIOMA = {"it": "italiano", "fr": "francês", "de": "alemão",
                "es": "espanhol", "en": "inglês", "pt": "português"}
# Modelos preferidos para traduzir, do melhor para o mais leve.
# O qwen2.5-coder:3b (que o Pedro já tem) entra na lista para funcionar
# sem baixar nada; um modelo de conversa (qwen2.5:7b) traduz melhor.
MODELOS_PREFERIDOS = ["qwen2.5:7b", "qwen2.5:14b", "llama3.1:8b",
                      "qwen2.5:3b", "qwen2.5-coder:7b", "qwen2.5-coder:3b"]


def _ollama_url():
    return os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")


def _ollama_modelo():
    """Descobre um modelo instalado no Ollama local. None se não responder."""
    forcado = os.environ.get("OLLAMA_MODELO")
    if forcado:
        return forcado
    try:
        with urllib.request.urlopen(_ollama_url() + "/api/tags", timeout=3) as r:
            dados = json.loads(r.read().decode("utf-8"))
    except Exception:
        return None
    instalados = [m.get("name", "") for m in dados.get("models", [])]
    if not instalados:
        return None
    for preferido in MODELOS_PREFERIDOS:
        if preferido in instalados:
            return preferido
    return instalados[0]


def _traduzir_ollama(texto, destino, modelo):
    idioma = NOMES_IDIOMA.get(destino, destino)
    prompt = (
        f"Traduza o texto abaixo do português para {idioma}. "
        "Responda SOMENTE com a tradução, sem explicações, sem aspas "
        "e sem repetir o original. Mantenha números, medidas e nomes "
        "de materiais como estão.\n\n" + texto)
    corpo = json.dumps({
        "model": modelo,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.2},
    }).encode("utf-8")
    pedido = urllib.request.Request(
        _ollama_url() + "/api/generate", data=corpo,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(pedido, timeout=180) as r:
        dados = json.loads(r.read().decode("utf-8"))
    traduzido = (dados.get("response") or "").strip().strip('"').strip()
    return traduzido or None


def traduzir(textos, destino="it", motor="auto"):
    """Traduz uma lista de textos pt -> destino.

    motor="auto" (padrão): tenta o Ollama do próprio computador primeiro
    (sem limite nem bloqueio) e usa os serviços gratuitos da internet
    (MyMemory, depois Google) só se o Ollama não responder ou falhar
    num trecho. motor="internet" pula o Ollama.
    """
    modelo = _ollama_modelo() if motor != "internet" else None
    if modelo:
        print(f"  traduzindo no Ollama local (modelo {modelo})")
    elif motor != "internet":
        print("  Ollama local não respondeu; usando os serviços da internet")
    resultado_ollama = []
    if modelo:
        for n, texto in enumerate(textos, 1):
            try:
                traduzido = _traduzir_ollama(texto, destino, modelo)
            except Exception:
                traduzido = None
            resultado_ollama.append(traduzido)
            if n % 20 == 0:
                print(f"  traduzidos {n}/{len(textos)} trechos (Ollama)")
        if all(resultado_ollama):
            return resultado_ollama
        faltando = sum(1 for t in resultado_ollama if not t)
        print(f"  {faltando} trecho(s) sem tradução local; "
              "completando pela internet")
        # traduz pela internet só o que faltou, mantendo o resto local
        indices = [i for i, t in enumerate(resultado_ollama) if not t]
        reserva = traduzir([textos[i] for i in indices], destino,
                           motor="internet")
        for i, traduzido in zip(indices, reserva):
            resultado_ollama[i] = traduzido
        return resultado_ollama

    try:
        from deep_translator import GoogleTranslator
    except ImportError:
        sys.exit("Falta a biblioteca de tradução. Rode:\n"
                 "  pip install --user deep-translator edge-tts")
    # MyMemory: serviço gratuito, limite generoso e sem bloqueio rápido.
    # Google entra como reserva, com ritmo lento para não bater no limite.
    from deep_translator import MyMemoryTranslator
    # MyMemory usa códigos com região: it-IT, es-ES, en-US...
    codigos = {"it": "it-IT", "es": "es-ES", "en": "en-US",
               "fr": "fr-FR", "de": "de-DE", "pt": "pt-BR"}
    memoria = MyMemoryTranslator(source="pt-BR",
                                 target=codigos.get(destino, destino))
    google = GoogleTranslator(source="pt", target=destino)
    resultado = []
    for n, texto in enumerate(textos, 1):
        traduzido = None
        for tentativa in range(3):
            try:
                traduzido = memoria.translate(texto)
                break
            except Exception:
                time.sleep(2 ** tentativa * 2)
        if not traduzido:
            try:
                traduzido = google.translate(texto)
            except Exception:
                print(f"  aviso: trecho {n} não traduziu; mantendo o original")
                traduzido = texto
            time.sleep(1.0)
        resultado.append(traduzido or texto)
        time.sleep(0.3)
        if n % 20 == 0:
            print(f"  traduzidos {n}/{len(textos)} trechos")
    return resultado

# ---------------------------------------------------------------- voz

async def gerar_voz(texto, voz, destino_mp3):
    import edge_tts
    comunicador = edge_tts.Communicate(texto, voz)
    await comunicador.save(destino_mp3)


def gerar_voz_trecho(texto, voz, idioma, destino_mp3, motor_voz="microsoft"):
    """Gera a voz de um trecho: Microsoft (internet) ou offline (PC)."""
    if motor_voz == "offline":
        import vozes_offline
        return vozes_offline.gerar_voz_offline(texto, idioma, destino_mp3)
    asyncio.run(gerar_voz(texto, voz, destino_mp3))
    return "Microsoft"


def duracao_audio(caminho):
    saida = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", caminho],
        capture_output=True, text=True)
    try:
        return float(saida.stdout.strip())
    except ValueError:
        return 0.0

# ---------------------------------------------------------------- montagem

def montar_faixa(segmentos, duracao_total, saida_mp3):
    """
    segmentos: lista de (inicio_seg, caminho_mp3_do_trecho)
    Monta um MP3 único de duracao_total segundos, com silêncio nos intervalos.
    """
    if not segmentos:
        sys.exit("Nenhum trecho de áudio para montar.")
    entradas = []
    filtros = []
    for i, (inicio, caminho) in enumerate(segmentos):
        entradas += ["-i", caminho]
        atraso_ms = int(inicio * 1000)
        filtros.append(f"[{i}:a]adelay={atraso_ms}|{atraso_ms}[a{i}]")
    rotulos = "".join(f"[a{i}]" for i in range(len(segmentos)))
    filtros.append(
        f"{rotulos}amix=inputs={len(segmentos)}:duration=longest:normalize=0,"
        f"apad,atrim=0:{duracao_total:.3f}[saida]")
    comando = (["ffmpeg", "-y", "-v", "error"] + entradas +
               ["-filter_complex", ";".join(filtros),
                "-map", "[saida]", "-codec:a", "libmp3lame", "-q:a", "3",
                saida_mp3])
    subprocess.run(comando, check=True)


def acelerar_se_preciso(caminho, duracao_maxima, pasta):
    """Se a fala italiana ficou mais longa que o espaço da legenda,
    acelera um pouco (no máximo 1.35x) para não invadir o trecho seguinte."""
    dur = duracao_audio(caminho)
    if dur <= duracao_maxima or duracao_maxima <= 0:
        return caminho
    fator = min(dur / duracao_maxima, 1.35)
    novo = os.path.join(pasta, os.path.basename(caminho).replace(".mp3", "-rapido.mp3"))
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", caminho,
         "-filter:a", f"atempo={fator:.3f}", novo], check=True)
    return novo

# ---------------------------------------------------------------- principal

def main():
    ap = argparse.ArgumentParser(
        description="Gera faixa de áudio dublada em italiano a partir das legendas do vídeo.")
    ap.add_argument("arquivo", help="arquivo de legendas .srt/.vtt (ou .txt com --texto)")
    ap.add_argument("--duracao", help="duração total do vídeo, ex.: 20:04 ou 1204 (segundos). "
                                      "Sem isso, usa o fim da última legenda.")
    ap.add_argument("--voz", default="it-IT-ElsaNeural",
                    help="voz italiana (padrão: it-IT-ElsaNeural, feminina). "
                         "Outra opção feminina: it-IT-IsabellaNeural. Masculina: it-IT-DiegoNeural.")
    ap.add_argument("--idioma", default="it", help="idioma de destino (padrão: it = italiano)")
    ap.add_argument("--texto", action="store_true",
                    help="o arquivo é texto corrido, sem tempos (áudio contínuo, sem sincronia)")
    ap.add_argument("--saida", help="nome do MP3 final (padrão: dublagem-<idioma>.mp3)")
    ap.add_argument("--motor-voz", choices=["microsoft", "offline"],
                    default="microsoft",
                    help="microsoft = vozes da Microsoft (precisa de internet); "
                         "offline = motores do PC (Kokoro/Piper/espeak-ng), "
                         "sem internet")
    ap.add_argument("--tradutor", choices=["auto", "ollama", "internet", "nenhum"],
                    default="auto",
                    help="auto/ollama = traduz no Ollama local, internet "
                         "só de reserva; internet = MyMemory/Google; "
                         "nenhum = o arquivo já está traduzido (ex.: pelo "
                         "Gemini), só gera a voz")
    args = ap.parse_args()

    if not os.path.isfile(args.arquivo):
        sys.exit(f"Arquivo não encontrado: {args.arquivo}")
    if subprocess.run(["which", "ffmpeg"], capture_output=True).returncode != 0:
        sys.exit("Falta o ffmpeg. No BigLinux:  sudo pacman -S ffmpeg")
    if args.motor_voz == "microsoft":
        try:
            import edge_tts  # noqa: F401
        except ImportError:
            sys.exit("Falta a biblioteca de voz. Rode:\n"
                     "  venv/bin/pip install edge-tts deep-translator")

    saida = args.saida or f"dublagem-{args.idioma}.mp3"

    # ---- modo texto corrido (teste de voz) ----
    if args.texto:
        with open(args.arquivo, encoding="utf-8-sig") as f:
            texto = f.read().strip()
        if args.tradutor == "nenhum":
            traduzido = texto
            print("Texto já traduzido: gerando a voz direto, sem traduzir.")
        else:
            print("Traduzindo o texto...")
            traduzido = traduzir([texto], args.idioma, motor=args.tradutor)[0]
        print("Gerando a voz...")
        motor = gerar_voz_trecho(traduzido, args.voz, args.idioma, saida,
                                 args.motor_voz)
        print(f"Motor de voz usado: {motor}")
        print(f"Pronto: {saida} ({duracao_audio(saida):.0f} segundos)")
        return

    # ---- modo legenda sincronizada ----
    duracao_informada = None
    if args.duracao:
        duracao_informada = tempo_para_segundos(args.duracao) if ':' in args.duracao else float(args.duracao)
    trechos = juntar_trechos(ler_legenda(args.arquivo, duracao_informada))
    if not trechos:
        sys.exit("Não encontrei trechos de legenda nesse arquivo. "
                 "Confira se é o .srt, .vtt, .sbv ou transcript.txt baixado do YouTube Studio.")
    print(f"{len(trechos)} trechos de fala encontrados.")

    duracao_total = duracao_informada if duracao_informada else trechos[-1][1] + 2
    print(f"Duração da faixa final: {duracao_total:.0f} segundos.")

    if args.tradutor == "nenhum":
        print("Legenda já traduzida: gerando a voz direto, sem traduzir.")
        textos_it = [t[2] for t in trechos]
    else:
        print("Traduzindo...")
        textos_it = traduzir([t[2] for t in trechos], args.idioma, motor=args.tradutor)

    # guarda a tradução ao lado, para conferir antes de subir
    roteiro = os.path.splitext(saida)[0] + "-roteiro.txt"
    with open(roteiro, "w", encoding="utf-8") as f:
        for (ini, fim, _), texto in zip(trechos, textos_it):
            f.write(f"[{int(ini)//60:02d}:{int(ini)%60:02d}] {texto}\n")
    print(f"Roteiro traduzido salvo em: {roteiro}")

    with tempfile.TemporaryDirectory() as pasta:
        segmentos = []
        for n, ((ini, fim, _), texto) in enumerate(zip(trechos, textos_it), 1):
            caminho = os.path.join(pasta, f"trecho-{n:04d}.mp3")
            gerar_voz_trecho(texto, args.voz, args.idioma, caminho,
                             args.motor_voz)
            # espaço até o próximo trecho (ou até o fim do vídeo)
            proximo = trechos[n][0] if n < len(trechos) else duracao_total
            caminho = acelerar_se_preciso(caminho, max(proximo - ini, 0.5), pasta)
            segmentos.append((ini, caminho))
            if n % 20 == 0 or n == len(trechos):
                print(f"  voz gerada: {n}/{len(trechos)} trechos")
        print("Montando a faixa final sincronizada...")
        montar_faixa(segmentos, duracao_total, saida)

    print(f"Pronto: {saida} ({duracao_audio(saida):.0f} segundos)")
    print("Ouça a faixa inteira antes de subir. Para subir: YouTube Studio > "
          "o vídeo > Legendas/Idiomas > Adicionar faixa de áudio > Italiano.")


if __name__ == "__main__":
    main()
