# NFS-e São Paulo pelo Claude

Skill para o **Claude Code** emitir, cancelar e consultar **Notas Fiscais de Serviço eletrônicas (NFS-e) da Prefeitura de São Paulo**, conversando em português. Ela fala direto com o webservice oficial da Prefeitura, usando o certificado digital da sua empresa, e calcula sozinha o ISS, as retenções federais e o IBS/CBS da Reforma Tributária.

Antes de emitir, o Claude sempre mostra um rascunho da nota (valor bruto, retenções e líquido) e só emite com o seu "pode emitir".

---

## 📑 Índice

- [O que você precisa](#-o-que-você-precisa)
- [Instalação](#-instalação)
- [Como usar](#-como-usar)
- [Segurança e privacidade](#-segurança-e-privacidade)
- [Atualizar](#-atualizar)
- [O que a skill sabe (2026–2027)](#-o-que-a-skill-sabe-20262027)
- [Limites e aviso](#️-limites-e-aviso)
- [Instruções para o agente](#-instruções-para-o-agente-instalação)

---

## ✅ O que você precisa

- **Empresa prestadora de serviço inscrita em São Paulo (capital)**: CNPJ e Inscrição Municipal (CCM).
- **Certificado digital A1 da empresa** (arquivo `.pfx` ou `.p12`) e a senha dele. Certificado A3 (token ou cartão) não serve.
- **Claude Code**: no app do Claude para computador (aba **Code**), no terminal ou na extensão do VS Code. O chat comum do claude.ai não serve, porque a skill roda programas no seu computador.
- **Python 3.12 ou mais novo** e **git**. Se faltar algum, o Claude ajuda a instalar.

---

## 🚀 Instalação

Abra o Claude Code e cole:

> Instale a skill de NFS-e de São Paulo deste repositório: https://github.com/Blackcoffee111/Nota-fiscal-paulistana-Skill — siga as "Instruções para o agente" do README.

O Claude baixa a skill para uma pasta no seu computador (sugestão: `~/nfse-sp`), instala o que precisa e depois **conversa com você** para configurar:

1. **Dados da empresa:** CNPJ, Inscrição Municipal, código de serviço, alíquota de ISS, série e número do RPS e regime tributário. Se não souber algum, ele ajuda a descobrir.
2. **Duas etapas que você faz à mão, por segurança:**
   - **Certificado:** copiar o arquivo `.pfx`/`.p12` para a pasta da skill.
   - **Senha:** abrir o arquivo oculto **`.env`** da pasta num editor de texto e trocar o lado direito do `=`:
     ```
     NFSE_CERT_PASSWORD=suasenhaverdadeira
     ```
     > 💡 No Mac, arquivos que começam com ponto ficam ocultos no Finder. Aperte `Command + Shift + .` para vê-los.
     >
     > 🔒 O Claude **nunca lê** esse arquivo. O programa carrega a senha sozinho.
3. **Teste na homologação:** com tudo no lugar, o Claude faz uma emissão de teste de R$ 150,00 no ambiente de testes da Prefeitura. Ela confere a assinatura digital e a conexão e **não gera nota real**. Passou, está pronto.

Depois de instalada, a skill aparece no Claude Code como `/nfse-sp`. Você não precisa digitar isso: basta pedir a nota.

---

## 💬 Como usar

Peça em português, do seu jeito. Exemplos:

- *"Emita uma nota de R$ 1.500 para a Empresa X, CNPJ 12.345.678/0001-90, referente às consultas de novembro."*
- *"Faz a nota do Hospital Y deste mês, mesmo valor da última."* (depois que o tomador estiver cadastrado)
- *"Cadastre o tomador Clínica Z: CNPJ …, endereço …"*
- *"Cancele a nota 123."*
- *"Gere o extrato das notas de novembro para o contador."*
- *"Quando vence o meu certificado?"*

O Claude busca o cliente no cadastro (`tomadores.json`), calcula os impostos, mostra o rascunho, espera a sua aprovação, emite e devolve o número da NFS-e com o link oficial da nota (e o PDF, se você quiser).

---

## 🔒 Segurança e privacidade

- **A senha do certificado fica no `.env`**, só no seu computador. O Claude não lê nem exibe esse arquivo.
- **Seus dados não vão para o GitHub.** `config.json` (empresa), `tomadores.json` (clientes), `contador_rps.txt`, `.env`, o certificado e os PDFs das notas estão no `.gitignore`. O repositório só tem os modelos (`*.example.*`).
- **Conexão só com a Prefeitura.** Os programas falam apenas com o servidor da NFS-e de São Paulo (`nfe.prefeitura.sp.gov.br`).
- **Nada sai sem você aprovar.** Nota real e cancelamento só depois do seu "sim". O Claude também não manda e-mail por você sem pedido.
- Não guarde a pasta da skill em pasta sincronizada com a nuvem (iCloud Drive, OneDrive, Dropbox): o certificado e a senha iriam junto.

---

## 🔄 Atualizar

Peça: *"Atualize a skill de NFS-e."* O Claude roda `git pull` na pasta. Seus dados (configuração, clientes, contador, certificado, senha) ficam fora do git e não são tocados.

---

## 🎉 O que a skill sabe (2026–2027)

### Dois layouts de nota

| Layout | O que tem | Quando vale |
|---|---|---|
| **Layout 1** | Só ISS + retenções federais | Válido até 31/12/2026 |
| **Layout 2** | Também o **IBS/CBS** da Reforma Tributária | Opcional em 2026 (valores só informativos, você não paga nada a mais); **obrigatório a partir de 01/01/2027** |

Em 2026 o Claude pergunta qual layout usar (ou segue a preferência gravada). A partir de 2027 usa o Layout 2 sozinho. Os dois foram validados na homologação e em produção.

### PIS, COFINS e CSLL desde 2026 (sistemática PCC)

| Campo da nota | O que significa |
|---|---|
| `ValorPIS` / `ValorCOFINS` | **Débito próprio** do prestador, sempre preenchido (Lucro Presumido: 0,65% e 3%) |
| `ValorCSLL` | **Soma das retenções** PIS + COFINS + CSLL (4,65%), quando o tomador é pessoa jurídica |
| `ValorIR` | IRRF retido (1,5%) |

O programa aplica as regras: retenção só quando quem paga é pessoa jurídica (tomador PJ ou operadora intermediária); sem retenção para pessoa física; piso legal de R$ 10. Detalhes em [`SP_PCC_2026.md`](SP_PCC_2026.md).

### Virada de 2027: PIS e COFINS acabam

Em 01/01/2027 a CBS substitui o PIS e a COFINS. A retenção segue a **data do pagamento**:

| Pagamento | Retenção |
|---|---|
| Até 31/12/2026 | PIS 0,65% + COFINS 3% + CSLL 1% (4,65%) + IRRF 1,5% |
| A partir de 01/01/2027 (inclusive nota emitida em dezembro) | Só CSLL 1% + IRRF 1,5% |

Por isso o Claude pergunta quando o cliente vai pagar, se a informação não estiver no pedido.

### Códigos do IBS/CBS (Layout 2)

O Layout 2 pede três códigos que classificam o serviço: **NBS** (que serviço é), **cIndOp** (onde o imposto é devido) e **cClassTrib** (como tributa). Para **medicina** (item 04.01 da LC 116) eles já vêm validados no modelo: NBS `123012200`, cIndOp `030101` e cClassTrib `200029` (saúde, **com redução de alíquota**). Para outros serviços, o Claude consulta a tabela oficial (Anexo VIII, arquivada em [`schemas_oficiais_sp/`](schemas_oficiais_sp/)) e confirma com você. Se o seu contador indicar outros códigos, valem os dele.

### Documentação e fontes oficiais

- [`SKILL.md`](SKILL.md): as instruções completas que o Claude segue
- [`SP_PCC_2026.md`](SP_PCC_2026.md): Layout 1 e sistemática PCC
- [`MIGRATION_RTC_2026.md`](MIGRATION_RTC_2026.md) e [`RTC_2026_README.md`](RTC_2026_README.md): Layout 2 e IBS/CBS
- [`fontes_oficiais_prefeitura/`](fontes_oficiais_prefeitura/): manual do WebService v3.3 e XSDs oficiais
- [`schemas_oficiais_sp/`](schemas_oficiais_sp/): XSDs v02 (validação local) e o Anexo VIII

---

## ⚠️ Limites e aviso

- Só para a **Prefeitura de São Paulo (capital)**. Outras cidades usam outros sistemas.
- Validada em produção numa **sociedade médica do Lucro Presumido** (ISS 2% pago por guia, sem retenção de ISS). **Lucro Real** é configurável. **Simples Nacional não foi validado.** Em qualquer caso diferente, confirme com o seu contador antes da primeira nota real.
- Não é assessoria contábil. Enquadramento, regime e retenções são decisões do seu contador; a skill aplica o que estiver configurado.

---

## 🤖 Instruções para o agente (instalação)

Siga estes passos na ordem. Fale com o usuário em português do Brasil.

1. **Pasta.** Pergunte onde instalar e sugira `~/nfse-sp`. Recuse pastas sincronizadas com a nuvem (iCloud Drive, "Documentos"/"Mesa" com iCloud, OneDrive, Dropbox), porque o certificado e a senha ficarão nela.
2. **Baixar:**
   ```bash
   git clone https://github.com/Blackcoffee111/Nota-fiscal-paulistana-Skill.git ~/nfse-sp
   ```
3. **Instalar.**
   - **macOS / Linux:**
     ```bash
     bash ~/nfse-sp/instalar.sh
     ```
     O script acha um Python 3.12+, cria o `.venv`, instala as dependências, cria `config.json`, `tomadores.json`, `contador_rps.txt` e `.env` a partir dos modelos (nunca sobrescreve), liga a pasta em `~/.claude/skills/nfse-sp` e roda um autoteste offline. Pode rodar de novo sem risco. Se reclamar do Python, instale um 3.12+ (macOS: `brew install python@3.13` ou o instalador de https://www.python.org/downloads/) e rode outra vez.
   - **Windows (PowerShell):** os mesmos passos à mão:
     ```powershell
     cd $HOME\nfse-sp
     py -3.13 -m venv .venv            # ou py -3.12
     .venv\Scripts\python.exe -m pip install -r requirements.txt
     if (!(Test-Path config.json))      { Copy-Item config.example.json config.json }
     if (!(Test-Path tomadores.json))   { Copy-Item tomadores.example.json tomadores.json }
     if (!(Test-Path contador_rps.txt)) { Copy-Item contador_rps.example.txt contador_rps.txt }
     if (!(Test-Path .env))             { Copy-Item env.example .env }
     New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
     New-Item -ItemType Junction -Path "$HOME\.claude\skills\nfse-sp" -Target "$HOME\nfse-sp"
     .venv\Scripts\python.exe emitir_nfse_v2.py --selftest
     ```
     No Windows, use `.venv\Scripts\python.exe` onde o `SKILL.md` diz `.venv/bin/python`.
4. **Configurar.** Leia o [`SKILL.md`](SKILL.md) e faça a **Seção 0 (assistente de configuração)**: dados da empresa, série e número do RPS, regime, códigos do Layout 2, a etapa manual do certificado e da senha, e o teste na homologação. Não emita nota real antes do teste passar.
5. **Concluir.** Diga ao usuário que a skill está pronta e aparece como `/nfse-sp`. Se ela não aparecer na lista de skills, ele deve abrir uma nova sessão do Claude Code.

**Regras durante a instalação e o uso:**
- Nunca leia, exiba nem copie o `.env` ou a senha do certificado.
- Nunca faça commit nem publique `config.json`, `tomadores.json`, `contador_rps.txt`, `.env`, o certificado ou os PDFs.
- Teste (`--modo teste`) e `--dry-run` não emitem nota nem mexem no contador; emissão real (`--modo producao`) só com aprovação explícita do usuário.
