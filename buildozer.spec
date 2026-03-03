[app]
title = Carcará Telemetria
package.name = carcara
package.domain = org.carcara

source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf,json,txt
source.exclude_dirs = tests, bin, .venv, .git, .idea, __pycache__, .jbeval

version = 1.0.0
android.numeric_version = 100
# NAO pinar versao do python3: gera URL errada (/ftp/python/3.11/Python-3.11.tgz → 404)
# p4a usa internamente python3 3.11.5 com URL correta (/ftp/python/3.11.5/Python-3.11.5.tgz)
requirements = kivy==2.3.0

# ----- Tela ---------------------------------------------------------------
# Mantém a orientação landscape (dashboard horizontal)
orientation = landscape
fullscreen = 1

# ----- Android ------------------------------------------------------------
android.permissions = BLUETOOTH,BLUETOOTH_ADMIN,BLUETOOTH_CONNECT,BLUETOOTH_SCAN,INTERNET,ACCESS_FINE_LOCATION,USB_PERMISSION
android.api = 33
android.minapi = 26
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a

android.allow_backup = True

# NDK/SDK path (ajuste conforme sua instalação ou deixe em branco para Buildozer resolver)
# android.sdk_path = /path/to/android-sdk
# android.ndk_path = /path/to/android-ndk

# ----- PySerial (USB OTG para ESP32) ---------------------------------------
# Descomente e adicione 'pyserial' em requirements quando usar Serial:
# requirements = python3==3.12,kivy==2.3.1,hostpython3==3.12,pyserial

# ----- Bleak BLE -----------------------------------------------------------
# Descomente para ativar BLE nativo:
# requirements = ...,bleak

# ----- Ícone / Splash ------------------------------------------------------
# icon.filename = %(source.dir)s/data/icon.png
# presplash.filename = %(source.dir)s/data/presplash.png

[buildozer]
log_level = 2
warn_on_root = 1

# Diretório de build (pode ser /tmp para não poluir o projeto)
# build_dir = /tmp/.buildozer

# ─────────────────────────────────────────────────────────────────────────
#  COMO COMPILAR (WSL2 recomendado no Windows)
# ─────────────────────────────────────────────────────────────────────────
#
#  1. Instale o WSL2 + Ubuntu 22.04
#
#  2. No terminal WSL2, instale as dependências:
#     sudo apt update && sudo apt install -y \
#       python3-pip git zip unzip openjdk-17-jdk autoconf \
#       libtool pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev \
#       cmake libffi-dev libssl-dev
#
#  3. Instale o Buildozer:
#     pip3 install buildozer cython==0.29.37
#
#  4. Copie o projeto para o WSL2:
#     cp -r /mnt/c/Users/dudul/PycharmProjects/harpia ~/harpia
#     cd ~/harpia
#
#  5. Compile:
#     buildozer android debug
#
#  6. O APK estará em:
#     ~/harpia/bin/carcara-0.1.0-arm64-v8a-debug.apk
#
#  7. Instale no celular via ADB:
#     adb install bin/*.apk
#
# ─────────────────────────────────────────────────────────────────────────
#  ALTERNATIVA: Google Colab (sem WSL2)
# ─────────────────────────────────────────────────────────────────────────
#
#  Execute no Colab:
#     !pip install buildozer cython==0.29.37
#     !apt-get install -y python3-pip git zip \
#       unzip openjdk-17-jdk autoconf libtool pkg-config
#     !buildozer android debug 2>&1 | tail -20
#
# ─────────────────────────────────────────────────────────────────────────
