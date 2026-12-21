# Dublador de Vídeos 🎙️

Programa em Python para gerar a faixa de áudio dublada dos vídeos da Dezinha
(e dos seus), rodando no seu computador, grátis. Dubla em **5 idiomas**:
italiano, francês, alemão, espanhol e inglês.

## Como funciona

1. Você baixa o arquivo de legendas do vídeo no YouTube Studio.
2. A legenda é traduzida (veja os 3 modos abaixo).
3. O programa gera a voz de cada trecho no idioma escolhido.
4. Monta a faixa final com a **mesma duração do vídeo**, cada fala no tempo
   certo da legenda (se a fala ficar longa demais, ele acelera um pouquinho,
   no máximo 1,35x, para caber).
5. Você ouve, aprova e sobe a faixa no Studio.

## Instalação (uma vez só, no BigLinux)

O BigLinux protege o Python do sistema, então o programa usa um **ambiente
virtual** (`venv`) dentro da própria pasta — foi assim que funcionou:

```bash
sudo pacman -S ffmpeg
cd ~/dublador-de-videos
python3 -m venv venv
venv/bin/pip install deep-translator edge-tts
```

Se der erro de Tkinter ao abrir a janela: `sudo pacman -S tk`.

> Ao atualizar o programa com um zip novo, extraia **por cima** da pasta
> `~/dublador-de-videos` **sem apagar a pasta `venv`** — ela continua valendo.
> Os arquivos do programa ficam ao lado da `venv`, não dentro de outra pasta
> com o mesmo nome.

## Baixar as legendas do vídeo

No computador, YouTube Studio → menu da esquerda **Legendas** → clique no
vídeo → na linha **Português (Brasil)**, **Editar** → no editor, **Opções
(três pontinhos) → Baixar legendas**.

Formatos aceitos:

- `.sbv`, `.srt` ou `.vtt` — com os tempos (o ideal para a sincronia fina).
  No `.sbv` os tempos são usados só para sincronizar; a voz **não** fala os
  números do tempo.
- `transcript.txt` só com o texto, sem tempos — o programa distribui as
  frases ao longo da duração informada e a sincronia fica aproximada.

## Os 3 modos de tradução (campo "Tradutor" da janela)

### 1. Já traduzido — só gerar a voz (recomendado)

Você traduz a legenda antes, por exemplo no Gemini, e o programa só gera a
voz. É o modo com melhor qualidade e o mais rápido, sem limite de tradução.

Pedido pronto para colar no Gemini, junto com o arquivo de legenda inteiro
(troque o idioma quando for outro):

```text
Traduza esta legenda do português para italiano. Mantenha o formato do
arquivo exatamente igual: os tempos, a numeração e a ordem dos trechos não
mudam. Traduza somente o texto das falas, sem juntar nem dividir trechos,
sem adicionar explicações e sem usar formatação. Mantenha medidas, números
e nomes de materiais fiéis ao original.
```

Salve o resultado como arquivo de legenda (mesma extensão: `.sbv`, `.srt`
ou `.vtt`), escolha esse arquivo no programa e selecione
**"Já traduzido — só gerar a voz"** no campo Tradutor.

### 2. Ollama local (sem limite)

Traduz no seu próprio PC, usando o Ollama instalado (ele acha sozinho o
modelo disponível). Sem limite nem bloqueio; a qualidade depende do modelo
— modelos pequenos podem errar termos. MyMemory/Google só entram de reserva
se o Ollama falhar.

### 3. Internet (MyMemory/Google)

Usa os serviços gratuitos da internet: MyMemory primeiro, Google Translate
de reserva. Têm limite de uso e podem bloquear temporariamente ou deixar
trechos sem traduzir (o programa avisa no andamento quando isso acontece).

## Usar com interface (janela com botões)

```bash
cd ~/dublador-de-videos
venv/bin/python dublador_gui.py
```

Na janela:

1. **Escolher…** o arquivo de legendas (`.sbv`, `.srt`, `.vtt` ou
   `transcript.txt`).
2. Informe a **duração exata do vídeo** (ex.: `16:01`). Se deixar vazio, a
   faixa termina no fim da última legenda — e pode sair mais curta que o
   vídeo.
3. Escolha a **voz**, o **tradutor** (veja os modos acima) e o **motor de
   voz** (veja a seção abaixo).
4. Confira o **nome do MP3 de saída**: ele nasce como
   `dublagem-<nome-da-legenda>.mp3`. Se for gerar outro idioma ou outro
   vídeo com legenda de mesmo nome, renomeie a saída (ex.:
   `dublagem-margaridas-fr.mp3`) para não sobrescrever a faixa anterior.
5. Clique em **▶ Gerar dublagem** e acompanhe o andamento na janela.

