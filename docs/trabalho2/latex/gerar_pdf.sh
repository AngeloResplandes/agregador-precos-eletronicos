#!/bin/sh
# Gera os PDFs dos entregáveis do Trabalho 2 (classe abnTeX2, normas ABNT) em docs/trabalho2/.
# Requer o Tectonic (brew install tectonic); na primeira execução ele baixa os pacotes usados.
# O preâmbulo comum fica em docs/latex/abnt_comum.tex (o mesmo do Trabalho 1).
# Uso: ./gerar_pdf.sh [arquivo.tex ...]   (sem argumentos, gera os três documentos)
set -e
cd "$(dirname "$0")"
if [ $# -eq 0 ]; then
  set -- 01_documentacao_tecnica.tex 02_relatorio_experimental.tex 03_apresentacao_demonstracao.tex
fi
for arquivo in "$@"; do
  echo "[*] $arquivo"
  tectonic -X compile "$arquivo" --outdir ..
  echo "[OK] ../${arquivo%.tex}.pdf"
done
