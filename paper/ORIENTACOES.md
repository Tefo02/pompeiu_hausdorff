# Orientações aos Autores (Template da Disciplina)

Orientações extraídas de `artigo_cg_conferencia.tex` e `README_TEMPLATE.txt` (Disciplina: Computação Gráfica — IFNMG, Campus Montes Claros — 2026/2, Prof. Wagner Ferreira de Barros).

## Regras Gerais de Formato e Entrega
- **Extensão exigida:** 8 a 12 páginas, incluindo referências.
- **Diagramação:** duas colunas, corpo em 9 pt, espaçamentos compactos inspirados em conferências de Computação Gráfica (SIGGRAPH / SIGGRAPH Asia / Eurographics).
- **Nota sobre submissão externa:** este modelo é o oficial da disciplina; em eventual submissão a um evento específico, migrar o conteúdo para o template oficial da chamada.
- **Caixas de orientação no `.tex`:** manter `\mostrarorientacoesfalse` antes da entrega final e remover todas as ocorrências de `\pendente{...}`.

## Orientações por Seção

### 1. Introdução
Contextualize o problema de Computação Gráfica, explique sua relevância, apresente o trabalho de referência e conduza o leitor até a questão específica investigada. A introdução deve terminar com a questão/hipótese e as contribuições do artigo.

### 2. Trabalho de Referência e Trabalhos Relacionados
Apresente o artigo-base com precisão suficiente para que o leitor entenda a técnica que será modificada. Discuta apenas a literatura necessária para posicionar a proposta. Verifique trabalhos posteriores antes de afirmar novidade.

### 3. Proposta
Descreva exatamente o que foi alterado, acrescentado ou investigado. Diferencie o método original da contribuição da equipe. Use diagramas, pseudocódigo ou equações quando melhorarem a reprodutibilidade.

### 4. Implementação
Informe apenas os detalhes necessários para compreender e reproduzir o trabalho: linguagem, bibliotecas, versão da baseline, alterações relevantes, hardware e parâmetros. O manual completo de instalação deve ficar no README do GitHub.

### 5. Metodologia Experimental
Explique como a hipótese será testada. Identifique baseline, dados/cenas, parâmetros, métricas, quantidade de execuções, sementes e regras de comparação. Baseline e proposta devem ser avaliadas sob condições equivalentes.

### 6. Resultados
Apresente resultados quantitativos e visuais. Toda tabela e figura deve ser citada no texto e responder a uma questão experimental. Evite imagens meramente decorativas.
