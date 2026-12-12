---
name: nfse-sp
description: Emite, cancela e consulta NFS-e (nota fiscal de serviço eletrônica) da Prefeitura de São Paulo pelo webservice oficial, com o certificado digital A1 da empresa. Calcula ISS, retenções federais (IRRF e PIS/COFINS/CSLL, inclusive a virada de 2027) e IBS/CBS da Reforma Tributária (Layout 2). Use quando o usuário pedir para emitir, cancelar ou consultar nota fiscal de serviço em São Paulo, gerar o extrato das notas do mês para o contador, cadastrar um tomador, ou instalar e configurar esta skill.
---

# NFS-e São Paulo — emissão, cancelamento e consulta

Esta skill permite ao agente **emitir, cancelar e consultar** Notas Fiscais de Serviço eletrônicas (NFS-e) da Prefeitura de São Paulo, conversando com o usuário em português.

> **Pasta da skill** = a pasta onde está este `SKILL.md` (o Claude Code a mostra como "Base directory for this skill"). Código, configuração, certificado e `.env` ficam todos nela.
> **Rode todo comando de dentro dela**: `cd "<pasta da skill>" && .venv/bin/python <script> ...`. Os scripts leem `config.json`, o certificado e o `.env` pelo caminho relativo. No Windows, o Python é `.venv\Scripts\python.exe`.

> ## 🗂️ DOIS LAYOUTS COEXISTEM — pergunte ao usuário qual usar
>
> | Layout | Script | Quando | Status |
> |---|---|---|---|
> | **Layout 1** (só ISS + PCC) | `emitir_nfse.py` | Válido em 2026; não destaca IBS/CBS | ✅ Validado |
> | **Layout 2** (com IBSCBS) | `emitir_nfse_v2.py` | Válido em 2026 (IBS/CBS informativos); **obrigatório em 2027** | ✅ Validado |
>
> Em **2026 os dois são válidos** (posição oficial da Prefeitura) e o destaque de IBS/CBS é **facultativo** — a LC 214/2025 dispensa o *recolhimento* este ano. **A decisão de qual layout usar é tomada no "PASSO ZERO" da Seção 1** (que manda perguntar ao usuário quando não houver preferência). A partir de **2027 o Layout 2 é obrigatório**.

---

## 🔒 Regras inegociáveis

1. **Nunca leia, exiba nem registre o `.env` ou a senha do certificado.** O script carrega a senha sozinho. Também não abra o certificado (`.p12`/`.pfx`) por conta própria; a única exceção é o comando de validade da Seção 6, que imprime só a data.
2. **Nota real só com aprovação explícita.** Mostre o rascunho (Seção 1, passo 3) e espere o "pode emitir". Cancelamento também: confirme antes.
3. **Teste e `--dry-run` não mexem no contador.** O `contador_rps.txt` só sobe depois de uma emissão em produção com `"sucesso": true`.
4. **Dados pessoais ficam fora do git.** `config.json`, `tomadores.json`, `contador_rps.txt`, `.env`, o certificado e os PDFs estão no `.gitignore`. Nunca os force num commit nem os publique.
5. **Não envie e-mail nem mensagem em nome do usuário** sem ele pedir. Entregue o link do PDF no chat.
6. **Dúvida fiscal é do contador do usuário.** Enquadramento, regime tributário, códigos IBS/CBS ou retenção fora do padrão: explique o que a skill faria e recomende confirmar com o contador antes da nota real.

---

## 📁 Arquivos
| Arquivo | Função |
|---|---|
| `emitir_nfse.py` | **Emissor do Layout 1** (PCC 2026) — monta o XML SOAP, assina e envia. Também contém o cálculo de retenções usado pelos dois layouts |
| `emitir_nfse_v2.py` | **Emissor do Layout 2** (IBSCBS) — tem `--selftest` e validação local contra o XSD |
| `cancelar_nfse.py` | Cancelamento de notas |
| `baixar_notas.py` | Extrato das notas de um período (consulta paginada), para o contador |
| `instalar.sh` | Instalador (macOS/Linux): `.venv`, dependências, arquivos pessoais a partir dos modelos e ligação em `~/.claude/skills` |
| `config.json` | Dados da empresa, alíquotas, bloco `pcc_2026` (retenções) e bloco `ibscbs` (Layout 2). Modelo: `config.example.json` |
| `tomadores.json` | Cadastro de clientes recorrentes. Modelo: `tomadores.example.json` |
| `contador_rps.txt` | **Próximo** número de RPS a usar. Modelo: `contador_rps.example.txt` |
| certificado `.pfx`/`.p12` | Certificado A1 da empresa; o nome do arquivo está em `config.json` → `certificado` (**JAMAIS EXPOR**) |
| `.env` | Arquivo oculto com `NFSE_CERT_PASSWORD=<senha>`. Modelo: `env.example` |
| `SP_PCC_2026.md` | Documentação do Layout 1 / sistemática PCC |
| `MIGRATION_RTC_2026.md`, `RTC_2026_README.md` | Documentação do Layout 2 / IBSCBS |
| `schemas_oficiais_sp/` | XSDs oficiais v02 (validação local) + **Anexo VIII** (tabela de códigos NBS/cIndOp/cClassTrib) |
| `fontes_oficiais_prefeitura/` | Manual do WebService v3.3 e XSDs oficiais arquivados |

---

## 🗓️ Contexto Tributário 2026 (LEIA ANTES DE EMITIR)

