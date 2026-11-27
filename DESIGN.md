# DESIGN.md — Sistema de gestão de filas e atendimento

Identidade visual baseada no logótipo do Instituto Técnico Comercial de Luanda (ITCL): amarelo, vermelho, preto e branco. A base de movimento e de componentes vem do projecto renovacoes-web.

## 1. Dials (escala 1 a 10)
| Dial | Valor | Porquê |
|---|---|---|
| VARIANCE | 3 | Ferramenta de trabalho: layout previsível. |
| MOTION | 7 | Vivo, mas sem atrapalhar quem atende ao longo do dia. |
| DENSITY | 7 | Informação de fila legível de relance. |

## 2. Paleta (tokens em `styles/input.css`)
Regra: o contraste decide. O acento é a cor que mais se destaca em cada tema: amarelo no escuro, preto no claro. O amarelo da marca aparece nos dois temas como sinal (quadrado do cartão, logótipo).

| Token | Escuro | Claro | Uso |
|---|---|---|---|
| `--c-marca` | `#fdf51b` | `#fdf51b` | quadrado do cartão, logótipo |
| `--c-marca-2` | `#f60201` | `#f60201` | canto do logótipo |
| `--c-bg` | `#0a0a09` | `#f5f4ee` | fundo |
| `--c-surface` | `#131311` | `#ffffff` | cartões |
| `--c-line` | `#2e2c26` | `#d8d6c9` | bordas finas |
| `--c-ink` / `--c-muted` | `#f7f5e8` / `#a9a597` | `#111108` / `#54523f` | texto |
| `--c-accent` | `#fdf51b` | `#111108` | botões, foco, item activo |
| `--c-accent-ink` | `#0a0a09` | `#fdf51b` | texto sobre o acento |
| `--c-danger` | `#ff5c4d` | `#c40000` | ausente, erro |
| `--c-warn` / `--c-caution` | `#ff7a1a` / `#ffb020` | `#a64500` / `#8a5a00` | avisos |
| `--c-ok` | `#2dd4bf` | `#0f766e` | concluído |

Contraste mínimo medido: 5,5:1 (texto normal exige 4,5:1). Não usar cores escritas à mão nas páginas: só os nomes do tema (`bg-surface`, `text-accent`, `border-line`, `bg-marca`).

A impressão da senha força preto sobre branco (bloco `@media print` no fim de `input.css`).

## 3. Geometria
Raio de 2 px, linhas finas em vez de sombras, rótulos pequenos em maiúsculas, números grandes em negrito com `tabular-nums`.

## 4. Movimento
Pergunta-guia: "isto precisa mesmo de animar?"
- Anima só `transform` e `opacity`. Easing padrão `cubic-bezier(0.22, 1, 0.36, 1)`.
- Durações: hover 120–180 ms · entradas 300–500 ms · contadores 700–900 ms.
- Nada começa em `scale(0)`. Entradas só uma vez. Sem movimento em ciclo infinito.
- `prefers-reduced-motion` desliga tudo o que não seja mudança de cor.
- Assinaturas: quadrado amarelo no canto do cartão, sublinhado do item activo, contadores a subir, brilho que segue o rato (só em portátil), transição suave entre páginas.

## 5. Terminais
- Terminal do utente: botões com pelo menos 80 px de altura, sem menu, sem login.
- Painel de chamada: texto muito grande, legível a 5 m, actualização automática.
- Estado nunca só pela cor: sempre cor mais texto.
- Foco visível com contorno de 2 px na cor do acento.
