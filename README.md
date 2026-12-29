<p align="center">
  <img src="https://i.imgur.com/BE3IFlV.png" alt="WyzCord" width="100%" />
</p>

<h1 align="center">WyzCord</h1>

<p align="center">
  <b>Client mod nativo para o Discord Phoenix — desenvolvido e customizado por Guih (<a href="https://github.com/guihzzy">guihzzy</a>).</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Discord-Phoenix-09070C?style=for-the-badge&logo=discord&logoColor=E81D62" alt="Discord Phoenix" />
  <img src="https://img.shields.io/badge/Author-guihzzy-E81D62?style=for-the-badge&logo=github&logoColor=white" alt="Author" />
  <img src="https://img.shields.io/badge/Installer-Rust-09070C?style=for-the-badge&logo=rust&logoColor=E81D62" alt="Rust Installer" />
  <img src="https://img.shields.io/badge/Auto_Update-GitHub_Commits-E81D62?style=for-the-badge" alt="Auto Update" />
</p>

---

## O que é

O **WyzCord** é um mod leve para o **Discord Phoenix** (o cliente nativo do Discord). Ele junta um proxy local (`wyzcord-proxy.exe`) com injeção nativa (`wyzcord.dll`) para liberar **150+ plugins**, temas, QuickCSS e visual próprio do Wyzinho direto no Discord.

- **150+ plugins** prontos (`PlatformIndicators` com ícones customizados, `DisableCallIdle`, `MessageLogger`, `FakeNitro`, `QuickCSS`, `SpotifyControls`, etc.)
- **4 canais do Discord suportados nativamente:** **Development**, **Stable**, **Canary** e **PTB**
- **Auto-Updater por commit:** sempre que um novo commit sobe em [`guihzzy/WyzCord`](https://github.com/guihzzy/WyzCord), o próprio WyzCord detecta e avisa dentro do Discord para atualizar com 1 clique
- **Instalador desktop em Rust** (`wyzcord-installer.exe`) preto e rosa, simples e direto

---

## Como instalar

### Opção 1 — Instalador Visual (Recomendado)

1. Baixe ou clone o repositório:
   ```powershell
   git clone https://github.com/guihzzy/WyzCord.git
   cd WyzCord
   ```
2. Compile o instalador em Rust (ou abra o `wyzcord-installer.exe` pronto em `dist\`):
   ```powershell
   cd installer-rs
   cargo build --release
   .\target\release\wyzcord-installer.exe
   ```
3. No instalador, escolha o canal desejado (**Dev**, **Stable**, **Canary** ou **PTB**) e clique em **Instalar**.
   - Se o canal escolhido ainda estiver no cliente Electron antigo, clique em **Baixar Phoenix** no próprio instalador.
4. Clique em **Abrir Discord** — pronto!

### Opção 2 — Comando rápido no PowerShell

Abra o **PowerShell** e cole:

```powershell
irm https://raw.githubusercontent.com/guihzzy/WyzCord/main/install.ps1 | iex
```

---

## Canais Suportados

| Canal | Pasta (`%LOCALAPPDATA%`) | Status |
| :--- | :--- | :---: |
| **Discord Development** | `DiscordDevelopment\phoenix-*` | Nativo |
| **Discord Stable** | `Discord\phoenix-*` | Nativo |
| **Discord Canary** | `DiscordCanary\phoenix-*` | Nativo |
| **Discord PTB** | `DiscordPTB\phoenix-*` | Nativo |

---

## Atualizações Automáticas

O WyzCord monitora automaticamente a branch `main` de [`guihzzy/WyzCord`](https://github.com/guihzzy/WyzCord):

1. Sempre que um commit novo é publicado, aparece um aviso no Discord e na aba **WyzCord Settings → Updater**.
2. Basta clicar em **Update Now** (ou **Atualizar Agora** na notificação) que ele baixa os arquivos atualizados e reinicia o Discord automaticamente.

---

## Compilar tudo do zero (Desenvolvedores)

### 1. DLL e Injetor (`wyzcord.dll` e `wyzcord-inject.exe`)

Requer MinGW-w64 (`gcc`):

```powershell
cd windows
gcc -O2 -Wall -Wextra -nostdlib -fno-stack-protector -fno-builtin -fno-tree-loop-distribute-patterns -shared "-Wl,--entry,DllMain" -o wyzcord.dll wyzcord_win.c ../preload/wyzcord_native.c native_libc.c -lws2_32 -lcrypt32 -lkernel32 -luser32
gcc -O2 -Wall -Wextra -nostdlib -fno-stack-protector -fno-builtin -fno-tree-loop-distribute-patterns "-Wl,--subsystem,windows" "-Wl,--entry,start" -o wyzcord-inject.exe inject.c -lshell32 -lkernel32 -luser32
```

### 2. Launcher e Proxy (`wyzcord.exe` e `wyzcord-proxy.exe`)

Requer Python 3.12+:

```powershell
pip install -r requirements.txt -r requirements-windows.txt
powershell -ExecutionPolicy Bypass -File windows\build.ps1
```

### 3. Instalador em Rust (`wyzcord-installer.exe`)

Requer Rust (`cargo`):

```powershell
cd installer-rs
cargo build --release
```

---

## Aviso & Créditos

Mods de cliente vão contra os Termos de Serviço do Discord — use por sua conta e risco.  
Baseado em [oncord](https://github.com/orqz/oncord), com plugins inspirados no [Vencord](https://github.com/Vendicated/Vencord), hooks de referência do [Sunbird](https://github.com/sunbird-tools/sunbird) e [phoecord](https://github.com/Nanda070/phoecord), e regras do [ClearURLs](https://github.com/ClearURLs/Rules).