A partir de 2026 há **duas frentes de mudança** em paralelo. Conheça ambas para responder ao usuário e calcular os valores certos.

> A skill foi validada em produção numa **sociedade médica do Lucro Presumido** (ISS por guia, sem retenção de ISS). Para **Lucro Real**, ajuste `pcc_2026.debito_proprio` (PIS 1,65% / COFINS 7,6%). Para **Simples Nacional** o cálculo de débito próprio e retenção **não foi validado**: avise o usuário e peça que confirme com o contador antes da primeira nota real.

### Frente 1 — Layout 1 com a sistemática PCC ✅ em vigor

Mudança da Prefeitura SP no significado dos campos de tributos federais, vigente desde **01/01/2026** (validada na homologação: `"sucesso": true`). Já implementada no `emitir_nfse.py`:

| Campo XML | Antes (até 2025) | Agora (2026+) |
|---|---|---|
| `<ValorPIS>` | Valor retido (só se houvesse retenção) | **Débito próprio** — sempre preenchido (Lucro Presumido: 0,65%) |
| `<ValorCOFINS>` | Valor retido | **Débito próprio** — sempre preenchido (3%) |
| `<ValorCSLL>` | Retenção de CSLL apenas (1%) | **Soma das retenções PCC** (PIS+COFINS+CSLL = 4,65%), quando há retenção |
| `<ValorIR>` | IRRF retido (1,5%) | Inalterado |
| `<TipoRetencao>` | Não existia | Anunciado, mas o webservice **ainda não aceita** — desligado pela flag `pcc_2026.emitir_tipo_retencao=false` |

**Conceitos que você deve saber explicar:**
- **Débito próprio** = imposto que o prestador apura e paga por conta própria (DARF mensal). Independe de quem é o tomador.
- **Retenção** = imposto que a fonte pagadora desconta e recolhe em nome do prestador (vira crédito antecipado dele).
- A retenção PCC (4,65%) feita por operadoras/clientes PJ **quita** o PIS/COFINS próprios do mês; a CSLL pode deixar diferença trimestral.

### Virada de 2027 — PIS/COFINS extintos ✅ implementado

Em **01/01/2027** a CBS substitui o PIS e a COFINS (EC 132/2023 + LC 214/2025). A retenção na fonte acontece no **pagamento**, não na emissão. Por isso o script usa duas datas:

| O que | Decide pela data de | Até 31/12/2026 | A partir de 01/01/2027 |
|---|---|---|---|
| Retenção (`<ValorCSLL>` + linha "Retenções Federais") | **pagamento** (`data_pagamento`) | PIS 0,65% + COFINS 3% + CSLL 1% = 4,65% | **só CSLL 1%** |
| Débito próprio (`<ValorPIS>`/`<ValorCOFINS>`) | **emissão** (`data_emissao`) | 0,65% / 3% | **zero** |
| IRRF (`<ValorIR>`) | — | 1,5% | 1,5% (não muda) |

- `data_pagamento` é **opcional** no JSON da nota. Sem ela, o script usa a data de emissão e avisa no stderr enquanto a emissão for anterior a 2027.
- Nota emitida em dezembro de 2026 e paga em 2027: continua com o débito próprio, mas a retenção cai para só CSLL (ex.: R$ 10.000 → CSLL R$ 100 + IRRF R$ 150; líquido R$ 9.750).
- Com só a CSLL, o piso de R$ 10 vale para ela sozinha: pagamento até R$ 1.000 sai sem retenção de CSLL.
- Nota emitida a partir de 2027 com pagamento em 2026 (ex.: demonstrativo de dezembro faturado em janeiro) é **caso de borda**: o script avisa; confirme com o contador antes de emitir.
- A data da virada pode ser sobreposta em `config.json` → `pcc_2026.fim_pis_cofins` (padrão `2027-01-01`).
- Nota já emitida com a retenção errada: **não** cancele nem substitua sem consultar o contador.

### Frente 2 — Layout 2 (IBSCBS / Reforma Federal) ✅ implementado

Reforma Tributária do Consumo (EC 132/2023 + LC 214/2025): cria **CBS** (substitui PIS/COFINS) e **IBS** (substitui ISS/ICMS), no grupo XML `<IBSCBS>`. Emissor: `emitir_nfse_v2.py` (Seção 7).

- Validado contra o XSD oficial e a homologação SP (`"sucesso": true`), no mesmo endpoint, com `VersaoSchema=2`.
- Em 2026 os valores de IBS/CBS são informativos e **não há recolhimento** (LC 214) — por isso o Layout 1 segue plenamente válido.
- A Prefeitura calcula o IBS/CBS a partir do `cClassTrib`; o script não envia alíquotas (`aliquota_*_2026` no config é só referência).
- **Cronograma:** 2026 ano-teste → 2027 CBS valendo e PIS/COFINS extintos → 2029-2032 transição ISS→IBS → 2033 IBS pleno.

### Resumo prático (situação → ação)

