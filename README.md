# Dublador Italiano 🇮🇹

Programa em Python para gerar a faixa de áudio dublada em italiano de vídeos
do YouTube, rodando no seu computador, grátis. Nasceu para dublar os vídeos do
canal Dezinha (@Dezinha_diy), mas serve para qualquer vídeo com legendas.

A dublagem automática do YouTube, para vídeos em português, só dubla para
inglês e espanhol. Este programa preenche a lacuna: traduz as legendas,
gera a voz no idioma escolhido e monta a faixa sincronizada para você subir
como faixa de áudio adicional no YouTube Studio.

## Como funciona

1. Você baixa o arquivo de legendas do vídeo no YouTube Studio.
2. O programa traduz cada trecho para italiano.
3. Gera a voz italiana de cada trecho.
4. Monta a faixa final com a **mesma duração do vídeo**, cada fala no tempo
   certo da legenda (se a fala italiana ficar longa demais, ele acelera um
   pouquinho para caber).
5. Você ouve, aprova e sobe a faixa no Studio.

## Instalação (uma vez só)

Pré-requisitos: Python 3.10+, ffmpeg e Tkinter (para a interface).

No BigLinux/Arch:

```bash
sudo pacman -S ffmpeg tk
```

As bibliotecas vão num ambiente virtual dentro da pasta do programa
(o BigLinux protege o Python do sistema, então `pip install --user`
dá erro de "externally managed environment"):

```bash
cd ~/dublador-italiano
python3 -m venv venv
venv/bin/pip install deep-translator edge-tts
```

## Baixar as legendas do vídeo

No computador, YouTube Studio → menu da esquerda **Legendas** → clique no
vídeo → na linha **Português (Brasil)**, **Editar** → no editor, **Opções
(três pontinhos) → Baixar legendas**.

O arquivo pode vir como `.srt`/`.vtt` (com os tempos — o ideal para a
sincronia) ou como `transcript.txt` só com o texto, sem tempos. O programa
aceita os três: sem tempos, ele distribui as frases ao longo da duração que
você informar, e a sincronia fica aproximada.

## Usar com interface (janela com botões)

```bash
cd ~/dublador-italiano
venv/bin/python dublador_gui.py
```

Abre uma janela: escolha o arquivo de legendas, informe a duração do vídeo
(ex.: `20:04`), escolha a voz e clique em **Gerar dublagem**. O andamento
aparece na própria janela. Se der erro de Tkinter, instale: `sudo pacman -S tk`.

## Usar pelo terminal

```bash
cd ~/dublador-italiano
venv/bin/python dublador.py legenda.srt --duracao 20:04
```

- `--duracao` é a duração total do vídeo (para a faixa ter o mesmo tamanho).
- Sai `dublagem-it.mp3` (a faixa) e `dublagem-it-roteiro.txt` (a tradução com
  os tempos, para conferir).
- Outra voz: `--voz it-IT-IsabellaNeural` (feminina) ou
  `--voz it-IT-DiegoNeural` (masculina).
- Outro idioma: `--idioma es` (espanhol), `--idioma en` (inglês) etc. — mas
  lembre que inglês e espanhol o próprio YouTube já dubla sozinho.

Teste rápido sem legenda (texto corrido, sem sincronia):

```bash
venv/bin/python dublador.py roteiro.txt --texto
```

## Subir a faixa no YouTube

Ouça a faixa inteira antes e só suba se aprovar. No computador:

1. YouTube Studio → menu da esquerda **Idiomas**.
2. Clique no vídeo.
3. **Adicionar idioma** → **Italiano**.
4. Ao lado de **Dublagem**, clique em **Adicionar**.
5. **Selecionar arquivo** → escolha o `dublagem-it.mp3` gerado (ele precisa
   ter praticamente a mesma duração do vídeo — o programa já monta assim).
6. **Publicar**.

O espectador italiano passa a ouvir a dublagem; o brasileiro continua
ouvindo a voz original. Se a opção de dublagem não aparecer, é porque o
áudio em vários idiomas exige acesso aos recursos avançados do YouTube —
me avisa que a gente confere.

## Observações honestas

- A voz é sintetizada, não é a voz original do vídeo — mas é clara e natural.
- Precisa de internet para traduzir e gerar a voz (serviços gratuitos).
- A sincronia segue os tempos da legenda; em trechos de fala muito rápida, a
  voz italiana pode acelerar um pouco. Ouça a faixa inteira antes de subir.
- Ouça a faixa inteira antes de subir no canal.

## Licença

GPL-3.0 — veja o arquivo [LICENSE](LICENSE).
