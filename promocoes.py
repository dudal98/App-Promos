"""Verifica promoções do dia em lojas que usam o sistema Suitable (mandarpedido.com).

Uso:
    python promocoes.py                 # lê lojas.txt e gera promocoes.html
    python promocoes.py link1 link2 ... # links passados direto

Usa só a biblioteca padrão do Python.
"""
import html
import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

PASTA = Path(__file__).parent
API = "https://{tenant}.stbl.com.br"
HEADERS = {"User-Agent": "Mozilla/5.0 (verificador-de-promocoes)", "Accept": "application/json"}


def tenant_do_link(link: str) -> str:
    link = link.split("|")[0].strip()
    host = urlparse(link if "://" in link else "https://" + link).hostname or ""
    return host.split(".")[0]


def get_json(url: str):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def desconto(de, por):
    if de and por and 0 < por < de:
        return round((1 - por / de) * 100)
    return None


PALAVRA_PROMO = re.compile(r"\bpromo", re.IGNORECASE)  # "PROMO", "Promoção", "promocional"...


def tem_promo_no_nome(*textos) -> bool:
    return any(t and PALAVRA_PROMO.search(t) for t in textos)


def verificar_loja(link: str) -> dict:
    t = tenant_do_link(link)
    base = API.format(tenant=t)
    loja = {"tenant": t, "link": link, "nome": t, "aberta": None, "promos": [], "extras": [], "erro": None}
    try:
        cfg = get_json(f"{base}/core/v2/app/store/config/?format=json&app_variant=mobile").get("data", {})
        loja["nome"] = cfg.get("name") or t
        loja["aberta"] = cfg.get("is_open")
        if cfg.get("roulette_enabled"):
            loja["extras"].append("Roleta de cupons ativa")
        if cfg.get("cashback_active"):
            loja["extras"].append("Cashback ativo")

        vistos = set()

        destaques = get_json(f"{base}/estoque/v2/app/products/highlights-list/?format=json&app_variant=mobile")
        for bloco in destaques.get("highlights") or []:
            for e in bloco.get("entries") or []:
                de, por = e.get("original_price"), e.get("current_price")
                pct = desconto(de, por)
                if e.get("type") == "promotion" or pct or tem_promo_no_nome(e.get("description")):
                    vistos.add((e.get("description") or "").strip())
                    loja["promos"].append({
                        "secao": bloco.get("title") or "Destaques",
                        "nome": e.get("description") or "",
                        "detalhe": e.get("details") or "",
                        "de": de, "por": por, "pct": pct,
                        "imagem": e.get("url_image"),
                    })

        produtos = get_json(f"{base}/estoque/v2/app/products/list/?app_variant=mobile").get("products") or []
        for p in produtos:
            chave = (p.get("name") or "").strip()
            if chave in vistos or p.get("sold_out"):
                continue
            de, por = p.get("price"), p.get("promotional_price")
            pct = desconto(de, por)
            if pct or p.get("is_promotion") or tem_promo_no_nome(p.get("name"), p.get("category_name")):
                vistos.add(chave)
                loja["promos"].append({
                    "secao": p.get("category_name") or "Cardápio",
                    "nome": p.get("name") or "",
                    "detalhe": p.get("details") or "",
                    "de": de, "por": por if pct else None, "pct": pct,
                    "imagem": p.get("url_image"),
                })
    except Exception as ex:  # rede fora, loja inexistente, API mudou...
        loja["erro"] = f"{type(ex).__name__}: {ex}"
    return loja


def brl(v):
    return "" if v in (None, 0) else f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def imprimir(lojas):
    for l in lojas:
        status = "aberta" if l["aberta"] else "fechada" if l["aberta"] is False else "?"
        print(f"\n== {l['nome']} ({status}) - {l['link']}")
        if l["erro"]:
            print(f"   ERRO: {l['erro']}")
            continue
        for x in l["extras"]:
            print(f"   + {x}")
        if not l["promos"]:
            print("   (nenhuma promoção hoje)")
        for p in l["promos"]:
            preco = f"{brl(p['de'])} -> {brl(p['por'])}" if p["por"] else brl(p["de"])
            pct = f" (-{p['pct']}%)" if p["pct"] else ""
            print(f"   - {p['nome']}: {preco}{pct}  [{p['secao']}]")