| Situação | Ação |
|---|---|
| Primeiro uso, `config.json` ausente ou com placeholders | **Seção 0** (assistente de configuração) antes de qualquer nota |
| Pedido de emissão | Resolva o **PASSO ZERO** (Seção 1): qual layout. Em 2026, pergunte se não houver preferência |
| Usuário pergunta sobre IBSCBS / Reforma | Implementado e pronto; em 2026 sem recolhimento (LC 214); obrigatório em 2027 |
| "Por que `ValorPIS` aparece sem retenção?" | É o **débito próprio**, em vigor desde 2026 |
| "Por que `ValorCSLL` está maior?" | Agora é a **soma PCC** (4,65%), não só CSLL (1%) |
| Pagamento a partir de 01/01/2027 (inclusive nota de dezembro/2026) | Informe `"data_pagamento"`: a retenção cai para só CSLL 1% (+ IRRF). Ver "Virada de 2027" |
| Montar o payload de uma nota | **Sempre** `calcular_retencoes: true`; **nunca** escreva retenção na `discriminacao` (Seção 2) |
| Nota para **PF sem intermediário** | Sem retenção — só débito próprio. O script zera IRRF/PCC; o esboço não mostra retenção |
| Nota **sem tomador, com intermediário** (operadora) | **Tem retenção** — o intermediário é a fonte pagadora PJ. Preencha o bloco `intermediario` (Seção 2, Modelo B) |
| PJ que não retém (ex.: Simples) | Adicione `"tomador_retem": false` no JSON |
| Erro 1001 citando `<TipoRetencao>` | Confirme que `emitir_tipo_retencao` está `false` no config |
| Usuário não sabe o NBS/cIndOp/cClassTrib | Consulte o Anexo VIII (Seção 7) |
| "Atualize a skill" | `cd "<pasta da skill>" && git pull` (os dados pessoais estão fora do git e não são tocados) |

---

## 0. Assistente de configuração (primeiro uso)

Faça um check-up silencioso sempre que o usuário pedir uma ação financeira pela primeira vez na sessão (ou se notar algo faltando). Inicie este assistente se **qualquer** item abaixo acontecer:
- não existe `.venv/` na pasta da skill;
- não existe `config.json`;
- o `config.json` tem placeholders (`"MEUCNPJ"`, `"Minhainscricao"`, `"Meucodigo"`, `"MEUCertificado.p12"`) ou `aliquota_servicos` = `0.0`.

Diga que é a primeira vez e conduza, **uma pergunta por vez**:

0. **Instalação (obrigatório):** no macOS/Linux rode `bash instalar.sh` na pasta da skill. Ele acha um Python 3.12+, cria o `.venv`, instala `requirements.txt`, cria `config.json`, `tomadores.json`, `contador_rps.txt` e `.env` a partir dos modelos (sem sobrescrever) e liga a pasta em `~/.claude/skills/nfse-sp`. No Windows, siga os passos manuais do README. **Não emita sem esta etapa concluída.** Se faltar Python 3.12+, ajude a instalar (macOS: `brew install python@3.13` ou o instalador de python.org).

1. **Dados da empresa.** Peça e grave no `config.json`, um de cada vez:
   - **CNPJ** do prestador (só números) → `cnpj_prestador`;
   - **Inscrição Municipal** (CCM, 8 dígitos) → `inscricao_municipal`;
   - **Código de serviço** da lista de SP (5 dígitos; é o que aparece nas notas que a empresa já emite no portal) → `codigo_servico`;
   - **Alíquota de ISS** → `aliquota_servicos`, em decimal (2% = `0.02`).

> [!IMPORTANT]
> **Bloqueio de segurança na alíquota:** aguarde obrigatoriamente a resposta do usuário.
> - **Não avance** com o padrão 2% (0.02) por conta própria se o arquivo tiver 0.0.
> - **Pergunte:** *"Qual a alíquota de ISS para o seu código de serviço? Posso ajudar a descobrir."*
> - **Ajuda ativa:** se não souber, pesquise cruzando o código de serviço com as alíquotas de SP e sugira: *"Encontrei que para o serviço X a alíquota em SP costuma ser Y%. Confirma?"*
> - **Só prossiga** quando o usuário informar um número ou confirmar a sugestão.

2. **Série e número do RPS.** Pergunte se a empresa já emitiu notas por RPS (sistema próprio, outro programa ou outra skill).
   - **Nunca usou RPS** (só emite direto no portal): escolha uma série curta (até 5 caracteres, ex.: `A`) e comece em `1`.
   - **Já usou:** mesma série e o **último número usado + 1**. RPS repetido é rejeitado pela Prefeitura (não duplica nota, mas trava a emissão).
   - Grave a série em `serie_rps` e o número em `contador_rps.txt`. O contador guarda sempre o **próximo** número a usar.

3. **Regime tributário.** Lucro Presumido é o padrão do modelo. Lucro Real: troque `pcc_2026.debito_proprio` para PIS 1,65 / COFINS 7,6. Simples Nacional: avise que não foi validado (ver o aviso do Contexto Tributário) e recomende confirmar com o contador.

4. **Mensagem padrão (opcional).** Texto fixo anexado ao fim de toda discriminação, sem acentos nem quebras de linha → `mensagem_padrao`. O `config.example.json` traz um exemplo para sociedade de médicos (`_mensagem_padrao_doc`); só use se o usuário confirmar.

5. **Códigos do Layout 2.** Pergunte qual serviço a empresa presta. Para **medicina** (item 04.01 da LC 116), os valores do modelo já foram validados (Seção 7). Para outro serviço, ache NBS, cIndOp e cClassTrib no Anexo VIII (Seção 7) e confirme com o usuário/contador. Explique que a partir de 01/01/2027 só o Layout 2 vale. Se o usuário já tiver preferência de layout, grave `layout_preferido`.

