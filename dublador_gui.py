#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Dublador de Vídeos — interface gráfica (janela com botões).

Uso:  python3 dublador_gui.py
Requer o dublador.py na mesma pasta e as bibliotecas:
  pip install --user edge-tts deep-translator
  (Tkinter já vem no Python; no BigLinux, se faltar: sudo pacman -S tk)
"""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dublador  # noqa: E402

VOZES = {
    "Italiano — Elsa (feminina)": "it-IT-ElsaNeural",
    "Italiano — Isabella (feminina)": "it-IT-IsabellaNeural",
    "Italiano — Diego (masculina)": "it-IT-DiegoNeural",
    "Francês — Denise (feminina)": "fr-FR-DeniseNeural",
    "Francês — Henri (masculina)": "fr-FR-HenriNeural",
    "Alemão — Katja (feminina)": "de-DE-KatjaNeural",
    "Alemão — Conrad (masculina)": "de-DE-ConradNeural",
    "Espanhol — Elvira (feminina)": "es-ES-ElviraNeural",
    "Inglês — Aria (feminina)": "en-US-AriaNeural",
}
IDIOMAS = {"it-IT": "it", "fr-FR": "fr", "de-DE": "de",
           "es-ES": "es", "en-US": "en"}


class Janela(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Dublador de Vídeos 🎙️")
        self.geometry("640x560")
        self.minsize(560, 480)
        self.fila = queue.Queue()
        self.arquivo = tk.StringVar()
        self.duracao = tk.StringVar()
        self.voz = tk.StringVar(value=list(VOZES)[0])
        self.saida = tk.StringVar(value="dublagem-it.mp3")
        self.tradutor = tk.StringVar(value="Ollama local (sem limite)")
        self.motor_voz = tk.StringVar(value="Microsoft (internet)")
        self._montar()
        self.after(150, self._ler_fila)

    # ---------------------------------------------------------- desenho
    def _montar(self):
        pad = {"padx": 12, "pady": 6}

        tk.Label(self, text="Dublador de Vídeos 🎙️",
                 font=("Sans", 16, "bold")).pack(pady=(12, 2))
        tk.Label(self, text="Gera a faixa de áudio dublada a partir das legendas do vídeo",
                 fg="#555555").pack(pady=(0, 8))

        # arquivo de legendas
        quadro = tk.LabelFrame(self, text="1. Arquivo de legendas (.srt, .vtt, .sbv ou transcript.txt do YouTube Studio)")
        quadro.pack(fill="x", **pad)
        tk.Entry(quadro, textvariable=self.arquivo).pack(
            side="left", fill="x", expand=True, padx=8, pady=8)
        tk.Button(quadro, text="Escolher…", command=self._escolher).pack(
            side="right", padx=8, pady=8)

        # duração + voz
        quadro2 = tk.LabelFrame(self, text="2. Duração do vídeo e voz")
        quadro2.pack(fill="x", **pad)
        tk.Label(quadro2, text="Duração (ex.: 20:04):").grid(
            row=0, column=0, sticky="e", padx=8, pady=8)
        tk.Entry(quadro2, textvariable=self.duracao, width=10).grid(
            row=0, column=1, sticky="w", pady=8)
        tk.Label(quadro2, text="(vazio = fim da última legenda)",
                 fg="#777777").grid(row=0, column=2, sticky="w", pady=8)
        tk.Label(quadro2, text="Voz:").grid(row=1, column=0, sticky="e", padx=8, pady=8)
        ttk.Combobox(quadro2, textvariable=self.voz, values=list(VOZES),
                     state="readonly", width=34).grid(
            row=1, column=1, columnspan=2, sticky="w", pady=8)
        tk.Label(quadro2, text="Tradutor:").grid(
            row=2, column=0, sticky="e", padx=8, pady=8)
        tk.Label(quadro2, text="Motor de voz:").grid(
            row=3, column=0, sticky="e", padx=8, pady=8)
        ttk.Combobox(quadro2, textvariable=self.motor_voz,
                     values=["Microsoft (internet)",
                             "Offline — motor do PC (Kokoro/Piper)"],
                     state="readonly", width=34).grid(
            row=3, column=1, columnspan=2, sticky="w", pady=8)
        ttk.Combobox(quadro2, textvariable=self.tradutor,
                     values=["Ollama local (sem limite)",
                             "Internet (MyMemory/Google)",
                             "Já traduzido — só gerar a voz"],
                     state="readonly", width=34).grid(
            row=2, column=1, columnspan=2, sticky="w", pady=8)

        # saída
        quadro3 = tk.LabelFrame(self, text="3. Arquivo de saída (MP3)")
        quadro3.pack(fill="x", **pad)
        tk.Entry(quadro3, textvariable=self.saida).pack(
            side="left", fill="x", expand=True, padx=8, pady=8)
        tk.Button(quadro3, text="Salvar como…", command=self._salvar_como).pack(
            side="right", padx=8, pady=8)

        # botão principal + progresso
        self.botao = tk.Button(self, text="▶  Gerar dublagem",
                               font=("Sans", 13, "bold"),
                               bg="#1e9e4a", fg="white",
                               activebackground="#177a39", activeforeground="white",
                               command=self._gerar)
        self.botao.pack(pady=10, ipadx=18, ipady=6)
        self.progresso = ttk.Progressbar(self, mode="indeterminate")
        self.progresso.pack(fill="x", padx=12)

        # registro
        tk.Label(self, text="Andamento:", anchor="w").pack(fill="x", padx=12, pady=(10, 0))
        self.registro = tk.Text(self, height=9, wrap="word", state="disabled",
                                bg="#111111", fg="#d6ffd6", font=("Monospace", 10))
        self.registro.pack(fill="both", expand=True, padx=12, pady=(2, 12))

    # ---------------------------------------------------------- ações
    def _escolher(self):
        caminho = filedialog.askopenfilename(
            title="Escolha o arquivo de legendas",
            filetypes=[("Legendas", "*.srt *.vtt *.sbv *.txt"), ("Todos os arquivos", "*.*")])
        if caminho:
            self.arquivo.set(caminho)
            base = os.path.splitext(os.path.basename(caminho))[0]
            self.saida.set(f"dublagem-{base}.mp3")

    def _salvar_como(self):
        caminho = filedialog.asksaveasfilename(
            title="Salvar a faixa dublada como",
            defaultextension=".mp3", filetypes=[("Áudio MP3", "*.mp3")],
            initialfile=self.saida.get())
        if caminho:
            self.saida.set(caminho)

    def _log(self, texto):
        self.fila.put(texto)

    def _ler_fila(self):
        try:
            while True:
                texto = self.fila.get_nowait()
                if texto == "__FIM_OK__":
                    self._terminar(True)
                elif texto.startswith("__FIM_ERRO__"):
                    self._terminar(False, texto.replace("__FIM_ERRO__", "", 1))
                else:
                    self.registro.configure(state="normal")
                    self.registro.insert("end", texto + "\n")
                    self.registro.see("end")
                    self.registro.configure(state="disabled")
        except queue.Empty:
            pass
        self.after(150, self._ler_fila)

    def _terminar(self, ok, erro=""):
        self.progresso.stop()
        self.botao.configure(state="normal")
        if ok:
            messagebox.showinfo(
                "Pronto!",
                f"Dublagem gerada:\n{self.saida.get()}\n\n"
                "Ouça a faixa inteira antes de subir no YouTube Studio.")
        else:
            messagebox.showerror("Deu erro", erro or "Algo deu errado. Veja o andamento.")

    def _gerar(self):
        arquivo = self.arquivo.get().strip()
        if not arquivo or not os.path.isfile(arquivo):
            messagebox.showwarning("Falta a legenda",
                                   "Escolha primeiro o arquivo de legendas (.srt, .vtt, .sbv ou transcript.txt).")
            return
        if subprocess.run(["which", "ffmpeg"], capture_output=True).returncode != 0:
            messagebox.showerror("Falta o ffmpeg",
                                 "Instale com:\n\nsudo pacman -S ffmpeg")
            return
        self.botao.configure(state="disabled")
        self.progresso.start(12)
        voz_id = VOZES[self.voz.get()]
        idioma = IDIOMAS.get(voz_id[:5], "it")
        threading.Thread(
            target=self._trabalhar,
            args=(arquivo, self.duracao.get().strip(), voz_id, idioma,
                  self.saida.get().strip() or "dublagem-it.mp3",
                  "internet" if self.tradutor.get().startswith("Internet")
                  else "nenhum" if self.tradutor.get().startswith("Já")
                  else "auto",
                  "offline" if self.motor_voz.get().startswith("Offline")
                  else "microsoft"),
            daemon=True).start()

    # ---------------------------------------------------------- trabalho
    def _trabalhar(self, arquivo, duracao_txt, voz_id, idioma, saida, motor="auto",
                   motor_voz="microsoft"):
        """Roda em segundo plano; avisa a janela pela fila."""
        import asyncio
        import tempfile
        try:
            duracao_informada = None
            if duracao_txt:
                duracao_informada = (dublador.tempo_para_segundos(duracao_txt)
                                     if ':' in duracao_txt else float(duracao_txt))
            trechos = dublador.juntar_trechos(
                dublador.ler_legenda(arquivo, duracao_informada))
            if not trechos:
                raise ValueError("Não encontrei trechos de legenda nesse arquivo. "
                                 "Confira se é o .srt, .vtt, .sbv ou transcript.txt baixado do YouTube Studio.")
            self._log(f"{len(trechos)} trechos de fala encontrados.")

            if duracao_txt:
                duracao_total = (dublador.tempo_para_segundos(duracao_txt)
                                 if ":" in duracao_txt else float(duracao_txt))
            else:
                duracao_total = trechos[-1][1] + 2
            self._log(f"Duração da faixa final: {duracao_total:.0f} segundos.")

            if motor == "nenhum":
                self._log("Legenda já traduzida: gerando a voz direto, "
                          "sem traduzir.")
                textos = [t[2] for t in trechos]
            else:
                self._log("Traduzindo… (Ollama local; internet só de reserva)"
                          if motor == "auto" else "Traduzindo pela internet…")
                textos = dublador.traduzir([t[2] for t in trechos], idioma,
                                           motor=motor)

            roteiro = os.path.splitext(saida)[0] + "-roteiro.txt"
            with open(roteiro, "w", encoding="utf-8") as f:
                for (ini, _fim, _), texto in zip(trechos, textos):
                    f.write(f"[{int(ini)//60:02d}:{int(ini)%60:02d}] {texto}\n")
            self._log(f"Roteiro traduzido salvo em: {roteiro}")

            with tempfile.TemporaryDirectory() as pasta:
                segmentos = []
                for n, ((ini, _fim, _), texto) in enumerate(zip(trechos, textos), 1):
                    caminho = os.path.join(pasta, f"trecho-{n:04d}.mp3")
                    usado = dublador.gerar_voz_trecho(
                        texto, voz_id, idioma, caminho, motor_voz)
                    if n == 1:
                        self._log(f"Motor de voz usado: {usado}")
                    proximo = trechos[n][0] if n < len(trechos) else duracao_total
                    caminho = dublador.acelerar_se_preciso(
                        caminho, max(proximo - ini, 0.5), pasta)
                    segmentos.append((ini, caminho))
                    if n % 10 == 0 or n == len(trechos):
                        self._log(f"Voz gerada: {n}/{len(trechos)} trechos")
                self._log("Montando a faixa final sincronizada…")
                dublador.montar_faixa(segmentos, duracao_total, saida)

            self._log(f"Pronto: {saida} ({dublador.duracao_audio(saida):.0f} segundos)")
            self._log("Ouça a faixa inteira antes de subir no Studio.")
            self.fila.put("__FIM_OK__")
        except SystemExit as e:          # dublador.py usa sys.exit p/ avisos
            self._log(f"Erro: {e}")
            self.fila.put(f"__FIM_ERRO__{e}")
        except Exception as e:
            self._log(f"Erro: {e}")
            self.fila.put(f"__FIM_ERRO__{e}")


if __name__ == "__main__":
    Janela().mainloop()
