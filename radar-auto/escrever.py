"""Redacao local com modelo aberto ou fallback curto, baseado SOMENTE em fontes RSS."""
import json
import os
import re
import time
import urllib.request
from pathlib import Path

ROOT=Path("radar-auto/output")
DATA=json.loads((ROOT/"fontes.json").read_text(encoding="utf-8"))
TITLES=[s["titulo"] for s in DATA["secoes"]]
LOCAL_URL="http://127.0.0.1:8080/v1/chat/completions"

def words(s):
    return len(s.split())

def model(system,user,max_tokens=800):
    payload={"model":"qwen","messages":[{"role":"system","content":system},{"role":"user","content":user}],
             "temperature":0.22,"max_tokens":max_tokens,"stream":False}
    req=urllib.request.Request(LOCAL_URL,data=json.dumps(payload).encode("utf-8"),
         headers={"Content-Type":"application/json"},method="POST")
    with urllib.request.urlopen(req,timeout=360) as res:
        data=json.loads(res.read())
    text=data["choices"][0]["message"]["content"]
    text=re.sub(r"<think>.*?</think>","",text,flags=re.S).strip()
    text=re.sub(r"(?m)^\s*(?:#{1,5}\s*)?(?:[1-9]|1[0-2])[\.\):]\s*[A-ZÀ-Ü\s]{5,80}\s*$","",text)
    text=re.sub(r"\[(?:fonte|source)\s*\d+\]","",text,flags=re.I)
    return text.strip()

def fallback(heading,news):
    # Apenas titulo e identificacao da fonte; nunca inventa o conteudo da reportagem.
    intro=f"Na editoria de {heading.lower()}, estas são as notícias verificáveis mais recentes encontradas nos serviços de notícias. "
    if not news:
        return "Não há atualização recente suficientemente confirmada para esta editoria; não seria correto inventar um acontecimento."
    result=[]
    for a in news:
        result.append(f"{a['veiculo']} publicou a notícia intitulada: {a['titulo']}. A informação foi publicada em {a['publicado'][:10]}. "
                      "O título permite identificar o assunto, mas não autoriza concluir detalhes que não aparecem no material coletado. "
                      "Quem desejar acompanhar todos os dados pode consultar a reportagem original na referência da versão escrita.")
    return intro+" ".join(result)

def forecast(rows):
    if not rows:
        return "A previsão detalhada de Pelotas não está disponível nesta consulta. Consulte os avisos oficiais da Defesa Civil e as atualizações meteorológicas locais."
    parts=[]
    for i,r in enumerate(rows):
        dia="Hoje" if i==0 else "Amanhã"
        parts.append(f"{dia}, {r['data']}, Pelotas tem previsão de mínima de {r['min']} graus e máxima de {r['max']} graus, "
                     f"com {r['ceu']} e probabilidade máxima de precipitação de {r['chuva']} por cento.")
    return " ".join(parts)+" Temperaturas e probabilidades são estimativas meteorológicas que podem mudar; avisos oficiais de temporal têm prioridade."

SYSTEM=(
 "Você escreve para um jornal diário em PORTUGUÊS BRASILEIRO. "
 "Nunca invente nomes, placares, datas, números, declarações, leis, resultados ou horários. "
 "Use estritamente a lista de MANCHETES fornecidas e datas; não finge ter lido reportagem integral. "
 "Apresente fatos como atribuição ao veículo: 'Segundo a manchete publicada por ...'. "
 "Diferencie fato confirmado no título de hipótese/impacto possível, usando condicional quando for análise. "
 "Não cite endereços eletrônicos, não escreva marcadores, não introduza URLs ou novos acontecimentos. "
 "Estilo jornalístico claro e acessível, com contexto educativo sucinto, sem floreios e sem frases repetidas."
)

def make_section(sec):
    heading=sec["titulo"]
    articles=sec["noticias"]
    target=sec["meta_palavras"]
    if heading=="PREVISÃO DO TEMPO EM PELOTAS":
        return forecast(DATA.get("previsao",[]))
    if not articles:
        return fallback(heading,[])
    titles="\n".join(f"- {a['titulo']} | Veículo: {a['veiculo']} | Publicado: {a['publicado']}"
                     for a in articles)
    prompt=(f"Editor ia: {heading}. Produza aproximadamente {target} PALAVRAS de narração contínua. "
        f"Use APENAS estas {len(articles)} manchetes verificadas:\n{titles}\n\n"
        "Crie um parágrafo por manchete, na mesma ordem, sem título de seção. "
        "Explique o contexto geral como análise e evite repetir o texto dos títulos muitas vezes. "
        "NÃO acrescente dados específicos que não constem nas manchetes; se a manchete for vaga, "
        "diga que são informações preliminares e não crie fatos. Para política, neutralidade. "
        "Para jogos de futebol, não invente placares ou partidas futuras."
    )
    try:
        result=model(SYSTEM,prompt, max_tokens=950)
    except Exception as exc:
        print("LLM_FALHA",heading,type(exc).__name__,str(exc)[:200],flush=True)
        return fallback(heading,articles)
    if words(result)<max(60,target*.60):
        print("LLM_CURTO",heading,words(result),"META",target,flush=True)
        try:
            more=model(SYSTEM,prompt+"\nEscreva de 180 a 250 palavras com base estritamente nas manchetes, não mencione falta de fontes a cada frase.",950)
            if words(more)>words(result):
                result=more
        except Exception as e:
            print("LLM_RETRY_FALHA",heading,str(e)[:90],flush=True)
    return result

