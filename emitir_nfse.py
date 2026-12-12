#!/usr/bin/env python3
import os
import re
import sys
import json
import argparse
import tempfile
import requests
import base64
from datetime import datetime, timedelta
from xml.dom.minidom import parseString
from decimal import Decimal, ROUND_HALF_UP
from dotenv import load_dotenv

load_dotenv(override=True)

from lxml import etree
from signxml import XMLSigner, SignatureConstructionMethod, SignatureMethod, DigestAlgorithm, CanonicalizationMethod
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.serialization import pkcs12

IS_JSON_OUT = False
def log(*args, **kwargs):
    if not IS_JSON_OUT:
        print(*args, **kwargs)

class XMLSignerSHA1(XMLSigner):
    """Subclasse para liberar uso de SHA1 exigido pela Prefeitura de SP."""
    def check_deprecated_methods(self):
        pass


def carrega_config(caminho="config.json"):
    try:
        with open(caminho, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        log(f"Erro: Arquivo {caminho} não encontrado.")
        sys.exit(1)


def carrega_dados_nota(caminho):
    try:
        with open(caminho, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        log(f"Erro: Arquivo {caminho} não encontrado.")
        sys.exit(1)


def formata_valor(valor):
    """Formata Decimal para string com 2 casas decimais sem separador de milhar."""
    return f"{Decimal(str(valor)):.2f}"


def limpa_documento(doc):
    """Remove caracteres não numéricos."""
    return re.sub(r'[^0-9]', '', str(doc))


def gerar_assinatura_rps(config, nota):
    """
    Gera o hash RSA-SHA1 da string de assinatura do RPS (Layout v1).
    A exatidão dos espaços e zeros é estritamente validada pela Prefeitura (Erro 1057).
    """
    v_servicos = int(Decimal(str(nota['valor_servicos'])) * 100)
    v_deducoes = int(Decimal(str(nota.get('valor_deducoes', 0))) * 100)
    
    # Campo 1: 8 posicoes, zeros a esquerda
    inscricao_prestador = str(config['inscricao_municipal']).zfill(8)
    # Campo 2: 5 posicoes, espacos a direita
    serie = str(config['serie_rps']).ljust(5)
    # Campo 3: 12 posicoes, zeros a esquerda
    numero = str(nota['numero_rps']).zfill(12)
    # Campo 4: 8 posicoes, AAAAMMDD
    data = str(nota['data_emissao']).replace('-', '')[:8]
    # Campo 5: 1 posicao (na v1, TributacaoRPS tem 1 caractere, nao 2!)
    tributacao = str(config['tributacao_rps']).ljust(1)
    # Campo 6: 1 posicao
    status = str(nota['status_rps'])
    # Campo 7: 1 posicao ('S' ou 'N')
    iss_retido = str(nota['iss_retido'])
    # Campo 8: 15 posicoes, zeros a esquerda
    vr_servico = str(v_servicos).zfill(15)
    # Campo 9: 15 posicoes, zeros a esquerda
    vr_deducao = str(v_deducoes).zfill(15)
    # Campo 10: 5 posicoes, zeros a esquerda
    codigo_servico = str(config['codigo_servico']).zfill(5)
    # Campo 11: 1 posicao
    ind_tomador = str(nota['indicador_tomador'])
    # Campo 12: 14 posicoes, zeros a esquerda
    doc_tomador = limpa_documento(nota.get('documento_tomador', '')).zfill(14)

    # Campo 13 (opcional): Intermediário — CNPJ/CPF zerado em 14 pos + ISS retido ('S'/'N')
    # Conforme código ACBr (ISSSaoPaulo.txt L202): LIndInter + Poem_Zeros(CNPJ, 14) + ISSRetidoInter
    # O Erro 1206 da Prefeitura confirma o formato exigido na string de assinatura.
    inter = nota.get('intermediario', {})
    cnpj_inter_raw = limpa_documento(inter.get('cnpj', ''))
    if cnpj_inter_raw:
        ind_inter = '2' if len(cnpj_inter_raw) == 14 else '1'
        doc_inter = cnpj_inter_raw.zfill(14)
        iss_inter_sig = 'S' if inter.get('iss_retido', False) else 'N'
        campo_inter = ind_inter + doc_inter + iss_inter_sig
    else:
        campo_inter = ''

    string_rps = (
        inscricao_prestador +
        serie +
        numero +
        data +
        tributacao +
        status +
        iss_retido +
        vr_servico +
        vr_deducao +
        codigo_servico +
        ind_tomador +
        doc_tomador +
        campo_inter
    )
    
    # Para debug de Erro 1057/1206: mostrar a string
    log(f"    (debug) RPS String   : '{string_rps}' (len: {len(string_rps)})")
    
    # É crucial gerar do certificado P12 recarrega-lo e assinar
    with open(config['certificado'], "rb") as f:
        p12_dados = f.read()
        
    senha_cert = os.environ.get("NFSE_CERT_PASSWORD") or config.get('senha_certificado', '')
    if not senha_cert:
        return "" # Will implicitly fail upstream or could raise, handled gracefully by emitir_nota
        
    chave_privada, _, _ = pkcs12.load_key_and_certificates(
        p12_dados, senha_cert.encode('utf-8')
    )
    
    assinatura_bytes = chave_privada.sign(
        string_rps.encode('ascii'),
        padding.PKCS1v15(),
        hashes.SHA1()
    )
    return base64.b64encode(assinatura_bytes).decode('ascii')


def processar_resposta(xml_resposta):
    """
    Parseia a resposta da Prefeitura que retorna no RetornoXML (escapado ou cdata).
    """
    try:
        root_soap = etree.fromstring(xml_resposta.encode('utf-8'))
        
        # O namespace do SOAP
        ns = {"soap": "http://schemas.xmlsoap.org/soap/envelope/",
              "nfe": "http://www.prefeitura.sp.gov.br/nfe"}
              
        # Pode estar em TesteEnvioLoteRPSResponse ou EnvioLoteRPSResponse
        retorno_node = root_soap.xpath('//nfe:RetornoXML', namespaces=ns)
        
        if not retorno_node:
            log("❌ ERRO: Elemento 'RetornoXML' não encontrado na resposta SOAP.")
            return False

        retorno_xml_str = retorno_node[0].text
        root_retorno = etree.fromstring(retorno_xml_str.encode('utf-8'))
        
        # Analisando o sucesso/erros
        sucesso_node = root_retorno.xpath('//Cabecalho/Sucesso')
        if sucesso_node:
            sucesso = sucesso_node[0].text.lower() == 'true'
            
            if sucesso:
                log("✅ Lote recebido com sucesso!")
                chaves = root_retorno.xpath('//ChaveNFeRPS')
                notas_geradas = []
                for ch in chaves:
                    # Tenta capturar a Chave oficial da NF-e (que vem se convertida com sucesso)
                    nfe = ch.xpath('.//ChaveNFe/NumeroNFe')
                    nfe_num = nfe[0].text if nfe else "N/D"
                    
                    # Tenta capturar dados extras para gerar o PDF
                    cod_ver = ch.xpath('.//ChaveNFe/CodigoVerificacao')
                    cod_ver_text = cod_ver[0].text if cod_ver else ""
                    
                    insc_prest = ch.xpath('.//ChaveNFe/InscricaoPrestador')
                    insc_text = insc_prest[0].text if insc_prest else ""
                    
                    url_pdf = ""
                    if nfe_num != "N/D" and cod_ver_text and insc_text:
                        url_pdf = f"https://nfe.prefeitura.sp.gov.br/contribuinte/notaprint.aspx?inscricao={insc_text}&nf={nfe_num}&verificacao={cod_ver_text}"

                    notas_geradas.append({
                        "numero": nfe_num,
                        "url_pdf": url_pdf
                    })
                    log(f"   => NFS-e Gerada: {nfe_num}")
                    if url_pdf:
                        log(f"   => Link PDF: {url_pdf}")
                return {"sucesso": True, "notas_geradas": notas_geradas}
            else:
                log("❌ Falha no processamento do lote:")
                erros = root_retorno.xpath('//Erro')
                lista_erros = []
                for erro in erros:
                    codigo = erro.xpath('.//Codigo')[0].text
                    desc = erro.xpath('.//Descricao')[0].text
                    lista_erros.append({"codigo": codigo, "descricao": desc})
                    log(f"   - [Erro {codigo}] {desc}")
                    
                alertas = root_retorno.xpath('//Alerta')
                lista_alertas = []
                for alerta in alertas:
                    codigo = alerta.xpath('.//Codigo')[0].text
                    desc = alerta.xpath('.//Descricao')[0].text
                    lista_alertas.append({"codigo": codigo, "descricao": desc})
                    log(f"   - [Alerta {codigo}] {desc}")
                return {"sucesso": False, "erros": lista_erros, "alertas": lista_alertas}
        else:
            log("❌ Resposta inesperada: não foi possível encontrar <Sucesso>")
            return {"sucesso": False, "erros": [{"codigo": "N/D", "descricao": "Resposta inesperada sem tag Sucesso"}]}
            
    except etree.XMLSyntaxError as e:
        log(f"❌ Erro ao parsear XML de retorno: {e}")
        return {"sucesso": False, "erros": [{"codigo": "XML", "descricao": str(e)}]}
    except Exception as e:
        log(f"❌ Ocorreu um erro ao processar a resposta: {e}")
        return {"sucesso": False, "erros": [{"codigo": "EXC", "descricao": str(e)}]}

def calcular_tipo_retencao(pis_retido, cofins_retido, csll_retido):
    """Retorna o código de TipoRetencao conforme tabela SP 2026.

    Códigos:
      0 - PIS/COFINS/CSLL Não Retidos
      3 - PIS/COFINS/CSLL Retidos
      4 - PIS/COFINS Retidos, CSLL Não Retido
      5 - PIS Retido, COFINS/CSLL Não Retidos
      6 - COFINS Retido, PIS/CSLL Não Retidos
      7 - PIS Não Retido, COFINS/CSLL Retidos
      8 - PIS/COFINS Não Retidos, CSLL Retido
      9 - COFINS Não Retido, PIS/CSLL Retidos
    """
    p, c, s = bool(pis_retido), bool(cofins_retido), bool(csll_retido)
    if not p and not c and not s:
        return 0
    if p and c and s:
        return 3
    if p and c and not s:
        return 4
    if p and not c and not s:
        return 5
    if not p and c and not s:
        return 6
    if not p and c and s:
        return 7
    if not p and not c and s:
        return 8
    if p and not c and s:
        return 9
    return 0


# ─── Transição PIS/COFINS → CBS (2027) ───
# EC 132/2023 (art. 126) e LC 214/2025: a CBS substitui o PIS e a COFINS a partir
# de 01/01/2027. A retenção na fonte (Lei 10.833/2003, art. 30) acontece no
# PAGAMENTO, não na emissão: pago a partir dessa data, só a CSLL continua retida
# (o IRRF não muda), mesmo que a nota tenha sido emitida em 2026. Já o débito
# próprio de PIS/COFINS segue a data de EMISSÃO: nota de 2026 continua com ele,
# mesmo paga em 2027; nota emitida a partir de 2027 sai com zero.
# A data pode ser sobreposta em config.pcc_2026.fim_pis_cofins.
FIM_PIS_COFINS_PADRAO = '2027-01-01'


def _ler_data(valor, campo):
    """Lê 'AAAA-MM-DD' (aceita hora depois) ou 'DD/MM/AAAA' e devolve um date."""
    texto = str(valor).strip()[:10]
    for formato in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    raise ValueError(f"{campo} inválida: {valor!r} (use AAAA-MM-DD ou DD/MM/AAAA)")


def _fmt_data(d):
    return d.strftime('%d/%m/%Y')


def _fmt_aliq(valor):
    return f"{Decimal(str(valor)).normalize():f}".replace('.', ',') + '%'


def calcular_retencoes(config, nota):
    """
    Calcula PIS/COFINS/IR/CSLL/INSS e monta a discriminação final.

    A partir de 2026 (config.pcc_2026.habilitado=true), aplica as novas regras
    da Prefeitura SP para PIS/COFINS/CSLL:
      - ValorPIS e ValorCOFINS passam a ser DÉBITOS PRÓPRIOS (sempre preenchidos)
      - ValorCSLL passa a ser a SOMA das retenções PIS+COFINS+CSLL (PCC/CRF)
      - Novo campo TipoRetencao identifica o tipo de retenção (0, 3-9)
    Quando pcc_2026.habilitado=false, mantém comportamento legado (v1).

    Transição de 2027 (ver FIM_PIS_COFINS_PADRAO): a retenção de PIS/COFINS
    segue `data_pagamento` (opcional no JSON da nota; sem ela, vale a data de
    emissão) e o débito próprio de PIS/COFINS segue `data_emissao`.

    Retorna dict com os valores que vão no XML (v_pis, v_cofins, v_inss, v_ir,
    v_csll, tipo_retencao), a discriminação final (com a linha "Retenções
    Federais" e a mensagem padrão) e os dados do rascunho (datas, regra
    aplicada, valores retidos, líquido e avisos). Compartilhada pelos Layouts 1 e 2.
    """
    # Lógica de cálculo de Retenções
    calcular = nota.get('calcular_retencoes', False)
    retencoes = config.get('retencoes_federais', {})
    limites = config.get('limites_retencao', {'irrf': 10.0, 'csrf': 10.0})
    pcc_2026 = config.get('pcc_2026', {})
    usar_pcc_2026 = pcc_2026.get('habilitado', False)

    val_servicos = Decimal(str(nota['valor_servicos']))

    # --- Datas: emissão decide o débito próprio; pagamento decide a retenção ---
    fim_pis_cofins = _ler_data(pcc_2026.get('fim_pis_cofins', FIM_PIS_COFINS_PADRAO),
                               'pcc_2026.fim_pis_cofins')
    d_emissao = _ler_data(nota.get('data_emissao') or datetime.now().strftime('%Y-%m-%d'),
                          'data_emissao')
    pagamento_informado = bool(nota.get('data_pagamento'))
    d_pagamento = (_ler_data(nota['data_pagamento'], 'data_pagamento')
                   if pagamento_informado else d_emissao)
    pis_cofins_extintos_na_emissao = d_emissao >= fim_pis_cofins
    pis_cofins_extintos_no_pagamento = d_pagamento >= fim_pis_cofins

    # --- Débitos próprios (PCC 2026) — independem de retenção ---
    debito_cfg = pcc_2026.get('debito_proprio', {})
    aliq_pis_debito = Decimal(str(debito_cfg.get('pis', retencoes.get('pis', 0))))
    aliq_cofins_debito = Decimal(str(debito_cfg.get('cofins', retencoes.get('cofins', 0))))
    v_pis_debito = (val_servicos * aliq_pis_debito / 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    v_cofins_debito = (val_servicos * aliq_cofins_debito / 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    if pis_cofins_extintos_na_emissao:
        v_pis_debito = Decimal('0.00')
        v_cofins_debito = Decimal('0.00')

    # --- Retenções (legado) — calculadas independente do PCC 2026 ---
    v_pis_retido = Decimal('0.00')
    v_cofins_retido = Decimal('0.00')
    v_inss = Decimal('0.00')
    v_ir = Decimal('0.00')
    v_csll_retido = Decimal('0.00')

    itens_retencao = []

    # REGRA FISCAL: retenção na fonte (IRRF, PIS, COFINS, CSLL, INSS) ocorre
    # quando a FONTE PAGADORA é Pessoa Jurídica. A fonte pagadora é:
    #   (a) o TOMADOR, se for PJ (indicador_tomador == 2); OU
    #   (b) o INTERMEDIÁRIO do serviço, quando houver (ex.: operadora/plataforma
    #       que paga pelo serviço e retém na fonte) — neste caso a retenção é
    #       válida mesmo sem tomador identificado (indicador 3).
    # Pessoa física (1) ou exterior (4) SEM intermediário NÃO retêm.
    # Base: Lei 10.833/2003 art. 30 (PCC) e RIR art. 714 (IRRF) — aplicáveis
    # quando quem paga é PJ.
    # Override opcional via JSON "tomador_retem" (force true/false; ex.: PJ
    # optante do Simples que não sofre retenção de PCC).
    tomador_eh_pj = nota.get('indicador_tomador') == 2
    tem_intermediario = bool(limpa_documento(nota.get('intermediario', {}).get('cnpj', '')))
    fonte_pagadora_pj = tomador_eh_pj or tem_intermediario
    tomador_retem = nota.get('tomador_retem', fonte_pagadora_pj)

    abaixo_piso_csrf = abaixo_piso_irrf = False
    if calcular and retencoes and tomador_retem:
        # PIS/COFINS só são retidos em pagamento anterior a FIM_PIS_COFINS
        if retencoes.get('pis', 0) > 0 and not pis_cofins_extintos_no_pagamento:
            v_pis_retido = (val_servicos * Decimal(str(retencoes['pis'])) / 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        if retencoes.get('cofins', 0) > 0 and not pis_cofins_extintos_no_pagamento:
            v_cofins_retido = (val_servicos * Decimal(str(retencoes['cofins'])) / 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        if retencoes.get('inss', 0) > 0:
            v_inss = (val_servicos * Decimal(str(retencoes['inss'])) / 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        if retencoes.get('ir', 0) > 0:
            v_ir = (val_servicos * Decimal(str(retencoes['ir'])) / 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        if retencoes.get('csll', 0) > 0:
            v_csll_retido = (val_servicos * Decimal(str(retencoes['csll'])) / 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        # Tratar limiares (Art. 31 Lei 10.833 e alterações, DARF mínimo IR)
        limite_csrf = Decimal(str(limites.get('csrf', 10.0)))
        limite_irrf = Decimal(str(limites.get('irrf', 10.0)))

        if v_ir <= limite_irrf:
            abaixo_piso_irrf = v_ir > 0
            v_ir = Decimal('0.00')

        # Em pagamento a partir de 2027 a soma é só a CSLL: o piso vale para ela sozinha
        soma_csrf = v_pis_retido + v_cofins_retido + v_csll_retido
        if soma_csrf <= limite_csrf:
            abaixo_piso_csrf = soma_csrf > 0
            v_pis_retido = Decimal('0.00')
            v_cofins_retido = Decimal('0.00')
            v_csll_retido = Decimal('0.00')

        # Textos para discriminação (mostra apenas o que foi RETIDO)
        if v_pis_retido > 0:
            itens_retencao.append(f"PIS {str(retencoes['pis']).replace('.', ',')}%: R$ {formata_valor(v_pis_retido)}")
        if v_cofins_retido > 0:
            itens_retencao.append(f"COFINS {str(retencoes['cofins']).replace('.', ',')}%: R$ {formata_valor(v_cofins_retido)}")
        if v_inss > 0:
            itens_retencao.append(f"INSS {str(retencoes['inss']).replace('.', ',')}%: R$ {formata_valor(v_inss)}")
        if v_ir > 0:
            itens_retencao.append(f"IRRF {str(retencoes['ir']).replace('.', ',')}%: R$ {formata_valor(v_ir)}")
        if v_csll_retido > 0:
            itens_retencao.append(f"CSLL {str(retencoes['csll']).replace('.', ',')}%: R$ {formata_valor(v_csll_retido)}")

    # --- Decisão dos valores que vão no XML ---
    if usar_pcc_2026:
        # Layout SP 2026 (regra nova):
        #   ValorPIS    = débito próprio (sempre)
        #   ValorCOFINS = débito próprio (sempre)
        #   ValorCSLL   = soma das retenções PCC (4,65% quando retido; com
        #                 pagamento a partir de 2027, só a CSLL de 1%)
        v_pis_xml = v_pis_debito
        v_cofins_xml = v_cofins_debito
        v_pcc_retido_total = v_pis_retido + v_cofins_retido + v_csll_retido
        v_csll_xml = v_pcc_retido_total
        # O campo <TipoRetencao> foi anunciado pela Prefeitura mas o webservice
        # ainda não aceita (erro 1001). Só emitir quando habilitado explicitamente.
        if pcc_2026.get('emitir_tipo_retencao', False):
            tipo_retencao = calcular_tipo_retencao(v_pis_retido, v_cofins_retido, v_csll_retido)
        else:
            tipo_retencao = None
    else:
        # Layout legado (v1): cada campo guarda só sua própria retenção
        v_pis_xml = v_pis_retido
        v_cofins_xml = v_cofins_retido
        v_csll_xml = v_csll_retido
        tipo_retencao = None  # campo não emitido

    texto_disc = str(nota.get('discriminacao', '')).strip()
    if itens_retencao and "Retenções Federais" not in texto_disc:
        texto_disc += " | Retenções Federais: " + " / ".join(itens_retencao)
    
    msg_padrao = config.get('mensagem_padrao', '').strip()
    if msg_padrao and msg_padrao not in texto_disc:
        texto_disc += f" | {msg_padrao}"
        
    texto_disc = texto_disc.strip(' |')

    # --- Dados do rascunho: regra aplicada, líquido e avisos ---
    if not calcular:
        regra = 'sem retenção (calcular_retencoes ausente ou false)'
    elif not retencoes or not tomador_retem:
        regra = 'sem retenção (a fonte pagadora não é PJ, ou tomador_retem=false)'
    elif pis_cofins_extintos_no_pagamento:
        regra = (f"pagamento a partir de {_fmt_data(fim_pis_cofins)}: "
                 f"só CSLL {_fmt_aliq(retencoes.get('csll', 0))} + IRRF {_fmt_aliq(retencoes.get('ir', 0))} "
                 f"(PIS/COFINS extintos, sem retenção)")
    else:
        aliq_pcc = sum(Decimal(str(retencoes.get(k, 0))) for k in ('pis', 'cofins', 'csll'))
        regra = (f"pagamento até {_fmt_data(fim_pis_cofins - timedelta(days=1))}: "
                 f"PIS {_fmt_aliq(retencoes.get('pis', 0))} + COFINS {_fmt_aliq(retencoes.get('cofins', 0))} "
                 f"+ CSLL {_fmt_aliq(retencoes.get('csll', 0))} (PCC {_fmt_aliq(aliq_pcc)}) "
                 f"+ IRRF {_fmt_aliq(retencoes.get('ir', 0))}")
    if abaixo_piso_csrf:
        regra += '; PIS/COFINS/CSLL abaixo do piso de R$ 10: não retidos'
    if abaixo_piso_irrf:
        regra += '; IRRF abaixo do piso de R$ 10: não retido'

    avisos = []
    if calcular and retencoes and tomador_retem and not pagamento_informado \
            and not pis_cofins_extintos_na_emissao:
        avisos.append(
            f"data_pagamento não informada: a retenção foi calculada pela data de emissão "
            f"({_fmt_data(d_emissao)}). Se o pagamento cair a partir de {_fmt_data(fim_pis_cofins)}, "
            f"informe data_pagamento (PIS/COFINS deixam de ser retidos).")
    if pis_cofins_extintos_na_emissao and not pis_cofins_extintos_no_pagamento:
        avisos.append(
            f"Nota emitida a partir de {_fmt_data(fim_pis_cofins)} com pagamento em "
            f"{_fmt_data(d_pagamento)}: PIS/COFINS próprios zerados pela data de emissão, mas "
            f"retidos pela data do pagamento. Caso de borda: confirme com o contador antes de emitir.")
    # Mesma convenção do XML: iss_retido 'S'/'N'; no intermediário, booleano
    if str(nota.get('iss_retido', 'N')).upper() == 'S' \
            or (nota.get('intermediario') or {}).get('iss_retido'):
        avisos.append('ISS retido na fonte: ele não está descontado do valor_liquido.')

    total_retido = v_pis_retido + v_cofins_retido + v_csll_retido + v_ir + v_inss

    return {
        'v_pis': v_pis_xml, 'v_cofins': v_cofins_xml, 'v_inss': v_inss,
        'v_ir': v_ir, 'v_csll': v_csll_xml, 'tipo_retencao': tipo_retencao,
        'discriminacao': texto_disc,
        # Rascunho (não vão para o XML)
        'data_emissao': d_emissao.isoformat(),
        'data_pagamento': d_pagamento.isoformat(),
        'data_pagamento_informada': pagamento_informado,
        'regra_retencao': regra,
        'retido': {'pis': v_pis_retido, 'cofins': v_cofins_retido, 'csll': v_csll_retido,
                   'ir': v_ir, 'inss': v_inss},
        'debito_proprio': {'pis': v_pis_debito, 'cofins': v_cofins_debito},
        'total_retido': total_retido,
        'valor_liquido': val_servicos - total_retido,
        'avisos': avisos,
    }


def resumo_retencoes(config, nota):
    """Resumo das retenções para o rascunho e para a saída JSON (Layouts 1 e 2).

    Mostra no log a data do pagamento e a regra aplicada; os avisos vão também
    para o stderr, que aparece mesmo com --json-out. Levanta ValueError se
    data_emissao ou data_pagamento forem inválidas.
    """
    r = calcular_retencoes(config, nota)
    resumo = {
        'data_emissao': r['data_emissao'],
        'data_pagamento': r['data_pagamento'],
        'data_pagamento_informada': r['data_pagamento_informada'],
        'regra': r['regra_retencao'],
        'valor_bruto': formata_valor(nota['valor_servicos']),
        'retido': {k: formata_valor(v) for k, v in r['retido'].items()},
        'total_retido': formata_valor(r['total_retido']),
        'valor_liquido': formata_valor(r['valor_liquido']),
        'debito_proprio': {k: formata_valor(v) for k, v in r['debito_proprio'].items()},
        'avisos': r['avisos'],
    }
    origem = 'informada' if r['data_pagamento_informada'] else 'não informada; usada a emissão'
    log(f"      Pagamento: {r['data_pagamento']} ({origem})")
    log(f"      Regra: {r['regra_retencao']}")
    log(f"      Retido: {resumo['total_retido']} | Líquido: {resumo['valor_liquido']}")
    for aviso in r['avisos']:
        print(f"AVISO: {aviso}", file=sys.stderr)
    return resumo


def construir_xml_lote(config, nota, assinatura_rps):
    """Constrói o XML `<PedidoEnvioLoteRPS>` (Layout 1). Retenções: ver calcular_retencoes()."""
    r = calcular_retencoes(config, nota)
    v_pis, v_cofins, v_inss = r['v_pis'], r['v_cofins'], r['v_inss']
    v_ir, v_csll, tipo_retencao = r['v_ir'], r['v_csll'], r['tipo_retencao']
    texto_disc = r['discriminacao']

    xml_template = f"""<PedidoEnvioLoteRPS xmlns="http://www.prefeitura.sp.gov.br/nfe" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:xsd="http://www.w3.org/2001/XMLSchema">
        <Cabecalho xmlns="" Versao="1">
            <CPFCNPJRemetente>
                <CNPJ>{config['cnpj_prestador']}</CNPJ>
            </CPFCNPJRemetente>
            <transacao>false</transacao>
            <dtInicio>{nota['data_emissao']}</dtInicio>
            <dtFim>{nota['data_emissao']}</dtFim>
            <QtdRPS>1</QtdRPS>
            <ValorTotalServicos>{formata_valor(nota['valor_servicos'])}</ValorTotalServicos>
            <ValorTotalDeducoes>{formata_valor(nota.get('valor_deducoes', 0))}</ValorTotalDeducoes>
        </Cabecalho>
        <RPS xmlns="">
            <Assinatura>{assinatura_rps}</Assinatura>
            <ChaveRPS>
                <InscricaoPrestador>{config['inscricao_municipal']}</InscricaoPrestador>
                <SerieRPS>{config['serie_rps']}</SerieRPS>
                <NumeroRPS>{nota['numero_rps']}</NumeroRPS>
            </ChaveRPS>
            <TipoRPS>RPS</TipoRPS>
            <DataEmissao>{nota['data_emissao']}</DataEmissao>
            <StatusRPS>{nota['status_rps']}</StatusRPS>
            <TributacaoRPS>{config['tributacao_rps']}</TributacaoRPS>
            <ValorServicos>{formata_valor(nota['valor_servicos'])}</ValorServicos>
            <ValorDeducoes>{formata_valor(nota.get('valor_deducoes', 0))}</ValorDeducoes>
            {f"<ValorPIS>{formata_valor(v_pis)}</ValorPIS>" if v_pis > 0 else ""}
            {f"<ValorCOFINS>{formata_valor(v_cofins)}</ValorCOFINS>" if v_cofins > 0 else ""}
            {f"<ValorINSS>{formata_valor(v_inss)}</ValorINSS>" if v_inss > 0 else ""}
            {f"<ValorIR>{formata_valor(v_ir)}</ValorIR>" if v_ir > 0 else ""}
            {f"<ValorCSLL>{formata_valor(v_csll)}</ValorCSLL>" if v_csll > 0 else ""}
            {f"<TipoRetencao>{tipo_retencao}</TipoRetencao>" if tipo_retencao is not None else ""}
            <CodigoServico>{config['codigo_servico']}</CodigoServico>
            <AliquotaServicos>{config['aliquota_servicos']}</AliquotaServicos>
            <ISSRetido>{'true' if nota['iss_retido'] == 'S' else 'false'}</ISSRetido>
            {f'''<CPFCNPJTomador>\n                <{"CNPJ" if nota["indicador_tomador"] == 2 else "CPF"}>{limpa_documento(nota.get("documento_tomador", ""))}</{"CNPJ" if nota["indicador_tomador"] == 2 else "CPF"}>\n            </CPFCNPJTomador>\n''' if nota['indicador_tomador'] != 3 else ''}            {f"<RazaoSocialTomador>{nota.get('razao_social_tomador', '')[:75]}</RazaoSocialTomador>" if nota.get('razao_social_tomador') else "<RazaoSocialTomador/>"}
            """
            
    # Adicionar endereço tomador se existir
    end = nota.get('endereco_tomador', {})
    if end:
        xml_template += f"""<EnderecoTomador>
                <TipoLogradouro></TipoLogradouro>
                <Logradouro>{end.get('logradouro', '')[:50]}</Logradouro>
                <NumeroEndereco>{end.get('numero', '')[:10]}</NumeroEndereco>
                <ComplementoEndereco>{end.get('complemento', '')[:30]}</ComplementoEndereco>
                <Bairro>{end.get('bairro', '')[:30]}</Bairro>
                <Cidade>{end.get('cidade', '')}</Cidade>
                <UF>{end.get('uf', '')}</UF>
                <CEP>{limpa_documento(end.get('cep', ''))}</CEP>
            </EnderecoTomador>
            """
            
    if nota.get('email_tomador'):
        xml_template += f"<EmailTomador>{nota['email_tomador'][:75]}</EmailTomador>\n"

    # Bloco opcional do Intermediário de Serviço
    # Conforme TiposNFe_v01.xsd (ACBr/Prefeitura SP), a ordem correta dentro do RPS é:
    # EmailTomador → CPFCNPJIntermediario → InscricaoMunicipalIntermediario →
    # ISSRetidoIntermediario → EmailIntermediario → Discriminacao → (campos de obra) → ...
    # O bloco do intermediário vem ANTES de Discriminacao.
    intermediario = nota.get('intermediario', {})
    cnpj_inter = limpa_documento(intermediario.get('cnpj', ''))
    if cnpj_inter:
        tipo_doc_inter = 'CNPJ' if len(cnpj_inter) == 14 else 'CPF'
        xml_template += (
            f"<CPFCNPJIntermediario>"
            f"<{tipo_doc_inter}>{cnpj_inter}</{tipo_doc_inter}>"
            f"</CPFCNPJIntermediario>\n"
        )
        insc_mun_inter = str(intermediario.get('inscricao_municipal', '')).strip()
        if insc_mun_inter:
            xml_template += f"<InscricaoMunicipalIntermediario>{insc_mun_inter}</InscricaoMunicipalIntermediario>\n"
        iss_inter = 'true' if intermediario.get('iss_retido', False) else 'false'
        xml_template += f"<ISSRetidoIntermediario>{iss_inter}</ISSRetidoIntermediario>\n"

    xml_template += f"<Discriminacao>{texto_disc[:2000]}</Discriminacao>\n"

    xml_template += """        </RPS>
    </PedidoEnvioLoteRPS>"""

    # Remove whitespace/tabs extra for proper C14N digest (though C14N normalizes, it's cleaner)
    return re.sub(r'>\s+<', '><', xml_template.strip())


def assinar_lote(xml_str, chave_pem, cert_pem):
    """Aplica XMLDSig ao lote inteiro."""
    root = etree.fromstring(xml_str.encode('utf-8'))
    
    signer = XMLSignerSHA1(
        method=SignatureConstructionMethod.enveloped,
        signature_algorithm=SignatureMethod.RSA_SHA1,
        digest_algorithm=DigestAlgorithm.SHA1,
        c14n_algorithm=CanonicalizationMethod.CANONICAL_XML_1_0,
    )
    
    root_assinado = signer.sign(root, key=chave_pem, cert=cert_pem)
    xml = etree.tostring(root_assinado, encoding='unicode')
    # Removed regex that stripped `ds:` because tampering with the XML AFTER signing invalidates the Reference DigestValue and SignedInfo hashes!
    return xml.replace('\n', '').replace('\r', '')


def aplicar_data_emissao(nota):
    """Salvaguarda da data de emissao (evita RPS com data desatualizada).

    data_emissao e OPCIONAL: se ausente/vazia, usa a data de HOJE (uso seguro).
    Se vier preenchida e for diferente de hoje, avisa em stderr (aparece mesmo
    com --json-out) — pode ser intencional (RPS retroativo), mas alerta contra
    reaproveitar um payload antigo, que muda competencia e vencimento do ISS.
    Compartilhada pelos Layouts 1 e 2.
    """
    _hoje = datetime.now().strftime('%Y-%m-%d')
    if not nota.get('data_emissao'):
        nota['data_emissao'] = _hoje
    elif str(nota['data_emissao'])[:10] != _hoje:
        print(f"AVISO: data_emissao do RPS = {nota['data_emissao']}, mas hoje e {_hoje}. "
              f"Confirme se a data retroativa e intencional (competencia/vencimento do ISS mudam).",
              file=sys.stderr)


def emitir_nota(config_file, dados_file, modo, dry_run=False):
    log("=" * 60)
    if dry_run:
        log(f"  NFS-e São Paulo - DRY RUN (sem envio) | Modo: {modo.upper()}")
    else:
        log(f"  NFS-e São Paulo - Emissão (Modo: {modo.upper()})")
    log("=" * 60)

    config = carrega_config(config_file)
    nota = carrega_dados_nota(dados_file)
    aplicar_data_emissao(nota)
    try:
        resumo = resumo_retencoes(config, nota)
    except ValueError as e:
        log(f"❌ {e}")
        return {"sucesso": False, "erros": [{"codigo": "DATA", "descricao": str(e)}]}

    with open(config['certificado'], "rb") as f:
        p12_dados = f.read()

    log("[1/5] Carregando certificados...")
    
    # Segurança: Lendo senha da variável de ambiente primeiro, senão do fallback no json
    senha_cert = os.environ.get("NFSE_CERT_PASSWORD") or config.get('senha_certificado', '')
    if not senha_cert:
        log("❌ Erro: Senha do certificado não encontrada (variável NFSE_CERT_PASSWORD ou config.json).")
        return {"sucesso": False, "erros": [{"codigo": "SEC", "descricao": "Senha do certificado Ausente"}]}
        
    chave_privada, certificado, _ = pkcs12.load_key_and_certificates(
        p12_dados, senha_cert.encode('utf-8')
    )
    chave_pem = chave_privada.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()
    )
    cert_pem = certificado.public_bytes(serialization.Encoding.PEM)

    log("[2/5] Gerando assinatura interna RPS...")
    assinatura_rps = gerar_assinatura_rps(config, nota)

    log("[3/5] Montando XML do lote...")
    xml_nao_assinado = construir_xml_lote(config, nota, assinatura_rps)

    log("[4/5] Assinando digitalmente (XMLDSig)...")
    xml_assinado = assinar_lote(xml_nao_assinado, chave_pem, cert_pem)

    # --- DRY RUN: imprime o XML e encerra sem enviar ---
    if dry_run:
        log("\n" + "=" * 60)
        log("  DRY RUN — XML montado e assinado (não enviado):")
        log("=" * 60)
        try:
            pretty = parseString(xml_assinado).toprettyxml(indent='  ')
            # Remove a linha do XML declaration duplicada que toprettyxml adiciona
            linhas = [l for l in pretty.splitlines() if l.strip() and not l.strip().startswith('<?xml')]
            print('\n'.join(linhas))
        except Exception:
            print(xml_assinado)
        log("\n" + "=" * 60)
        log("  DRY RUN concluído. Nenhum dado foi enviado à Prefeitura.")
        log("=" * 60)
        return {"sucesso": True, "dry_run": True, "mensagem": "XML gerado localmente, nenhuma nota emitida.",
                "retencoes": resumo}
    # ---------------------------------------------------

    # Faz escape do XML interno para ser inserido no campo `MensagemXML` (que é string)
    xml_escapado = (xml_assinado
                    .replace('&', '&amp;')
                    .replace('<', '&lt;')
                    .replace('>', '&gt;')
                    .replace('"', '&quot;'))

    log("[5/5] Enviando para prefeitura...")
    
    if modo == 'teste':
        wrapper_tag = 'TesteEnvioLoteRPSRequest'
        soap_action = '"http://www.prefeitura.sp.gov.br/nfe/ws/testeenvio"'
    else:
        # Modo produção real!
        wrapper_tag = 'EnvioLoteRPSRequest'
        soap_action = '"http://www.prefeitura.sp.gov.br/nfe/ws/envioLoteRPS"'

    envelope_soap = f"""<?xml version="1.0" encoding="utf-8"?>
<soap:Envelope xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
  <soap:Body>
    <{wrapper_tag} xmlns="http://www.prefeitura.sp.gov.br/nfe">
      <VersaoSchema>1</VersaoSchema>
      <MensagemXML>{xml_escapado}</MensagemXML>
    </{wrapper_tag}>
  </soap:Body>
</soap:Envelope>"""

    headers = {
        'Content-Type': 'text/xml; charset=utf-8',
        'SOAPAction': soap_action,
    }

    url = "https://nfews.prefeitura.sp.gov.br/lotenfe.asmx"

    with tempfile.NamedTemporaryFile(delete=False, suffix=".pem") as temp_cert:
        temp_cert.write(chave_pem + b'\n' + cert_pem)
        temp_cert_path = temp_cert.name

    try:
        response = requests.post(
            url,
            data=envelope_soap.encode('utf-8'),
            headers=headers,
            cert=temp_cert_path,
            timeout=30,
            allow_redirects=False,
        )

        with open('debug_resposta_prod.xml', 'w', encoding='utf-8') as f:
            f.write(response.text)

        if response.status_code == 200:
            resultado = processar_resposta(response.text)
            if isinstance(resultado, dict):
                resultado['retencoes'] = resumo
            return resultado
        else:
            log(f"❌ Erro de HTTP: {response.status_code}")
            log(response.text[:500])
            return {"sucesso": False, "erros": [{"codigo": str(response.status_code), "descricao": "Erro HTTP da prefeitura"}]}
            
    finally:
        if os.path.exists(temp_cert_path):
            os.remove(temp_cert_path)
            
    log("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Emissor de NFS-e SP")
    parser.add_argument("--modo", choices=['teste', 'producao'], default='teste',
                        help="Modo de operação: 'teste' (TesteEnvioLoteRPS) ou 'producao' (EnvioLoteRPS)")
    parser.add_argument("--config", default="config.json", help="Arquivo de configuracao")
    parser.add_argument("--dados", default="dados_nota.json", help="Arquivo com os dados do RPS/Nota")
    parser.add_argument("--json-out", action="store_true", help="Retorna apenas a saida JSON")
    parser.add_argument("--dry-run", action="store_true",
                        help="Monta e assina o XML localmente mas NÃO envia à Prefeitura (útil para testes)")

    args = parser.parse_args()

    if args.json_out:
        IS_JSON_OUT = True
        import warnings
        warnings.filterwarnings('ignore')

    resultado = emitir_nota(args.config, args.dados, args.modo, dry_run=args.dry_run)

    if args.json_out and resultado:
        print(json.dumps(resultado, indent=2, ensure_ascii=False))
