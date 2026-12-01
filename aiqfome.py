"""Coleta as promoções do dia dos restaurantes do aiqfome em uma cidade e salva em aiqfome.json.

O app (index.html) lê esse arquivo e mostra as promoções junto com as lojas da Suitable.
Rode uma vez por dia (veja agendar.ps1):

    python aiqfome.py                       # Santa Cruz do Sul
    python aiqfome.py --cidade 7856 --limite 10   # teste rápido com 10 restaurantes

Usa só a biblioteca padrão do Python.
"""
import argparse
import gzip
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

PASTA = Path(__file__).parent
CIDADE_SCS = 7856  # id de Santa Cruz do Sul no aiqfome (aiqfome.com/api/cities/23)
HEADERS = {"User-Agent": "Mozilla/5.0 (verificador-de-promocoes)", "Accept-Encoding": "gzip"}

# Culinária do aiqfome -> categoria usada no app. A primeira que bater, na ordem abaixo, vence.
CATEGORIAS = [
    ("Pizza", "Pizza"),
    ("Pastel", "Pastel"),
    ("Hamburger", "Hambúrguer e Xis"),
    ("Lanche", "Hambúrguer e Xis"),
    ("Japonesa", "Sushi"),
    ("Chinesa", "Oriental e Árabe"),
    ("Árabe", "Oriental e Árabe"),
    ("Açaí", "Açaí"),
    ("Sorvete", "Açaí"),
    ("Padaria", "Padaria e Doces"),
    ("Doce", "Padaria e Doces"),
    ("Salgados", "Padaria e Doces"),
    ("Marmitex", "Restaurante e Marmita"),
    ("Carnes", "Restaurante e Marmita"),
    ("Massas", "Restaurante e Marmita"),
    ("Fit e Saudável", "Restaurante e Marmita"),
    ("Porções", "Restaurante e Marmita"),
    ("Suco", "Bebidas e Conveniência"),
    ("conveniência", "Bebidas e Conveniência"),
    ("farmácia", None),  # farmácia não entra
]
PROMO_NOME = re.compile(r"\bpromo|\boferta|\bblack\s*(week|friday)|\bem dobro|\bdesconto", re.I)
DIAS = [r"segunda", r"ter[çc]a", r"quarta", r"quinta", r"sexta", r"s[áa]bado", r"domingo"]  # weekday() 0..6


PAUSA = 1.5  # segundos entre restaurantes, para não sobrecarregar o aiqfome (ele responde 429 se for rápido demais)


def baixar(url: str, tentativas=4) -> bytes:
    for i in range(tentativas):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=60) as r:
                dados = r.read()
                return gzip.decompress(dados) if r.headers.get("Content-Encoding") == "gzip" else dados
        except urllib.error.HTTPError as ex:
            if i == tentativas - 1 or ex.code not in (429, 500, 502, 503, 504):
                raise
            espera = ex.headers.get("Retry-After")
            time.sleep(int(espera) if espera and espera.isdigit() else 30 * (i + 1))
        except Exception:
            if i == tentativas - 1:
                raise
            time.sleep(5 * (i + 1))


def api_lojas(cidade: int, culinaria_id=None) -> list:
    filtro = f"filter[city_ids]={cidade}" + (f"&filter[culinary_id]={culinaria_id}" if culinaria_id else "")
    lojas, pagina = [], 1
    while True:
        url = "https://aiqfome.com/api/stores/" + quote(f"{filtro}&page={pagina}", safe="=&")
        d = json.loads(baixar(url))
        lojas += d.get("data") or []
        if not (d.get("meta") or {}).get("hasNextPage"):
            return lojas
        pagina += 1