6. **Certificado e senha (etapa manual do usuário).** Oriente assim, com o caminho real da pasta:
   > *"Pronto, preenchi os dados da empresa! Agora, por segurança, faça a última etapa você mesmo: copie o certificado A1 da empresa (arquivo `.pfx` ou `.p12`) para a pasta `<pasta da skill>`. Depois abra o arquivo oculto `.env` dessa pasta num editor de texto (no Mac, `Command + Shift + .` mostra arquivos ocultos no Finder; ou rode `open -e <pasta da skill>/.env`), troque o lado direito de `NFSE_CERT_PASSWORD=` pela senha do certificado, salve e me avise."*
   - **Você JAMAIS lê o `.env` para conferir a senha.** Diga: *"Por segurança, não leio o seu arquivo .env. Vou confiar que você colocou a senha e seguir com o teste."*
   - Quando o usuário confirmar, liste os `.pfx`/`.p12` da pasta (só os nomes) e grave o nome exato em `certificado`.
   - Rode a validação de validade do certificado (Seção 6). Erro de senha aqui = a senha do `.env` está errada.

7. **"Batismo de Fogo" (teste obrigatório na homologação).** Antes de concluir, valide a assinatura e a conexão sem emitir nada:
   - Crie um JSON temporário (ex.: `/tmp/teste_instalacao.json`) com: `valor_servicos` 150.00, `calcular_retencoes` true, `status_rps` "N", `indicador_tomador` 2, `documento_tomador` "00000000000191", `razao_social_tomador` "CLIENTE TESTE", `iss_retido` "N", `discriminacao` "Teste tecnico de integracao e assinatura digital", e `numero_rps` igual ao do `contador_rps.txt`.
   - Rode os dois layouts:
     - `.venv/bin/python emitir_nfse.py --modo teste --dados /tmp/teste_instalacao.json --json-out`
     - `.venv/bin/python emitir_nfse_v2.py --modo teste --dados /tmp/teste_instalacao.json --json-out`
   - `--modo teste` usa o serviço de teste da Prefeitura: valida tudo e **não emite** nota nem consome o RPS.
   - Se der `sucesso: true`, parabenize: *"Instalação validada na homologação da Prefeitura. Já pode emitir notas reais!"*
   - Se der erro, traduza o código (Seção 6) e ajude a corrigir (ex.: 1056/1057 → Inscrição Municipal ou certificado de outro CNPJ; HTTP 403 → certificado vencido ou inválido).
   - Se só o Layout 2 der **1999** e o Layout 1 passar, a instalação está certa: é instabilidade da homologação da Prefeitura. Repita o teste do Layout 2 mais tarde.
   - **NUNCA** incremente o `contador_rps.txt` por causa do teste. Apague o JSON temporário ao final.

---

## 1. Fluxo de Emissão

> ### 🟢 PASSO ZERO — qual layout? (decida ANTES de montar a nota)
> Defina o layout nesta ordem de prioridade:
> 1. **Data ≥ 01/01/2027?** → **Layout 2** (`emitir_nfse_v2.py`), obrigatório. Não pergunte.
> 2. **Existe `"layout_preferido"` preenchido no `config.json`?** → respeite ("1" ou "2"). Não pergunte.
> 3. **O usuário já disse o layout?** → use o que ele disse.
> 4. **Senão (2026, sem preferência):** **PERGUNTE**, de forma curta:
>    > *"Em qual layout quer emitir?*
>    > *• **Layout 1** — tradicional, só ISS. Mais simples. Válido em 2026.*
>    > *• **Layout 2** — já com IBS/CBS (Reforma). Em 2026 os valores são informativos, você não paga nada a mais; vira obrigatório em 2027 (bom 'ensaio').*
>    > *Qual prefere?"*
>
> Se o usuário (ou o contador dele) fixar uma preferência ("sempre Layout 2", "emitir com IBS/CBS"), **grave** `"layout_preferido": "2"` no `config.json` e pare de perguntar. Se pedir recomendação, sugira a **abordagem híbrida** (emitir real no Layout 1 + testar o Layout 2 em `--modo teste`). Para o Layout 2, confirme o enquadramento fiscal antes da 1ª emissão real (Seção 7).
>
> **Layout 1 → `emitir_nfse.py`** (este fluxo). **Layout 2 → `emitir_nfse_v2.py`** (Seção 7 para payload e códigos). As 6 etapas abaixo valem para os dois.

**1. Recepção do pedido:** o usuário pede a nota (valor e tomador). Ex.: "Nota de 1500 para a empresa X". Rode `date` para saber o dia de hoje (é a data de emissão) e resolva o PASSO ZERO antes de prosseguir.

**2. Triagem (`tomadores.json`):** leia o cadastro. Se o tomador já existe, puxe CNPJ, endereço e e-mail de lá. Se o cadastro tiver `municipio_prestacao` (IBGE), copie-o para o JSON da nota: o serviço é prestado fisicamente em outra cidade, e esse valor sobrepõe o do `config.json` no `<cLocPrestacao>` do Layout 2 (o ISS continua no município do prestador, via `TributacaoRPS`). Se for novo, peça os dados faltantes.

**Data do pagamento:** procure-a no material do pedido (demonstrativo, e-mail do cliente, data de pagamento informada). Se existir, vai no JSON como `"data_pagamento"`. Se não existir e a nota for emitida em 2026, **pergunte** quando o tomador vai pagar: pagamento a partir de 01/01/2027 muda a retenção (ver "Virada de 2027").