def gerar_html(lojas, destino: Path):
    hoje = datetime.now().strftime("%d/%m/%Y %H:%M")
    e = html.escape
    cards = []
    for l in sorted(lojas, key=lambda l: (bool(l["erro"]), -len(l["promos"]))):
        status = "Aberta" if l["aberta"] else "Fechada" if l["aberta"] is False else ""
        itens = ""
        if l["erro"]:
            itens = f'<p class="vazio">Erro ao consultar: {e(l["erro"])}</p>'
        elif not l["promos"]:
            itens = '<p class="vazio">Nenhuma promoção hoje.</p>'
        for p in l["promos"]:
            img = f'<img src="{e(p["imagem"])}" alt="" loading="lazy">' if p["imagem"] else '<div class="img"></div>'
            preco = (f'<s>{brl(p["de"])}</s> <b>{brl(p["por"])}</b>' if p["por"] else f'<b>{brl(p["de"])}</b>')
            selo = f'<span class="selo">-{p["pct"]}%</span>' if p["pct"] else ""
            itens += (f'<div class="item">{img}<div><div class="sec">{e(p["secao"])}</div>'
                      f'<div class="nome">{e(p["nome"])} {selo}</div><div class="det">{e(p["detalhe"])}</div>'
                      f'<div class="preco">{preco}</div></div></div>')
        extras = "".join(f'<span class="tag">{e(x)}</span>' for x in l["extras"])
        cards.append(f'<section><header><a href="{e(l["link"])}" target="_blank">{e(l["nome"])}</a>'
                     f'<span class="st {"on" if l["aberta"] else "off"}">{status}</span>{extras}</header>{itens}</section>')
    destino.write_text(f"""<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Promoções do dia</title>
<style>
body{{font-family:system-ui,sans-serif;background:#f6f3ef;color:#222;margin:0;padding:24px;max-width:860px;margin:auto}}
h1{{margin:0 0 4px}} .sub{{color:#777;margin-bottom:24px}}
section{{background:#fff;border-radius:12px;padding:16px;margin-bottom:16px;box-shadow:0 1px 3px #0001}}
header{{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px}}
header a{{font-size:1.2em;font-weight:700;color:#b33;text-decoration:none}}
.st{{font-size:.8em;padding:2px 8px;border-radius:99px}} .on{{background:#dfd;color:#262}} .off{{background:#eee;color:#777}}
.tag{{font-size:.8em;background:#fde9c8;padding:2px 8px;border-radius:99px}}
.item{{display:flex;gap:12px;padding:10px 0;border-top:1px solid #eee}}
.item img,.img{{width:88px;height:66px;object-fit:cover;border-radius:8px;background:#eee;flex:none}}
.sec{{font-size:.75em;color:#999}} .nome{{font-weight:600}} .det{{font-size:.9em;color:#666}}
.preco s{{color:#999}} .preco b{{color:#b33}} .selo{{background:#b33;color:#fff;font-size:.75em;padding:1px 6px;border-radius:6px}}
.vazio{{color:#999;margin:4px 0}}
</style><h1>Promoções do dia</h1><div class="sub">Atualizado em {hoje} · {len(lojas)} lojas</div>
{''.join(cards)}</html>""", encoding="utf-8")


def main():
    links = sys.argv[1:]
    if not links:
        arq = PASTA / "lojas.txt"
        links = [x.strip() for x in arq.read_text(encoding="utf-8").splitlines()
                 if x.strip() and not x.strip().startswith("#")]
    inicio = time.time()
    with ThreadPoolExecutor(max_workers=4) as pool:
        lojas = list(pool.map(verificar_loja, links))
    imprimir(lojas)
    destino = PASTA / "promocoes.html"
    gerar_html(lojas, destino)
    print(f"\nRelatório: {destino}  ({time.time() - inicio:.1f}s)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
