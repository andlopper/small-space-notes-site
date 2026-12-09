"""Validacoes editoriais deterministicas, independentes do redator."""
import re
import unicodedata
from collections import Counter
from urllib.parse import urlsplit

TITLES=[
 "BRASIL E MUNDO","POLÍTICA","ECONOMIA E INVESTIMENTOS",
 "TECNOLOGIA E INTELIGÊNCIA ARTIFICIAL","MERCADO DE TECNOLOGIA E EMPREGOS",
 "PELOTAS E REGIÃO SUL DO RS","CIÊNCIA E SAÚDE","PREVISÃO DO TEMPO EM PELOTAS",
 "ENTRETENIMENTO E CULTURA","ESPORTES","AGENDA","CURIOSIDADE"
]
def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD",s.lower()) if not unicodedata.combining(c))
def tokens(s):
    return re.findall(r"[a-z0-9]+",norm(s))
def sentences(s):
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+",s) if len(tokens(x))>=8]
def meta(s):
    return bool(re.search(r"\b(aqui (esta|estao)|como (uma? )?ia|manchetes fornecidas|roteiro fornecido|informacoes fornecidas|esta manchete (sugere|indica)|o titulo permite|esta e uma narracao|texto solicitado|em conclusao, a editorial|no texto acima|com aproximadamente \d+ palavras|como modelo de linguagem|prompt|<think>)\b",norm(s)))
def direct_url(url):
    try:
        u=urlsplit(url)
        return u.scheme=="https" and bool(u.hostname) and not any(x in u.hostname for x in ("news.google.","googleusercontent.","feedburner.","facebook.","instagram.","twitter.","t.co"))
    except ValueError:
        return False
def numeric(s):
    return set(re.findall(r"(?<!\w)\d+(?:[.,]\d+)*(?!\w)",s))
def approved_verdict(verdict):
    # Aceita só um veredito afirmativo isolado, inclusive formatação Markdown.
    # Nunca aceita a palavra APROVADO dentro de REPROVADO ou de uma justificativa.
    return bool(re.fullmatch(r"\s*(?:[-*]\s+)?(?:\*\*|__)?APROVADO(?:\*\*|__)?[.!]?\s*", verdict, re.IGNORECASE))

def paragraph_errors(summary,source=None):
    e=[]
    if meta(summary): e.append("metalinguagem da IA")
    if "http" in summary or "#" in summary or re.search(r"(?m)^\s*[-*]\s",summary): e.append("marcadores/URL no texto falado")
    if not summary.rstrip().endswith((".","!","?")): e.append("texto truncado")
    ss=[" ".join(tokens(t)) for t in sentences(summary)]
    if len(ss)!=len(set(ss)): e.append("frase duplicada")
    totals=re.search(
        r"\b(\d+) milhoes de empregos\b.{0,100}?\b(\d+) milhoes\b.{0,45}?\beliminad[oa]s\b"
        r".{0,70}?\bsaldo positivo de (\d+) milhoes\b",norm(summary),flags=re.DOTALL,
    )
    if totals:
        created,eliminated,balance=map(int,totals.groups())
        if created-eliminated!=balance:
            e.append("saldo de empregos incompatível com os números narrados")
    if source is not None:
        extra=numeric(summary)-numeric(source)
        if extra: e.append("numeros ausentes na fonte: "+",".join(sorted(extra)))
        # Detecta copia extensa, sem punir expressões jornalísticas comuns.
        a=tokens(summary); b=tokens(source)
        if len(a)>=25:
            seq={tuple(b[i:i+25]) for i in range(max(0,len(b)-24))}
            if any(tuple(a[i:i+25]) in seq for i in range(len(a)-24)):
                e.append("copia literal extensa")
    return e

def edition_errors(written,spoken):
    errors=paragraph_errors(spoken)
    wc=len(spoken.split())
    if not 600<=wc<=2650 or len(spoken)>24000: errors.append("tamanho invalido")
    if [l.strip() for l in spoken.splitlines() if l.strip() in TITLES]!=TITLES: errors.append("12 editorias faladas invalidas")
    for i,title in enumerate(TITLES,1):
        if len(re.findall(r"(?m)^"+re.escape(f"{i}. {title}")+r"\s*$",written))!=1: errors.append("editoria escrita invalida: "+title)
    links=re.findall(r"https?://\S+",written)
    if any(not direct_url(u.rstrip(".,;")) for u in links): errors.append("fontes diretas insuficientes ou agregador")
    sections=re.split(r"(?m)^\d+\. [^\n]+$\n",written)[1:]
    if len(sections)!=len(TITLES) or any(not re.search(r"(?m)^Fonte: .+https://",section) for section in sections):
        errors.append("editoria escrita sem fonte")
    spoken_parts=re.split(r"(?m)^(?:"+"|".join(map(re.escape,TITLES))+r")$\n",spoken)[1:]
    if len(spoken_parts)!=len(sections) or any(
        re.sub(r"(?m)^Fonte: .*\n?", "", section).strip()!=part.strip()
        for section,part in zip(sections,spoken_parts)
    ):
        errors.append("jornal e roteiro divergentes")
    ss=sentences(spoken)
    normed=[tokens(x) for x in ss]
    grams=Counter(tuple(t[i:i+10]) for t in normed for i in range(max(0,len(t)-9)))
    if any(v>=3 for v in grams.values()): errors.append("repeticao de trecho")
    # Próximas frases quase idênticas, mesmo com palavras alteradas.
    sets=[set(t) for t in normed]
    for i,a in enumerate(sets):
        if len(a)<12: continue
        for b in sets[:i]:
            if len(b)>=12 and len(a&b)/len(a|b)>=0.88:
                errors.append("frases quase identicas")
                return errors
    return errors

def regression():
    assert any("saldo de empregos" in error for error in paragraph_errors(
        "A estimativa é de 19 milhões de empregos. Outras 18 milhões de vagas devem ser eliminadas, resultando em saldo positivo de 89 milhões de vagas."))
    for verdict in ("APROVADO"," APROVADO. ","- APROVADO","**APROVADO**","- **APROVADO**"):
        assert approved_verdict(verdict), verdict
    for verdict in ("REPROVADO: erro", "Não APROVADO", "REPROVADO. APROVADO", "APROVADO, exceto por um erro", ""):
        assert not approved_verdict(verdict), verdict
    bad="Aqui está uma narração contínua com aproximadamente 195 palavras. "
    bad+=("O estudo também descobriu que a mulher africana tem uma proteína chamada CD4 que é 100 vezes mais expressiva. ")*5
    assert "metalinguagem da IA" in paragraph_errors(bad)
    assert "frase duplicada" in paragraph_errors(bad)
    assert any("numeros" in x for x in paragraph_errors("A eficácia foi 100 vezes maior.","O estudo avaliou a eficácia em voluntários."))
    assert not direct_url("https://news.google.com/rss/articles/abc")
    assert direct_url("https://www.pelotas.rs.gov.br/noticia/exemplo")
    assert not paragraph_errors("O município informou que a obra começará após a conclusão do processo de licitação.")
    print("REGRESSAO_QA_OK: texto de IA, repeticoes, numeros inventados e links agregadores bloqueados",flush=True)

if __name__=="__main__":
    regression()