**3. Simulação financeira (esboço):** calcule os impostos cruzando com o `config.json` e apresente um esboço claro. Rode antes um `--dry-run --json-out`: o bloco `retencoes` da saída traz a data do pagamento, a regra aplicada (`regra`), os valores retidos e o líquido, e o esboço deve repetir esses números:

> | Item | Alíquota | Valor (R$) |
> |---|---:|---:|
> | **Data do pagamento** (e a regra aplicada) | — | DD/MM/AAAA |
> | **Valor bruto dos serviços** | — | X,XX |
> | **Débitos próprios (informativos):** | | |
> | ↳ PIS | 0,65% | informativo |
> | ↳ COFINS | 3,00% | informativo |
> | **Retenções (descontam do recebido):** | | |
> | ↳ Retenção PCC consolidada (pagamento a partir de 2027: só CSLL) | 4,65% (ou 1%) | −X,XX |
> | ↳ IRRF | 1,50% | −X,XX |
> | **Valor líquido a receber** | | X,XX |
> | ISS (destacado, não retido no padrão) | alíquota do config | X,XX |
>
> **Explique ao usuário:** PIS e COFINS são *débitos próprios* (aparecem na nota desde 2026 mesmo sem retenção). Quando há fonte pagadora PJ, ela retém o PCC (4,65%) e recolhe em nome do prestador, o que quita o PIS/COFINS do mês (a CSLL pode sobrar diferença trimestral).
>
> ⚠️ **Quando NÃO há retenção:** se a nota for para **Pessoa Física pura** (sem intermediário), **remova as linhas de retenção** do esboço — mostre só bruto, débitos próprios, ISS e líquido (= bruto). **Se houver intermediário** (operadora que paga), **mantenha as retenções** mesmo sem tomador identificado. O script aplica a regra sozinho; o esboço deve refletir. (Detalhes na Seção 2.)

**4. Oitiva humana:** pergunte se o usuário **aprova o faturamento**. Sem um "sim" claro, não emita.

**5. Emissão e RPS:**
- Leia o `contador_rps.txt`: é o próximo número X.
- Gere um JSON temporário (ex.: `/tmp/dados_rps_X.json`) pela Seção 2 — o mesmo payload serve aos dois layouts; `valor_servicos` = valor BRUTO.
- Execute conforme o layout do PASSO ZERO:
  - **Layout 1:** `.venv/bin/python emitir_nfse.py --modo producao --dados /tmp/dados_rps_X.json --json-out`
  - **Layout 2:** `.venv/bin/python emitir_nfse_v2.py --modo producao --dados /tmp/dados_rps_X.json --json-out`
- Se voltou `"sucesso": true`, grave X+1 no `contador_rps.txt` na hora. Se voltou erro, não mexa no contador: o RPS não foi usado.
- Se a resposta não chegou (queda de rede, timeout), **não reenvie às cegas**: consulte as notas do dia com `baixar_notas.py --dias 1` (Seção 4) e veja se a nota saiu. Reenviar o mesmo RPS é seguro (a Prefeitura recusa RPS repetido), mas confira antes de trocar o número.
- Apague o JSON temporário ao final.

> **Flags de teste (ambos os scripts aceitam):**
> - `--modo teste` → envia para o ambiente de **homologação** da Prefeitura (valida tudo, mas **não emite** nota real).
> - `--dry-run` → monta e assina o XML **localmente** e **não envia nada** (nem para homologação). Útil para conferir o XML/payload sem rede. **Em teste/dry-run, NUNCA incremente o `contador_rps.txt`.**

**6. Entrega:** leia a saída JSON (Seção 5) e devolva ao usuário: o sucesso, o **número da NFS-e** e a **URL oficial da nota**. A URL do retorno (`.../notaprint.aspx?...`) abre a nota no navegador; trocando `notaprint.aspx` por `notaprintpdf.aspx` vem o PDF, que você pode baixar (ex.: `curl -L -o NFSe_<nº>_<tomador>.pdf "<url>"`; às vezes precisa de 2–3 tentativas) e guardar na pasta da skill (o `.gitignore` cobre `NFSe_*.pdf`). Se o tomador for novo e aprovado, salve-o no `tomadores.json`. Envio por e-mail só se o usuário pedir.

---

## 2. Geração do Payload JSON

Para o passo 5, gere um JSON temporário exclusivo para o atendimento.

> [!IMPORTANT]
> **SANITIZAÇÃO OBRIGATÓRIA (evita o erro de assinatura / 1057).**
> A Prefeitura valida a assinatura comparando o XML com um digest interno; acentos e quebras de linha quebram essa comparação. A regra vale para **os campos que VOCÊ (agente) preenche no JSON**:
> 1. **Remova acentos e `ç`** de `razao_social_tomador`, `discriminacao` e campos de endereço (`logradouro`, `complemento`, `bairro`). Ex.: `SAÚDE → SAUDE`, `SERVIÇOS → SERVICOS`.
> 2. **Remova quebras de linha** (`\n`, `\r`) da `discriminacao`, juntando tudo em um parágrafo único.
> 3. **CEP com 8 dígitos**, só números (o script não completa zeros à esquerda → erro 260).
>
> A `mensagem_padrao` do `config.json` (texto fixo que o script anexa à discriminação) é responsabilidade do config — não precisa sanitizá-la a cada nota; se ela causar erro de assinatura, ajuste-a uma vez no `config.json`.