def texto(h: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def valor(s: str):
    m = re.search(r"R\$\s*([\d.]+,\d{2})", s or "")
    return float(m.group(1).replace(".", "").replace(",", ".")) if m else None


def vale_hoje(*textos) -> bool:
    t = " ".join(x for x in textos if x)
    citados = [bool(re.search(d, t, re.I)) for d in DIAS]
    return not any(citados) or citados[datetime.now().weekday()]


def promocoes_da_pagina(pagina: str) -> list:
    """Lê o cardápio (HTML) de um restaurante e devolve os itens em promoção."""
    # Categorias que o restaurante marcou como promoção (ícone de cifrão visível no menu).
    cat_promo = set(re.findall(r'id="promocao-(\d+)"[^>]*display-inline-block', pagina))
    promos = []
    blocos = re.split(r'<li class="item-completo[^"]*" id="(\d+)">', pagina)
    for cat_id, bloco in zip(blocos[1::2], blocos[2::2]):
        m = re.search(r'categoria-title[^>]*>(.*?)</h2>', bloco, re.S)
        categoria = texto(m.group(1)) if m else ""
        itens = bloco.split('<h3 class="h3-celular')[1:]
        for it in itens:
            nome = texto(it[it.find(">") + 1: it.find("</h3>")])
            if 'opaco' in it[:200] and 'indisponível' in it[:3000].lower():
                continue
            m = re.search(r"<del[^>]*>\s*de\s*(R\$\s*[\d.,]+)\s*</del>.*?por\s*</span>\s*<a[^>]*>\s*(R\$\s*[\d.,]+)", it, re.S)
            de, por = (valor(m.group(1)), valor(m.group(2))) if m else (None, None)
            desconto = round((1 - por / de) * 100) if de and por and 0 < por < de else None
            em_promo = bool(desconto) or cat_id in cat_promo or PROMO_NOME.search(nome) or PROMO_NOME.search(categoria)
            if not em_promo or not vale_hoje(nome, categoria):
                continue
            if not desconto:  # sem de/por: mostra o primeiro preço do item
                precos = re.findall(r"R\$\s*[\d.]+,\d{2}", texto(it[:6000]))
                de, por = (valor(precos[0]) if precos else None), None
            d = re.search(r'class="[^"]*item-description[^"]*"[^>]*>(.*?)</', it, re.S)
            promos.append({
                "secao": categoria, "nome": nome, "detalhe": texto(d.group(1))[:200] if d else "",
                "de": de, "por": por if desconto else None, "pct": desconto,
            })
    # Remove repetidos (mesmo item em duas categorias).
    vistos, unicos = set(), []
    for p in promos:
        k = (p["nome"].lower(), p["de"], p["por"])
        if k not in vistos:
            vistos.add(k)
            unicos.append(p)
    return agrupar(unicos)



def horarios_da_pagina(pagina: str):
    """Horário de funcionamento da semana, na ordem domingo..sábado (como o getDay() do navegador).

    Cada dia é um texto como "11:00 - 13:30 | 18:00 - 23:30" ou "Fechado". O app usa isso para
    saber se a loja está aberta agora, já que este arquivo é gerado só uma vez por dia.
    """
    m = re.search(r'"horarios":(\[.*?\])', pagina)
    if not m:
        return None
    try:
        lista = json.loads(m.group(1))
    except ValueError:
        return None
    ordem = ["domingo", "segunda", "terca", "quarta", "quinta", "sexta", "sabado"]
    sem_acento = lambda s: s.lower().replace("ç", "c").replace("á", "a")
    por_dia = {sem_acento(h.get("dia", "")): h.get("horario") or "Fechado" for h in lista}
    return [por_dia.get(d, "Fechado") for d in ordem]


def agrupar(promos: list, maximo=3) -> list:
    """Categoria com muitos itens em promoção (ex.: todos os sabores de pizza) vira uma entrada só."""
    secoes = {}
    for p in promos:
        secoes.setdefault(p["secao"], []).append(p)
    saida = []
    for secao, itens in secoes.items():
        if len(itens) <= maximo:
            saida += itens
            continue
        pcts = [i["pct"] for i in itens if i["pct"]]
        base = min(itens, key=lambda i: (i["por"] or i["de"] or 1e9))
        nomes = ", ".join(i["nome"] for i in itens[:6]) + ("…" if len(itens) > 6 else "")
        saida.append({
            "secao": secao, "nome": f"{secao} ({len(itens)} opções)",
            "detalhe": nomes, "de": base["de"], "por": base["por"],
            "pct": max(pcts) if pcts else None, "apartir": True,
        })
    return saida


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cidade", type=int, default=CIDADE_SCS)
    ap.add_argument("--limite", type=int, default=0, help="só os N primeiros restaurantes (teste)")
    ap.add_argument("--saida", default=str(PASTA / "aiqfome.json"))
    args = ap.parse_args()
    inicio = time.time()

    lojas = api_lojas(args.cidade)
    print(f"{len(lojas)} restaurantes no aiqfome")

    # Descobre a culinária de cada loja consultando a lista filtrada por culinária.
    filtros = {f["name"]: f["id"] for f in json.loads(baixar("https://aiqfome.com/api/filters"))}
    categoria_da_loja = {}
    for nome_aiq, cat_app in CATEGORIAS:
        if nome_aiq not in filtros:
            continue
        for l in api_lojas(args.cidade, filtros[nome_aiq]):
            categoria_da_loja.setdefault(l["id"], cat_app)
    lojas = [l for l in lojas if categoria_da_loja.get(l["id"], "Outros") is not None]
    if args.limite:
        lojas = lojas[: args.limite]

    def processar(l):
        r = {
            "fonte": "aiqfome", "nome": l["name"], "link": l["link"],
            "cat": categoria_da_loja.get(l["id"], "Outros"),
            "aberta": l.get("status") == "OPEN",
            "nota": (l.get("ratings") or {}).get("average"),
            # Usados pelo app para reconhecer a mesma loja no site próprio e no aiqfome.
            "telefones": l.get("phones") or "",
            "endereco": " ".join(str((l.get("address") or {}).get(k) or "") for k in ("street_name", "number")).strip(),
            "img": (l.get("virtual_avatar") or {}).get("160"),
            "promos": [], "erro": None,
        }
        try:
            pagina = baixar(l["link"]).decode("utf-8", "replace")
            r["promos"] = promocoes_da_pagina(pagina)
            r["horarios"] = horarios_da_pagina(pagina)
        except Exception as ex:
            r["erro"] = f"{type(ex).__name__}: {ex}"[:150]
        return r

    # Um restaurante por vez, com pausa: leva ~10 min, mas evita bloqueio por excesso de acessos.
    resultado = []
    for i, l in enumerate(lojas, 1):
        resultado.append(processar(l))
        if i % 25 == 0:
            print(f"  {i}/{len(lojas)}…", flush=True)
        time.sleep(PAUSA)

    com = sum(1 for r in resultado if r["promos"])
    erros = sum(1 for r in resultado if r["erro"])
    saida = {"atualizado": datetime.now().isoformat(timespec="minutes"), "cidade": args.cidade, "lojas": resultado}
    conteudo = json.dumps(saida, ensure_ascii=False)
    Path(args.saida).write_text(conteudo, encoding="utf-8")
    # Mesma coisa em .js, que o index.html consegue carregar mesmo aberto direto do disco (file://).
    Path(args.saida).with_suffix(".js").write_text(f"window.AIQFOME = {conteudo};\n", encoding="utf-8")
    print(f"{com} de {len(resultado)} com promoção, {erros} com erro. Salvo em {args.saida} ({time.time() - inicio:.0f}s)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
