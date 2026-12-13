#!/usr/bin/env bash
set -euo pipefail

# 1. Crie e ative o ambiente virtual na pasta do projeto (controle_philips/)
python3 -m venv venv
source venv/bin/activate

# 2. Instale as dependências Python necessárias
pip install --upgrade pip
pip install -r requirements.txt

# 3. Gere o arquivo .apk final para Android (Flutter por baixo dos panos)
# O APK compilado será salvo em: build/apk/app-release.apk
flet build apk --verbose