> [!IMPORTANT]
> **RETENÇÕES VÃO NOS CAMPOS PRÓPRIOS — nunca apenas no texto.**
> As retenções (PIS/COFINS/CSLL/IRRF) são gravadas nos campos `<ValorPIS/COFINS/CSLL/IR>`, e **o script os preenche automaticamente**. Você não calcula nem escreve retenção na mão. Regras:
> 1. **Sempre** inclua `"calcular_retencoes": true`. Sem isso, os campos saem em branco (o erro a evitar). O script lê as alíquotas do `config.json` e preenche sozinho.
> 2. **Nunca** coloque valores de imposto na `discriminacao` — ela é só o texto do serviço (+ a `mensagem_padrao`, que o script anexa).
> 3. **Quem retém é a fonte pagadora PJ.** Há retenção quando: o **tomador é PJ** (`indicador_tomador: 2`) **OU** há **intermediário** (bloco `intermediario` com CNPJ — operadora/plataforma que paga e retém, mesmo sem tomador identificado). **Não há** retenção para **PF** (`1`) ou exterior (`4`) **sem** intermediário — nesse caso fica só o débito próprio PIS/COFINS. Override: `"tomador_retem": true|false` (ex.: PJ do Simples → `false`).
> 4. **Piso de R$ 10:** mesmo com fonte pagadora PJ, o script dispensa a retenção abaixo do mínimo legal (CSRF e IRRF de R$ 10 — Lei 10.833 art. 31). Notas de valor baixo podem sair sem retenção: é correto. O débito próprio é mantido.
> 5. **Data do pagamento:** `"data_pagamento": "AAAA-MM-DD"` (aceita também `DD/MM/AAAA`). Pago a partir de 01/01/2027, só a CSLL é retida; o débito próprio de PIS/COFINS segue a data de emissão. Sem o campo, vale a data de emissão. Ver "Virada de 2027".
> 6. **Data de emissão:** omita `data_emissao`; o script usa a data de hoje e avisa se uma data informada divergir.
> 7. **Confira** ao final: `calcular_retencoes: true`, nenhum imposto na `discriminacao`, `intermediario` preenchido quando o pagamento vem via operadora, e `data_pagamento` quando ela for conhecida.

### Modelo A — Tomador identificado (PJ ou PF)
```json
{
  "numero_rps": <Lido_do_contador_rps.txt>,
  "data_pagamento": "AAAA-MM-DD",   // (opcional) decide a retenção; sem ela, vale a emissão
  "status_rps": "N",
  "iss_retido": "N",
  "calcular_retencoes": true,
  "valor_servicos": 150.00,
  "indicador_tomador": 2, // 2=CNPJ (PJ, retém) | 1=CPF (PF, não retém sem intermediário) | 3=Sem ID | 4=NIF/exterior
  "documento_tomador": "<Apenas_Numeros>",
  // "tomador_retem": false,  // (opcional) só p/ PJ que não retém, ex. Simples Nacional
  "razao_social_tomador": "<Nome_ou_Razao_Social_SEM_ACENTOS>",
  "email_tomador": "<Email_Cliente>",
  // endereco_tomador: OBRIGATÓRIO só para tomador PJ (CNPJ). Para PF (CPF),
  // OMITA o bloco inteiro se não tiver o endereço — NUNCA invente dados falsos.
  "endereco_tomador": {
      "logradouro": "RUA X", "numero": "123", "bairro": "VILA Y", "cidade": "3550308", "uf": "SP", "cep": "00000000"
  },
  // "municipio_prestacao": "3550308",  // (opcional, Layout 2) IBGE de onde o serviço é prestado, se não for o do config
  "discriminacao": "<Texto_do_servico_SEM_ACENTOS>"
}
```
> **Endereço:** inclua o bloco `endereco_tomador` para **PJ (CNPJ)**. Para **PF (CPF)**, ele é opcional — se o usuário não informou o endereço, **omita o bloco** (não preencha com "NAO INFORMADO" nem dados inventados). `cidade` é o código IBGE do município (São Paulo = `3550308`).

### Modelo B — SEM tomador identificado, COM intermediário
Para serviços pagos por **operadora/plataforma** (ex.: plano de saúde), sem tomador final identificado. O **intermediário é a fonte pagadora PJ e retém** — por isso `calcular_retencoes` segue `true`.
```json
{
  "numero_rps": <Lido_do_contador_rps.txt>,
  "data_pagamento": "AAAA-MM-DD",   // (opcional) data do pagamento da operadora
  "status_rps": "N",
  "iss_retido": "N",
  "calcular_retencoes": true,
  "valor_servicos": 150.00,
  "indicador_tomador": 3,            // 3 = Sem identificação do tomador
  // NÃO inclua documento_tomador nem endereco_tomador (tomador vazio).
  // razao_social_tomador é opcional (ex.: "NAO INFORMADO").
  "intermediario": {
      "cnpj": "<CNPJ_da_operadora>",          // só números — é a fonte pagadora que retém
      "inscricao_municipal": "<IM_ou_vazio>",  // opcional
      "iss_retido": false                       // true se o intermediário retém o ISS
  },
  "discriminacao": "<Texto_do_servico>"
}
```
> Com `indicador_tomador: 3` o script não gera o bloco `<CPFCNPJTomador>` (tomador vazio), mas inclui o intermediário e **calcula as retenções** (há fonte pagadora PJ). Sempre preencha o `cnpj` do intermediário — é ele que dispara a retenção.

