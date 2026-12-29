<div align="center">

<img src="https://i.imgur.com/BE3IFlV.png" alt="WyzCord" width="800">

<br>

# WyzCord
### O Client Mod nativo, leve e completo para o Discord Phoenix.

<br>

[![Versão](https://img.shields.io/badge/VERS%C3%83O-0.2.8-E81D62?style=for-the-badge)](https://github.com/guihzzy/WyzCord)
&nbsp;
[![Status](https://img.shields.io/badge/STATUS-BETA-F5A623?style=for-the-badge)](https://github.com/guihzzy/WyzCord)
&nbsp;
[![Plataforma](https://img.shields.io/badge/PLATAFORMA-WINDOWS-09070C?style=for-the-badge&logo=windows&logoColor=E81D62)](https://github.com/guihzzy/WyzCord)

<br>

**Personalize o Discord Phoenix com mais de 150 plugins, temas nativos, auto-update por commit e instalador próprio em Rust.**

> **Aviso (Fase BETA):** O WyzCord ainda está em fase **BETA** e em desenvolvimento ativo. Alguns recursos podem apresentar instabilidades ou parar de funcionar temporariamente após atualizações do Discord.

---

### [BAIXAR ÚLTIMA VERSÃO](https://github.com/guihzzy/WyzCord)

<sub>Instalador nativo em Rust • Suporte a Dev, Stable, Canary e PTB • Auto-update integrado</sub>

</div>

<br>

## Por que WyzCord?

O **WyzCord** foi feito para quem usa o novo **Discord Phoenix** e quer liberdade total de personalização sem perder a leveza do cliente nativo.

- **Leve e Nativo:** Injeção direta via `wyzcord.dll` e proxy local `wyzcord-proxy.exe`, sem pesar o Discord.
- **Mais de 150 Plugins:** Utilidades de chat, voz, aparência, privacidade e qualidade de vida prontas para ativar com um clique.
- **Todos os Canais:** Suporte nativo para **Discord Development**, **Discord Stable**, **Discord Canary** e **Discord PTB**.
- **Auto-Update por Commit:** Sempre que uma melhoria sobe no GitHub, o WyzCord detecta e avisa dentro do próprio Discord para atualizar com um clique.
- **Instalador em Rust:** Aplicativo desktop minimalista para instalar, baixar o Phoenix, abrir ou desinstalar de qualquer canal.

<br>

## Recursos Inclusos

### Chat & Utilidades
* **MessageLogger:** Mantém visíveis mensagens deletadas e editadas no chat.
* **PlatformIndicators:** Exibe ícones de Desktop, Mobile, Web e Console ao lado dos usuários.
* **FakeNitro:** Permite usar emojis, figurinhas e recursos extras sem precisar de assinatura.
* **QuickReply & MessageClickActions:** Atalhos rápidos e clique duplo para responder ou editar mensagens.

### Voz & Calls
* **DisableCallIdle:** Impede que o Discord desconecte ou mova você de calls silenciosas.
* **CallTimer:** Exibe o tempo decorrido na chamada atual direto no painel do usuário.
* **VoiceMessages & NotificationVolume:** Mais controle sobre áudio, mensagens de voz e volume de notificações.

### Personalização & Temas
* **QuickCSS & Temas:** Edite cores e estilos do Discord Phoenix em tempo real.
* **Visual WyzCord:** Interface própria integrada em **Configurações > WyzCord Settings** com abas de General, Plugins, Themes, Updater e Backup & Restore.
* **Backup & Restore:** Exporte e importe todas as suas configurações em um único arquivo.

<br>

## Canais Suportados

| Canal | Pasta Padrão (`%LOCALAPPDATA%`) | Status |
| :--- | :--- | :---: |
| **Discord Development** | `DiscordDevelopment\phoenix-*` | Suportado |
| **Discord Stable** | `Discord\phoenix-*` | Suportado |
| **Discord Canary** | `DiscordCanary\phoenix-*` | Suportado |
| **Discord PTB** | `DiscordPTB\phoenix-*` | Suportado |

<br>

## Como Instalar

### Opção 1: Instalador Visual em Rust (Recomendado)

1. **Clone o repositório:**
   ```powershell
   git clone https://github.com/guihzzy/WyzCord.git
   cd WyzCord
   ```
2. **Compile e abra o instalador:**
   ```powershell
   cd installer-rs
   cargo build --release
   .\target\release\wyzcord-installer.exe
   ```
3. **Escolha o canal:** Selecione **Development**, **Stable**, **Canary** ou **PTB** e clique em **Instalar**.
   - Caso o canal ainda não tenha o Phoenix baixado, clique em **Baixar Phoenix** direto no instalador.
4. **Pronto:** Clique em **Abrir Discord** e ative seus plugins em **Configurações > WyzCord Settings**.

### Opção 2: Comando Rápido no PowerShell

Abra o **PowerShell** e cole o comando abaixo:

```powershell
irm https://raw.githubusercontent.com/guihzzy/WyzCord/main/install.ps1 | iex
```

<br>

## Perguntas Frequentes

<details>
<summary><b>O WyzCord está em fase BETA? Pode dar algum problema?</b></summary>
Sim. Como o Discord Phoenix recebe atualizações frequentes, o WyzCord está em fase BETA e pode apresentar bugs ou desativar temporariamente algum hook após um update do Discord. Caso aconteça, basta atualizar pelo Updater integrado assim que sair um novo commit.
</details>

<details>
<summary><b>Como funciona o Auto-Update?</b></summary>
O WyzCord verifica automaticamente a branch <code>main</code> deste repositório. Sempre que há um novo commit, ele exibe uma notificação no Discord e libera o botão <b>Update Now</b> na aba <b>Updater</b> para baixar e reiniciar automaticamente.
</details>

<details>
<summary><b>Onde ficam salvas minhas configurações?</b></summary>
Tudo fica salvo localmente na sua máquina em <code>~/.config/wyzcord</code>. Mesmo que você desinstale pelo instalador, suas configurações continuam preservadas.
</details>

<details>
<summary><b>Posso tomar banimento no Discord?</b></summary>
Mods de cliente vão contra os Termos de Serviço (ToS) do Discord. Apesar de não haver histórico comum de banimentos apenas por mods visuais, utilize por sua conta e risco e evite abusar de recursos marcados como arriscados.
</details>

<br>

---

<div align="center">

**Repositório Oficial Mantido por [Guihzzy](https://github.com/guihzzy)**

<sub>Desenvolvido para a comunidade. Se gostou, deixe uma estrela no repositório!</sub>

</div>
