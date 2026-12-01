# Promoções do dia, Santa Cruz do Sul

Página que junta as promoções do dia das lojas de Santa Cruz do Sul que vendem pelo site próprio
(sistema Suitable, `*.mandarpedido.com`) e pelo aiqfome.

## Como funciona

- **Lojas com site próprio:** consultadas na hora, pelo navegador de quem abre a página.
- **aiqfome:** o `aiqfome.py` roda todo dia às 10:30 (GitHub Actions, em
  `.github/workflows/atualizar-aiqfome.yml`) e grava `aiqfome.json` e `aiqfome.js`, que a página lê.
  O mesmo workflow publica o site no GitHub Pages (só `index.html` e os dados do aiqfome).

## Arquivos

| Arquivo | Para que serve |
|---|---|
| `index.html` | A página (app) |
| `aiqfome.py` | Coleta as promoções do aiqfome |
| `aiqfome.json` / `aiqfome.js` | Resultado da última coleta |
| `promocoes.py` + `lojas.txt` | Versão em linha de comando, só lojas com site próprio |
| `agendar.ps1` | Agenda o `aiqfome.py` no Windows (uso local) |

## Atualizar na hora

Na aba **Actions** do repositório, abra "Atualizar e publicar" e clique em **Run workflow**.