---

## 3. Cancelamento de NFS-e
Quando o usuário pedir "cancele a nota N":
1. Confirme: *"Deseja mesmo cancelar definitivamente a NFS-e nº N?"* Se a nota já foi paga ou tem retenção envolvida, lembre que o contador deve ser ouvido antes de cancelar ou substituir.
2. Se sim: `.venv/bin/python cancelar_nfse.py N --json-out`
3. Leia o JSON e informe se o cancelamento foi aceito pela Prefeitura.

---

## 4. Relatórios Contábeis (extrato de notas)
Quando o usuário pedir um relatório/balanço (ex.: "feche a contabilidade do mês passado"), use `baixar_notas.py`:
1. **Por dias:** `.venv/bin/python baixar_notas.py --dias X` (padrão 30).
2. **Por período exato:** `.venv/bin/python baixar_notas.py --inicio AAAA-MM-DD --fim AAAA-MM-DD` (o script fatia janelas > 30 dias sozinho).
3. **Resumo:** leia o stdout (`Valor Faturado (Bruto Ativo)` e `Notas Ativas`) e dê um panorama humano do fechamento.
4. **Exportação:** o resultado vai para `nfse_contabilidade.json` (ou o arquivo de `--out`). Se o usuário quiser mandar ao contador, entregue o arquivo; e-mail só se ele pedir.

---

## 5. Tratamento da Saída (stdout JSON)
Os scripts sempre retornam JSON. Emissão:
```json
{ "sucesso": true, "notas_geradas": [{"numero": "8952", "url_pdf": "https://..."}],
  "retencoes": { "data_pagamento": "2027-01-21", "regra": "pagamento a partir de 01/01/2027: só CSLL 1% + IRRF 1,5% ...",
                 "retido": {"pis": "0.00", "cofins": "0.00", "csll": "180.00", "ir": "270.00", "inss": "0.00"},
                 "total_retido": "450.00", "valor_liquido": "17550.00", "avisos": [] } }
```
O bloco `retencoes` também sai no `--dry-run`: use-o para montar o esboço (Seção 1, passo 3). No `--dry-run`, o stdout traz primeiro o XML assinado e depois o JSON; leia o JSON do fim. Os `avisos` saem ainda no stderr; leve-os ao usuário.

Cancelamento:
```json
{ "sucesso": true, "mensagem": "NF-e 642 cancelada com sucesso!" }
```
Faça o parsing e formule respostas humanas e completas no chat. Nunca despeje JSON puro ao usuário, a menos que ele peça.

---

## 6. Códigos de Erro da Prefeitura SP
Quando o retorno for `"sucesso": false`, traduza para linguagem simples e proponha a correção:

| Código | Causa provável | Ação |
|:---:|---|---|
| **224** | RPS já convertido em NFS-e | O número do RPS já foi usado: confira o `contador_rps.txt` (deve ter o próximo número) |
| **260** | CEP do tomador inválido | Validar contra CEPs reais (8 dígitos, ex.: `01310100`) |
| **268** | Código NBS inválido (Layout 2) | Pegar o NBS correto no Anexo VIII e remover os pontos (Seção 7) |
| **630** | Código indicador de operação inexistente (Layout 2) | Pegar o `cIndOp` correto no Anexo VIII (Seção 7) |
| **640** | `ValorInicialCobrado` indisponível (Layout 2) | Usar `valor_final_cobrado` no JSON (o script já faz) |
| **1001** | XML incompatível com o schema | Ver qual campo foi rejeitado; a mensagem lista os elementos válidos esperados. Para `<TipoRetencao>`, confirme `emitir_tipo_retencao=false` |
| **1050** | Certificado inválido | Verificar validade do certificado (ver abaixo); renovar com a AC se expirado |
| **1056 / 1057** | Inscrição municipal ou assinatura RPS incorreta | Conferir IM no portal; verificar acentos/quebras na discriminação (Seção 2) |
| **1206** | Intermediário em formato inválido | Verificar o bloco `intermediario` no JSON |
| **1999** | "Nullable object must have a value" (Layout 2): erro interno da Prefeitura | Não é o payload. Já aconteceu na homologação com todo RPS de um certo dia, enquanto o Layout 1 passava. Tente mais tarde |
| HTTP **403** | Certificado vencido ou não aceito | Validar a data do certificado (abaixo) |

### 🛡️ Validação preventiva do certificado
**Antes** de qualquer emissão (se não checou recentemente), valide a expiração do certificado. O comando imprime só a data de validade:
```bash
.venv/bin/python -c "import json, os; from dotenv import load_dotenv; from cryptography.hazmat.primitives.serialization import pkcs12; load_dotenv(); c = json.load(open('config.json')); print(pkcs12.load_key_and_certificates(open(c['certificado'], 'rb').read(), os.environ['NFSE_CERT_PASSWORD'].encode())[1].not_valid_after_utc)"
```
Se faltarem **menos de 30 dias**, avise o usuário proativamente para renovar. O aviso "PKCS#12 ... falling back to BER" é inofensivo.

---

## 7. Layout 2 (IBSCBS) — manual operacional

> Use esta seção quando o PASSO ZERO (Seção 1) definir Layout 2 — a pedido do usuário em 2026, ou automaticamente a partir de 2027.

