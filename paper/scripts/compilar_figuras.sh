#!/usr/bin/env bash
# Compila os gráficos de dispersão do artigo (paper/figuras/grafico_*.tex) em PDF.
#
# Os gráficos ficam fora de artigo_cg_conferencia.tex porque, juntos, somam
# cerca de 10 mil pontos e estouram a memória do pdflatex. Rode este script
# depois de regenerar os .dat com paper/scripts/dados_artigo.py.
set -euo pipefail

FIGURAS="$(cd "$(dirname "$0")/../figuras" && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

cd "$FIGURAS"
for fonte in grafico_*.tex; do
    pdflatex -interaction=nonstopmode -halt-on-error -output-directory="$TMP" "$fonte" > "$TMP/saida.txt" \
        || { tail -30 "$TMP/saida.txt"; exit 1; }
    cp "$TMP/${fonte%.tex}.pdf" .
    echo "gerado: figuras/${fonte%.tex}.pdf"
done
