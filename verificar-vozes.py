#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Verifica quais motores/vozes offline existem neste PC (BigLinux) e
salva o resultado em vozes-no-pc.txt, na mesma pasta. É só rodar e
colar o resultado (ou o arquivo) na conversa com o Muzy.

Uso:  python3 verificar-vozes.py
Não instala nem baixa nada; só olha.

Correção de 21/12/2026: o Kokoro do BigLinux não é o pacote Python
do PyPI — é o pacote biglinux-kokoro-tts (binário `koko`, modelo em
/usr/share/biglinux-kokoro-tts/model/ e vozes em voices.bin). É isso
que este verificador procura agora, listando as vozes instaladas.
"""

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vozes_offline  # noqa: E402

linhas = []


def diz(texto=""):
    print(texto)
    linhas.append(texto)


def comando_ok(args, limite=15):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=15)
        return (r.stdout + r.stderr).strip().splitlines()[:limite]
    except Exception as e:
        return [f"(erro: {e})"]


info = vozes_offline.detectar()
koko = info["kokoro_biglinux"]

diz("=== Motores de voz neste PC ===")
diz()
diz("Kokoro do BigLinux (pacote biglinux-kokoro-tts):")
diz(f"  binário koko: {koko['binario_koko'] or 'NÃO encontrado'}")
diz(f"  modelo: {koko['modelo_dir'] or 'NÃO encontrado'}"
    + (f" ({', '.join(koko['modelo_arquivos'])})"
       if koko["modelo_arquivos"] else ""))
diz(f"  voices.bin do sistema: {koko['voices_sistema'] or 'não existe'}")
diz(f"  voices.bin do usuário: {koko['voices_usuario'] or 'não existe'}")
diz(f"  voices.bin em uso: {koko['voices_ativo'] or 'nenhum'}")
if koko["vozes"]:
    diz(f"  vozes Kokoro instaladas ({len(koko['vozes'])}):")
    for voz in koko["vozes"]:
        marca = ""
        if voz == "if_sara":
            marca = "   <-- Sara, italiana feminina (a da Dezinha)"
        elif voz == "im_nicola":
            marca = "   <-- Nicola, italiano masculino"
        elif voz in vozes_offline.KOKORO_VOZES_BASE:
            marca = "   (voz base do pacote)"
        diz(f"    - {voz}{marca}")
else:
    diz("  vozes Kokoro instaladas: nenhuma encontrada")
diz(f"  Sara (if_sara) instalada: {'SIM' if koko['tem_sara'] else 'NÃO'}")
diz(f"  Nicola (im_nicola) instalado: {'SIM' if koko['tem_nicola'] else 'não'}")

# Status pelo serviço do próprio falador (mesmo caminho do ChatToon)
diz()
diz("Status pelo serviço do falador (kokoro_voice_service.get_voice_status):")
if not os.path.isdir(vozes_offline.TTS_BIGLINUX_DIR):
    diz(f"  falador não encontrado em {vozes_offline.TTS_BIGLINUX_DIR}")
else:
    import json
    import shutil
    script = (
        "import json, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from services import kokoro_voice_service as kvs\n"
        "print(json.dumps(kvs.get_voice_status()))\n")
    python_sistema = "/usr/bin/python3" if os.path.exists(
        "/usr/bin/python3") else shutil.which("python3")
    try:
        r = subprocess.run(
            [python_sistema, "-s", "-c", script,
             vozes_offline.TTS_BIGLINUX_DIR],
            capture_output=True, text=True, timeout=120)
        for linha in json.loads(r.stdout.strip().splitlines()[-1]):
            if linha.get("voice_id") in ("if_sara", "im_nicola") \
                    or linha.get("installed") == "yes":
                diz(f"  {linha.get('voice_id')}: "
                    f"{linha.get('display_name')} "
                    f"({linha.get('language')}) — instalada: "
                    f"{linha.get('installed')}, base: "
                    f"{linha.get('is_base')}")
    except Exception as e:
        detalhe = ""
        try:
            detalhe = (r.stderr or "").strip().splitlines()[-1]
        except Exception:
            pass
        diz(f"  não consegui consultar: {detalhe or e}")
diz(f"Kokoro pacote Python (PyPI, reserva): "
    f"{'SIM' if info['kokoro_python'] else 'não'}")

if koko["binario_koko"]:
    diz()
    diz("Ajuda do koko (pra conferir as opções neste PC):")
    for linha in comando_ok([koko["binario_koko"], "--help"]):
        diz(f"  {linha}")
    diz("Ajuda do 'koko text':")
    for linha in comando_ok([koko["binario_koko"], "text", "--help"]):
        diz(f"  {linha}")

diz()
diz(f"Piper (programa): {info['piper_binario'] or 'não encontrado'}")
diz("Vozes do Piper encontradas (.onnx):")
if info["modelos_piper"]:
    for modelo in info["modelos_piper"]:
        diz(f"  - {modelo}")
else:
    diz("  (nenhuma nas pastas comuns)")
if info["modelos_piper"] and not info["piper_binario"]:
    diz("  (sem o programa piper/piper-tts, essas vozes só falam "
        "pelo motor interno do falador)")

diz()
diz(f"espeak-ng: {info['espeak_ng'] or 'não encontrado'}")
diz(f"RHVoice: {info['rhvoice'] or 'não encontrado'}")

if info["espeak_ng"]:
    diz()
    diz("Vozes do espeak-ng para os idiomas do Dublador:")
    for idioma in ("it", "fr", "de", "es", "en"):
        saida = comando_ok(["espeak-ng", "--voices=" + idioma], limite=3)
        diz(f"  {idioma}: {saida[1] if len(saida) > 1 else '(nenhuma)'}")

diz()
diz("Resumo para italiano (o que importa pra Dezinha):")
if koko["instalado"] and koko["tem_sara"]:
    diz("  - Kokoro do BigLinux pronto, com a Sara (if_sara) instalada. "
        "A opção offline já pode usar ela.")
elif koko["instalado"]:
    diz("  - Kokoro do BigLinux presente, mas a Sara (if_sara) NÃO está "
        "no voices.bin. Baixa ela no Gerenciador de Vozes do app "
        "TTS BigLinux.")
elif koko["binario_koko"] or koko["voices_ativo"]:
    diz("  - Kokoro do BigLinux incompleto (falta binário ou voices.bin, "
        "ver acima).")
else:
    diz("  - Kokoro do BigLinux não encontrado neste PC.")
modelo_it = vozes_offline.modelo_piper_para("it")
if modelo_it:
    diz(f"  - Piper com voz italiana: {os.path.basename(modelo_it)}")
if not koko["tem_sara"] and not modelo_it:
    diz("  - Sem voz italiana neural confirmada ainda (só o espeak-ng, "
        "que é robótico, se ele estiver aí).")

destino = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "vozes-no-pc.txt")
with open(destino, "w", encoding="utf-8") as f:
    f.write("\n".join(linhas) + "\n")
print(f"\nResultado salvo em: {destino}")
print("Cola esse texto na conversa que eu monto a opção offline certinha.")