def main():
    spoken_sections={}
    for sec in DATA["secoes"]:
        section_text=make_section(sec)
        spoken_sections[sec["titulo"]]=section_text
        print("GERADO",sec["titulo"],words(section_text),"PALAVRAS",flush=True)
    spoken="\n\n".join(h+"\n"+spoken_sections[h] for h in TITLES)
    count=words(spoken)
    length=len(spoken)
    print("TOTAL_FALADO",count,"PALAVRAS",length,"CARACTERES",flush=True)
    # Se estiver curto e houver modelo funcionando, realizar uma expansao construtiva
    if count<2100 or length<14000:
        for sec in sorted(DATA["secoes"],key=lambda s:words(spoken_sections[s["titulo"]])):
            heading=sec["titulo"]
            if heading=="PREVISÃO DO TEMPO EM PELOTAS" or not sec["noticias"]:
                continue
            headlines="; ".join(a["titulo"] for a in sec["noticias"])
            try:
                improved=model(SYSTEM,
                    f"Reescreva a editoria {heading} com PELO MENOS {max(200,sec['meta_palavras'])} palavras, "
                    "em português brasileiro com análise moderada e SEM fatos novos além dos títulos. "
                    f"Títulos: {headlines}. Texto atual: {spoken_sections[heading]}\n"
                    "Faça o texto inteiro, sem título, sem lista, sem URLs. "
                    "Não invente números nem detalhes.",max_tokens=1100)
                if words(improved)>words(spoken_sections[heading]):
                    spoken_sections[heading]=improved
            except Exception as e:
                print("EXPANSAO_INDISPONIVEL",heading,str(e)[:120],flush=True)
            spoken="\n\n".join(h+"\n"+spoken_sections[h] for h in TITLES)
            if words(spoken)>=2130 and len(spoken)>=14300:
                break
    spoken="\n\n".join(h+"\n"+spoken_sections[h] for h in TITLES)
    count=words(spoken)
    length=len(spoken)
    # Não sacrificar entrega: publica fallback curto e flag explícita em vez de sumir.
    full=(2100<=count<=3000 and 14000<=length<=24000)
    if length>24000:
        print("EDICAO_LONGA_DEMAIS",length,flush=True)
        # Nao publicar um texto cuja duracao nao foi testada.
        raise RuntimeError("Edicao longa demais; necessita reescrita")
    if count<350:
        raise RuntimeError("Resumo insuficiente: nao publicar arquivo vazio")
    edition=DATA["dia"]
    header=f"RADAR DIÁRIO — {edition}\nEdição automática com fontes RSS verificadas e previsão de Pelotas.\n\n"
    written=header
    for i,sec in enumerate(DATA["secoes"],1):
        heading=sec["titulo"]
        written+=f"{i}. {heading}\n\n{spoken_sections[heading]}\n\n"
        for a in sec["noticias"]:
            written+=f"Fonte: {a['veiculo']} — {a['url']}\n"
        if heading=="PREVISÃO DO TEMPO EM PELOTAS":
            written+="Fonte: https://open-meteo.com/\n"
        written+="\n"
    written+="ROTEIRO_AUDIO_INICIO\n"+spoken+"\nROTEIRO_AUDIO_FIM\n"
    (ROOT/f"Jornal_{edition}.txt").write_text(written,encoding="utf-8")
    Path("radar-audio/roteiro-atual.txt").write_text(
        f"DATA_DA_EDICAO={edition}\n"+spoken+"\n",encoding="utf-8")
    meta={"date":edition,"title":"Radar Diário","narration_words":count,"narration_characters":length,
          "complete":full,"article_count":sum(len(s["noticias"]) for s in DATA["secoes"]),
          "notes":[] if full else ["Edição reduzida: modelo local não alcançou tamanho editorial completo"]}
    (ROOT/"metadata.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("JORNAL_PRONTO",edition,"COMPLETO",full,"PALAVRAS",count,"FONTES",meta["article_count"],flush=True)

if __name__=="__main__":
    main()