### Como emitir
`emitir_nfse_v2.py` tem as mesmas flags do v1, mais `--selftest` e `--no-validate`:
```bash
.venv/bin/python emitir_nfse_v2.py --selftest                                   # valida a assinatura (offline)
.venv/bin/python emitir_nfse_v2.py --modo teste --dados nota.json --dry-run     # monta + valida XML vs XSD (offline)
.venv/bin/python emitir_nfse_v2.py --modo teste --dados nota.json --json-out    # teste real (homologação, não emite)
.venv/bin/python emitir_nfse_v2.py --modo producao --dados nota.json --json-out # emissão REAL
```
O script **valida o XML contra o XSD oficial** (`schemas_oficiais_sp/xsd_completo/`) antes de enviar — corrija erros de estrutura antes de gastar requisição.

### Payload (v2) — o MESMO JSON do Layout 1
O `emitir_nfse_v2.py` aceita **o mesmo payload da Seção 2**, sem adaptação:
- `valor_servicos` = valor **BRUTO** da nota (não subtrair retenções). Vira o `<ValorFinalCobrado>` do XML (o RPS v2 não tem `<ValorServicos>`). `valor_final_cobrado` também é aceito.
- `"calcular_retencoes": true` → mesmo cálculo do Layout 1 (`calcular_retencoes()` em `emitir_nfse.py`): regra PCC 2026, piso de R$ 10, retenção só com fonte pagadora PJ (tomador PJ **ou** intermediário), linha "Retenções Federais" na discriminação. No v2 os 5 campos (`ValorPIS/COFINS/INSS/IR/CSLL`) são obrigatórios e saem `0.00` quando não há valor.
- `data_emissao` omitida = hoje (mesma salvaguarda do Layout 1).
- `data_pagamento` (opcional) decide a retenção de PIS/COFINS na virada de 2027, igual ao Layout 1. A homologação aceitou os três formatos: pago em 2026; emitida em 2026 e paga em 2027; e PIS/COFINS zerados com só a CSLL retida.
- Bloco `intermediario` (tomador não identificado + intermediário PJ) funciona igual ao Layout 1.
- `valor_ipi` (0 p/ serviços), `exigibilidade_suspensa` (0), `pagamento_parcelado_antecipado` (0) — opcionais, padrão 0.
- Os códigos IBSCBS (`nbs`, `c_ind_op`, `cclasstrib`) e o município da prestação (`municipio_prestacao`, IBGE) vêm do `config.json` → bloco `ibscbs`. Um `municipio_prestacao` no JSON da nota sobrepõe o do config.
- Base do IBS/CBS (calculada pela Prefeitura) = bruto − ISS − PIS − COFINS.

### 🔎 Como achar os códigos NBS / cIndOp / cClassTrib
São 3 códigos que classificam o serviço para o IBS/CBS. Busque-os assim:
1. Abra a tabela oficial arquivada: `schemas_oficiais_sp/AnexoVIII-Correlacao-Item-NBS-IndOp-cClassTrib_*.xlsx` (ou baixe de [gov.br/nfse → doc. técnica → RTC](https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/rtc)).
2. Leia a aba **"tabela geral"** (com openpyxl, já instalado no `.venv`). Colunas: `Item LC 116 | Descrição | NBS | INDOP | cClassTrib`.
3. Filtre pelo **Item da LC 116** do serviço (medicina = grupo `04.xx`) ou pela descrição.
4. Extraia **NBS**, **INDOP** (=cIndOp) e **cClassTrib**.
5. Formate o NBS sem pontos (`1.2301.22.00` → `123012200`) e grave no `config.json` → `ibscbs`.
6. **Sempre confirme o enquadramento com o usuário/contador** — o NBS muda por especialidade.

```python
import openpyxl
wb = openpyxl.load_workbook('schemas_oficiais_sp/AnexoVIII-Correlacao-Item-NBS-IndOp-cClassTrib_v1.01.00.xlsx', data_only=True)
ws = wb['tabela geral']
for r in ws.iter_rows(values_only=True):
    if r[0] and str(r[0]).startswith('04.'):   # serviços de saúde
        print(r[0], '| NBS', r[2], '| cIndOp', r[6], '| cClassTrib', r[8])
```

### Valores já validados (MEDICINA — item 04.01)
| Campo | Valor | Significado |
|---|---|---|
| `nbs` | `123012200` | Serviços médicos especializados (NBS 1.2301.22.00) |
| `c_ind_op` | `030101` (Anexo VIII) ou o que o **contador** indicar (ex.: `030104`) | Serviço prestado fisicamente sobre a pessoa; o sufixo define o local de incidência |
| `cclasstrib` | `200029` | Saúde humana (Anexo III) — **com redução de alíquota** |
| `municipio_prestacao` | `3550308` | IBGE de São Paulo (campo `<cLocPrestacao>`) |

> **Prioridade:** se o contador do usuário mandou um passo a passo com códigos, **ele prevalece** sobre o Anexo VIII — grave os códigos dele no bloco `ibscbs` do `config.json`. Ambos `030101` e `030104` foram aceitos pela homologação de SP.

> ⚠️ **Saúde não é tributação integral.** Use `cClassTrib 200029` (redução ~60%), nunca `000001`. Os itens 04.01 (medicina) e 04.03 (clínica/hospital) têm a **mesma tributação** — muda só o NBS. Veterinária (05.01) é diferente (`200052`, redução 30%); planos de saúde (04.22) usam regime próprio (`820001`).

Os erros específicos do Layout 2 (268, 630, 640, 1999) estão no catálogo da Seção 6.
