# Contexto del entorno

Snapshot portable del entorno Parrot + bspwm configurado en esta máquina. El
objetivo es que cualquier instalación en Parrot/Debian quede igual a esta
interfaz.

## Estado actual

- Repo de distribución: `/home/user/Downloads/Telegram Desktop/BSPWM-NEW/dist/parrot-bspwm`
- Remote: `https://github.com/4peir0n/bspmw-parrot.git` (rama `main`)
- Último commit local conocido: `67c6cdd fix: bundle bat/lsd release binaries and add bootstrap installer`
- El push requiere ejecutarse en una terminal interactiva del usuario (este
  entorno no tiene credenciales GitHub).

## Instalación

```sh
curl -fsSL https://raw.githubusercontent.com/4peir0n/bspmw-parrot/main/bootstrap.sh | bash
```

Alternativa manual:

```sh
git clone --depth=1 https://github.com/4peir0n/bspmw-parrot.git
cd bspmw-parrot
chmod +x install.sh
./install.sh
```

`bootstrap.sh` existe porque `install.sh` necesita el árbol completo del repo
(`Config/`, `opt/`, `Wallpapers/`, `assets/`, `fonts/`, `scripts/`, `zsh/`); un
`curl | bash` directo sobre `install.sh` no basta.

## Qué incluye

- **WM**: bspwm + sxhkd. Borde de ventana 2px, color dinámico según wallpaper.
- **Barras**: polybar (3 barras): workspaces izquierda, estado HTB centro,
  target centro-derecha. Esquinas redondeadas.
- **Compositor**: picom (`backend = xrender`, `vsync = false`).
- **Terminal**: kitty 0.43.1 bundle en `/opt/kitty`, opacidad 0.8.
- **Editor**: Neovim bundle en `/opt/nvim` + config NvChad en `~/.config/nvim`.
- **Shell**: zsh + powerlevel10k + autosuggestions + syntax-highlighting + sudo
  plugin + fzf bindings.
- **CLI**: `bat` v0.27.0 y `lsd` v1.2.0 desde binarios release en
  `assets/bin/` (instalados en `/usr/local/bin`).
- **Fuentes**: Iosevka Nerd Font (Regular/Bold) + Hack Nerd Font.
- **Wallpapers**: 60 fondos en `~/Desktop/Wallpapers`.
- **Herramientas extra**: `python3-pwntools` (apt) y Python 2.7.18 compilado
  desde `assets/Python-2.7.18.tgz` si falta.

No se incluye VS Code (el `.deb` superaba el límite de 100 MB por archivo de
GitHub). Instalar desde el repo oficial de Microsoft si se necesita.

## Paleta dinámica

`~/.config/polybar/wallpaper-theme.sh` extrae color dominante del wallpaper
(omite verdes/cianes 70–200°), genera `~/.config/polybar/colors.ini` y
`~/.config/polybar/palette.env`, y actualiza bordes de bspwm. `Super+W` cambia
wallpaper al azar y reaplica la paleta.

## Atajos relevantes

| Atajo | Acción |
| --- | --- |
| `Super + Return` | kitty |
| `Super + d` | rofi (`/usr/bin/rofi -show drun`) |
| `Super + w` | wallpaper aleatorio + paleta |
| `Super + Escape` | recargar sxhkd |
| `Super + Shift + r` | recargar bspwm |

## Detalles de `cat` / bat

`~/.config/bin/bat-lang.sh` selecciona tema de `bat` según `-l`:

- java -> Visual Studio Dark+
- lua -> Nord
- js/ts/rb -> Dracula
- sh/bash/zsh -> Solarized (dark)
- json/yaml/toml -> GitHub
- c/cpp/html/css -> Coldark-Dark
- rs -> TwoDark
- go -> Monokai Extended Origin
- sql/php -> Sublime Snazzy
- default -> `BAT_THEME` (`OneHalfDark`)

## Notas operativas

- El target HTB se edita en `~/.config/bin/target` (formato: `IP NOMBRE`).
- El instalador hace backup en `~/.config-backup-<timestamp>` antes de copiar.
- No hace reboot forzado ni borra configs sin backup.
- Flags útiles: `--dry-run`, `--no-packages`, `--no-wallpapers`,
  `--skip-build`, `--no-extra-tools`.
- Python 2 tarda 10-15 min en compilar; se omite si ya existe `python2`.

## Problemas conocidos / pendientes

- **Rofi**: reportado como "no funciona" en una instalación nueva; pendiente
  diagnóstico con el usuario (ver salida de `rofi -show drun` y estado de
  sxhkd/DISPLAY).
- En Debian/Parrot `bat` puede llamarse `batcat`; el paquete ya contempla el
  fallback, pero instalaciones previas al fix pueden requerir reinstalar.
- `polybar`/`picom` se instalan por apt; el build desde fuente solo ocurre si
  faltan (la lógica actual prioriza apt).
