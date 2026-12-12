#!/usr/bin/env bash
# Instalador da skill NFS-e SP para o Claude Code (macOS e Linux).
#
# Pode rodar quantas vezes quiser: nunca sobrescreve config.json,
# tomadores.json, contador_rps.txt nem .env que já existam.
#
# O que faz:
#   1. acha um Python 3.12 ou mais novo;
#   2. cria o ambiente .venv na pasta e instala as dependências;
#   3. cria config.json, tomadores.json, contador_rps.txt e .env a partir dos modelos;
#   4. liga a pasta às skills pessoais do Claude Code (~/.claude/skills/nfse-sp);
#   5. roda o autoteste offline da assinatura e mostra o que ainda falta.
#
# Variáveis opcionais: CLAUDE_SKILLS_DIR (padrão ~/.claude/skills) e
# NFSE_SKILL_NOME (padrão nfse-sp).

set -euo pipefail

PASTA="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$PASTA"
NOME_SKILL="${NFSE_SKILL_NOME:-nfse-sp}"
DIR_SKILLS="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}"

echo "Pasta da skill: $PASTA"
echo

# 1. Python 3.12+ (os scripts usam f-strings que só o 3.12 aceita)
versao_ok() { "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' >/dev/null 2>&1; }

PY=""
if [ -x .venv/bin/python ] && versao_ok .venv/bin/python; then
    PY=".venv/bin/python"
else
    for c in python3.14 python3.13 python3.12 python3 \
             /opt/homebrew/bin/python3 /usr/local/bin/python3; do
        if command -v "$c" >/dev/null 2>&1 && versao_ok "$c"; then
            PY="$(command -v "$c")"
            break
        fi
    done
fi
if [ -z "$PY" ]; then
    echo "ERRO: é preciso ter Python 3.12 ou mais novo."
    echo "  macOS: brew install python@3.13  (ou o instalador de https://www.python.org/downloads/)"
    echo "  Linux: instale python3.12+ pelo gerenciador de pacotes da distribuição."
    exit 1
fi

# 2. Ambiente virtual e dependências
if [ "$PY" != ".venv/bin/python" ]; then
    if [ -d .venv ]; then
        echo "O .venv existente usa um Python antigo; recriando com $("$PY" --version)."
        rm -rf .venv
    fi
    echo "Criando o ambiente .venv com $("$PY" --version)..."
    "$PY" -m venv .venv
fi
echo "Instalando as dependências..."
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt
echo "  ok"
echo

# 3. Arquivos pessoais a partir dos modelos (nunca sobrescreve)
copia_se_faltar() {
    if [ -e "$2" ]; then
        echo "  mantido: $2 (já existia)"
    else
        cp "$1" "$2"
        echo "  criado:  $2"
    fi
}
echo "Arquivos pessoais (ficam só neste computador, fora do git):"
copia_se_faltar config.example.json config.json
copia_se_faltar tomadores.example.json tomadores.json
copia_se_faltar contador_rps.example.txt contador_rps.txt
copia_se_faltar env.example .env
chmod 600 .env
echo

# 4. Ligação com as skills pessoais do Claude Code
mkdir -p "$DIR_SKILLS"
LINK="$DIR_SKILLS/$NOME_SKILL"
if [ -L "$LINK" ]; then
    atual="$(cd "$LINK" 2>/dev/null && pwd -P || true)"
    if [ "$atual" = "$PASTA" ]; then
        echo "Skill já ligada: $LINK"
    else
        echo "AVISO: $LINK já aponta para outra pasta ($(readlink "$LINK")). Não mexi."
        echo "       Apague esse link e rode de novo, ou use NFSE_SKILL_NOME=outro-nome."
    fi
elif [ -e "$LINK" ]; then
    if [ "$(cd "$LINK" && pwd -P)" = "$PASTA" ]; then
        echo "A pasta já está dentro das skills: $LINK"
    else
        echo "AVISO: já existe uma pasta $LINK que não é esta. Não mexi."
        echo "       Use NFSE_SKILL_NOME=outro-nome para ligar com outro nome."
    fi
else
    ln -s "$PASTA" "$LINK"
    echo "Skill ligada: $LINK -> $PASTA"
fi
echo

# 5. Autoteste offline e pendências
echo "Autoteste da assinatura (offline):"
if .venv/bin/python emitir_nfse_v2.py --selftest >/dev/null 2>&1; then
    echo "  ok"
else
    echo "  FALHOU. Rode: .venv/bin/python emitir_nfse_v2.py --selftest"
    exit 1
fi
echo

pendente=0
echo "O que ainda falta:"
if grep -q '"MEUCNPJ"\|"Minhainscricao"\|"Meucodigo"' config.json; then
    echo "  - dados da empresa no config.json (o Claude preenche com você)"
    pendente=1
fi
tem_certificado=0
for f in ./*.p12 ./*.pfx ./*.P12 ./*.PFX; do
    [ -e "$f" ] && tem_certificado=1
done
if [ "$tem_certificado" -eq 0 ]; then
    echo "  - copiar o certificado A1 (.pfx ou .p12) para esta pasta"
    pendente=1
fi
# Só compara com o modelo; a senha nunca é exibida.
if grep -qx 'NFSE_CERT_PASSWORD=SUA_SENHA_AQUI_NAO_COLOQUE_NO_GITHUB' .env; then
    echo "  - escrever a senha do certificado no arquivo .env (oculto)"
    pendente=1
fi
[ "$pendente" -eq 0 ] && echo "  nada; falta só o teste na homologação da Prefeitura."
echo
echo "Se a skill não aparecer no Claude Code (/$NOME_SKILL), abra uma nova sessão."