Vozes disponíveis:

- 🇮🇹 Italiano — Elsa e Isabella (femininas), Diego (masculina)
- 🇫🇷 Francês — Denise (feminina), Henri (masculina)
- 🇩🇪 Alemão — Katja (feminina), Conrad (masculina)
- 🇪🇸 Espanhol — Elvira (feminina)
- 🇺🇸 Inglês — Aria (feminina)

> Inglês e espanhol o próprio YouTube já dubla sozinho a partir do
> português. O ganho maior deste programa é nos idiomas que ele não faz:
> italiano, francês e alemão.

## Os 2 motores de voz (campo "Motor de voz" da janela)

- **Microsoft (internet)** — as vozes da lista acima (Elsa etc.), geradas
  pelo serviço gratuito da Microsoft. Precisa de internet.
- **Offline — motor do PC** — usa os motores do falador do BigLinux, sem
  internet. Ele tenta nesta ordem: **Kokoro** (italiano: Sara, que já vem
  nas vozes base do pacote `biglinux-kokoro-tts` — o mesmo caminho que o
  ChatToon usa) → **Piper** (se tiver voz do idioma instalada) →
  **espeak-ng** (quebra-galho, voz robótica). No andamento aparece qual
  motor foi usado. Alemão o Kokoro não cobre; em alemão o offline cai
  para o Piper/espeak-ng. Se nenhum motor offline estiver completo, o
  programa para e explica o que falta — não gera áudio errado em silêncio
  nem troca a voz sem avisar.

Para conferir quais vozes offline o seu PC tem:

```bash
cd ~/dublador-de-videos
python3 verificar-vozes.py
```

Ele lista as vozes Kokoro instaladas e salva `vozes-no-pc.txt`. Se a Sara
não estiver instalada, baixe ela no app **TTS BigLinux**, em
**Gerenciador de Vozes**, e rode o verificador de novo.

## Usar pelo terminal

```bash
cd ~/dublador-de-videos
venv/bin/python dublador.py legenda-it.sbv --duracao 16:01 --tradutor nenhum
```

- `--tradutor nenhum` = arquivo já traduzido (ex.: pelo Gemini), só gera a voz.
- `--tradutor ollama` = traduz no Ollama local. `--tradutor internet` =
  MyMemory/Google. Sem informar, usa o Ollama com internet de reserva.
- `--idioma fr` (francês), `--idioma de` (alemão), `--idioma es`, `--idioma en`
  — padrão `it` (italiano). Combine com a voz do mesmo idioma:
  `--voz fr-FR-DeniseNeural`, `--voz de-DE-KatjaNeural` etc.
- `--duracao` é a duração total do vídeo (para a faixa ter o mesmo tamanho).
- `--motor-voz offline` gera a voz pelos motores do PC (Kokoro/Piper/
  espeak-ng), sem internet; sem informar, usa a Microsoft (internet).
- Sai `dublagem-<idioma>.mp3` (a faixa) e `dublagem-<idioma>-roteiro.txt`
  (a tradução com os tempos, para conferir antes de subir). Use `--saida`
  para dar outro nome ao MP3.

Teste rápido de voz com texto corrido, sem sincronia:

```bash
venv/bin/python dublador.py roteiro.txt --texto
```

## Subir a faixa no YouTube

Ouça a faixa inteira antes e só suba se aprovar. No computador:

1. YouTube Studio → menu da esquerda **Idiomas**.
2. Clique no vídeo.
3. **Adicionar idioma** → escolha o idioma da dublagem.
4. Cole também o título e a descrição traduzidos, para o público daquele
   idioma encontrar o vídeo.
5. Ao lado de **Dublagem**, clique em **Adicionar**.
6. **Selecionar arquivo** → escolha o MP3 gerado (ele precisa ter
   praticamente a mesma duração do vídeo — o programa já monta assim).
7. **Publicar**.

O espectador daquele idioma passa a ouvir a dublagem; o brasileiro continua
ouvindo a voz original. Se a opção de dublagem não aparecer, é porque o
áudio em vários idiomas exige acesso aos recursos avançados do YouTube —
avise que a gente confere.

## Observações honestas

- A voz é sintetizada, não é a voz da Dezinha — mas é clara e natural.
- A geração da voz pela Microsoft precisa de internet (serviço gratuito),
  mesmo nos modos "já traduzido" e Ollama. Com o motor **Offline** e a
  tradução já feita (ou pelo Ollama), a dublagem inteira roda sem internet.
- A sincronia segue os tempos da legenda; em trechos de fala muito rápida, a
  voz pode acelerar um pouco. Ouça a faixa inteira antes de subir.
- Nada sobe no canal sem você ouvir e aprovar.
